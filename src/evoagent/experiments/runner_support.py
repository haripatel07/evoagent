"""
Shared support for real-LLM experiments (Phase 6B smoke and Phase 6C
real experiment).

Centralizes the parts every provider-backed experiment needs: model
resolution from environment variables, default cost-controlled guardrails,
a cheap preflight provider probe, and post-run execution validation. The
error type is injected so each experiment reports failures with its own
clear error class while the messages stay consistent.
"""

import os

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evolution.population import Population
from evoagent.llm.config import LLMExecutionConfig

MODEL_ENV_VAR = "EVOAGENT_LLM_MODEL"
BASE_URL_ENV_VAR = "EVOAGENT_LLM_BASE_URL"

_PROBE_ALLOWANCE = 1
_RETRY_HEADROOM = 2

_WELL_KNOWN_PROVIDERS = (
    "http://localhost:11434/v1",
    "https://api.openai.com/v1",
)


def resolve_model(
    environment: dict | None = None,
    *,
    error_type: type[Exception] = RuntimeError,
) -> str:
    """
    Return the provider model name from the environment.

    The model is required for real runs because genomes carry an explicit
    model and real providers reject unknown model names. Raising before any
    network call prevents silent runs against "mock-model".

    Args:
        environment: Mapping to use instead of os.environ.
        error_type: Exception class raised when the variable is unset.

    Returns:
        The configured model name.

    Raises:
        error_type: If EVOAGENT_LLM_MODEL is not set.
    """
    env = os.environ if environment is None else environment
    model = env.get(MODEL_ENV_VAR)

    if not model:
        raise error_type(
            f"{MODEL_ENV_VAR} is not set. Set it to a model served by the "
            f"configured provider before running the experiment, e.g. "
            f"{MODEL_ENV_VAR}=llama3.1 for a local Ollama endpoint or "
            f"{MODEL_ENV_VAR}=gpt-4o-mini for an OpenAI-compatible service."
        )

    return model


def build_llm_guardrails(
    tasks_count: int,
    population_size: int,
    generations: int,
    *,
    cache_path: str,
) -> LLMExecutionConfig:
    """
    Build safe default guardrails for a small real-LLM experiment.

    The budget covers the entire run - population * tasks * generations -
    plus one preflight probe and headroom for retries. Caching is enabled so
    an elite re-evaluated identically across generations is not re-charged.
    """
    required_calls = population_size * tasks_count * generations

    return LLMExecutionConfig(
        max_calls=required_calls + _PROBE_ALLOWANCE + _RETRY_HEADROOM,
        max_retries=2,
        retry_delay_seconds=1.0,
        use_cache=True,
        cache_path=cache_path,
        timeout_seconds=60.0,
    )


def probe_provider(
    executor: LLMExecutor,
    population: Population,
    tasks: list[BenchmarkTask],
    *,
    error_type: type[Exception] = RuntimeError,
) -> None:
    """
    Verify the provider is reachable with a single cheap call before
    spending the full experiment.

    A failed probe fails the experiment immediately with a clear provider
    message instead of producing a silently useless run.
    """
    genome = population.individuals[0].genome

    probe = executor.execute(
        agent_id="experiment_probe",
        genome=genome,
        task=tasks[0],
    )

    if not probe.success:
        detail = (
            f" ({probe.error.rstrip('.')})"
            if probe.error
            else ""
        )
        raise error_type(
            f"Experiment cannot reach the provider{detail}. Check "
            f"{BASE_URL_ENV_VAR} (an OpenAI-compatible endpoint), "
            f"{MODEL_ENV_VAR}, credentials, and network access."
        )


def validate_execution_stats(
    stats: dict,
    *,
    error_type: type[Exception] = RuntimeError,
) -> None:
    """
    Enforce that a real-LLM run completed cleanly.

    A budget-exhausted or failure-containing run raises a clear error so a
    flagged result is never persisted as a successful experiment.
    """
    if stats.get("budget_exhausted"):
        raise error_type(
            f"Experiment run was incomplete: the call budget was exhausted "
            f"({stats['budget_used_calls']}/{stats['budget_max_calls']} "
            "calls). Increase llm.max_calls or check the provider."
        )

    if stats.get("failed_calls", 0) > 0:
        raise error_type(
            f"Experiment run recorded {stats['failed_calls']} failed "
            "provider calls; the pipeline did not complete cleanly."
        )


def execution_stats(executor) -> dict:
    """
    Return execution statistics for an LLM executor (empty otherwise).
    """
    if isinstance(executor, LLMExecutor):
        return executor.execution_stats()

    return {}


def is_known_provider(base_url: str) -> bool:
    """
    Return True when the base URL is a plain loopback endpoint or a
    well-known public service (used for reporting only; never for auth).
    """
    return base_url in _WELL_KNOWN_PROVIDERS