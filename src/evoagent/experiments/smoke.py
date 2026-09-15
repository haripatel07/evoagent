"""
Phase 6B — Real-LLM smoke experiment.

Proves the complete real-LLM evolutionary pipeline runs end-to-end:

    real provider -> LLMClient -> LLMExecutor -> Agent -> benchmark tasks
      -> Evaluator -> Fitness -> EvolutionEngine -> next generation
      -> persisted experiment results

This is a SMOKE test of the execution path, not a performance experiment:
a very small population, task set, and generation count are used so the
experiment is cheap and safe.

What this smoke experiment proves:
    - A configured real (OpenAI-compatible) provider can be reached.
    - Multiple distinct evolved and mutated genomes are actually passed
      through the real LLM executor across multiple generations.
    - The standard EvolutionEngine pipeline completes and fits the same
      Evaluator/Fitness stack used by the deterministic baseline.
    - Results persist with provider, configuration, guardrail, execution
      statistics, and fitness-progression metadata.

What it does NOT prove:
    - That LLM evolution outperforms any baseline. Successful provider
      calls that return wrong answers produce low fitness; the experiment
      only checks that the pipeline executes cleanly.
    - Reproducible LLM outputs. The fixed seed controls only evolutionary
      randomness; provider outputs are non-deterministic.

Safety: this runner never builds a MockExecutor. It either uses an
explicitly injected executor (tests/introspection) or a real
LLMExecutor from the environment. It fails clearly - before the run when
the provider model is unconfigured and the provider is unreachable, and
after the run when the call budget was exhausted or provider failures
occurred.
"""

import os
from pathlib import Path

from evoagent.agents.executor import AgentExecutor
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evolution.factory import PopulationFactory
from evoagent.evolution.population import Population
from evoagent.evolution.result import EvolutionResult
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.runner import ExperimentRunner
from evoagent.llm.config import LLMExecutionConfig

SMOKE_BENCHMARK_PATH = "benchmarks/smoke_llm_tasks.yaml"
SMOKE_RESULT_PATH = "results/smoke_llm_result.json"
SMOKE_CACHE_PATH = "results/smoke_llm_cache.json"

DEFAULT_SMOKE_POPULATION_SIZE = 3
DEFAULT_SMOKE_GENERATIONS = 2
DEFAULT_SMOKE_SEED = 42

MODEL_ENV_VAR = "EVOAGENT_LLM_MODEL"

_PROBE_ALLOWANCE = 1
_RETRY_HEADROOM = 2


class SmokeExperimentError(RuntimeError):
    """
    Raised when the smoke experiment cannot prove a clean real-LLM run.
    """


def resolve_model(
    environment: dict | None = None,
) -> str:
    """
    Return the provider model name from the environment.

    The model is required for real runs because genomes carry an explicit
    model and real providers reject unknown model names.

    Raises:
        SmokeExperimentError: If EVOAGENT_LLM_MODEL is not set.
    """
    env = os.environ if environment is None else environment
    model = env.get(MODEL_ENV_VAR)

    if not model:
        raise SmokeExperimentError(
            f"{MODEL_ENV_VAR} is not set. Set it to a model served by the "
            f"configured provider before running the smoke experiment, e.g. "
            f"{MODEL_ENV_VAR}=llama3.1 for a local Ollama endpoint or "
            f"{MODEL_ENV_VAR}=gpt-4o-mini for an OpenAI-compatible service."
        )

    return model


def _default_guardrails(
    tasks_count: int,
    population_size: int,
    generations: int,
) -> LLMExecutionConfig:
    """
    Build safe default guardrails for the small smoke experiment.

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
        cache_path=SMOKE_CACHE_PATH,
        timeout_seconds=60.0,
    )


def build_smoke_config(
    *,
    population_size: int = DEFAULT_SMOKE_POPULATION_SIZE,
    generations: int = DEFAULT_SMOKE_GENERATIONS,
    seed: int = DEFAULT_SMOKE_SEED,
    model: str = "mock-model",
    benchmark_path: str = SMOKE_BENCHMARK_PATH,
    llm: LLMExecutionConfig | None = None,
) -> ExperimentConfig:
    """
    Build the small, safe, real-LLM smoke experiment configuration.

    The returned config always selects executor_name="llm"; it never selects
    the deterministic MockExecutor.
    """
    tasks = load_benchmark(benchmark_path)

    settings = llm or _default_guardrails(
        tasks_count=len(tasks),
        population_size=population_size,
        generations=generations,
    )

    return ExperimentConfig(
        population_size=population_size,
        generations=generations,
        mutation_rate=0.2,
        tournament_size=2,
        elite_count=1,
        seed=seed,
        model=model,
        benchmark_path=benchmark_path,
        executor_name="llm",
        llm=settings,
    )


def run_smoke_experiment(
    *,
    population_size: int = DEFAULT_SMOKE_POPULATION_SIZE,
    generations: int = DEFAULT_SMOKE_GENERATIONS,
    seed: int = DEFAULT_SMOKE_SEED,
    model: str | None = None,
    benchmark_path: str = SMOKE_BENCHMARK_PATH,
    result_path: str | Path | None = None,
    llm: LLMExecutionConfig | None = None,
    executor: AgentExecutor | None = None,
    environment: dict | None = None,
) -> EvolutionResult:
    """
    Run the Phase 6B real-LLM smoke experiment end to end.

    The experiment runs the full EvolutionEngine pipeline against a real
    LLM executor and persists the result (with provenance metadata) using
    the repository's standard result format.

    Args:
        population_size: Small smoke population size.
        generations: Small smoke generation count.
        seed: Random seed controlling only evolutionary randomness.
        model: Provider model for genomes. Real runs must set it via
            EVOAGENT_LLM_MODEL; tests provide it directly.
        benchmark_path: Small smoke benchmark file.
        result_path: Where to persist the result JSON. When omitted, the
            result is returned in memory and nothing is written to disk
            (the CLI passes its default results/smoke_llm_result.json).
        llm: Execution guardrails; safe defaults are computed when omitted.
        executor: Optional executor override (used by network-free tests).
        environment: Environment mapping for provider/model resolution.

    Returns:
        The completed EvolutionResult with metadata attached.

    Raises:
        SmokeExperimentError: If the provider model is unset, the provider
            cannot be reached, the call budget is exhausted mid-run, or
            provider failures occurred during evolution.
    """
    tasks = load_benchmark(benchmark_path)

    settings = llm or _default_guardrails(
        tasks_count=len(tasks),
        population_size=population_size,
        generations=generations,
    )

    if executor is not None:
        config = build_smoke_config(
            population_size=population_size,
            generations=generations,
            seed=seed,
            model="mock-model" if model is None else model,
            benchmark_path=benchmark_path,
            llm=settings,
        )
        actual_executor: AgentExecutor = executor
    else:
        # A real run must target an explicit provider model. Failing here
        # (before any network call) prevents silent runs against "mock-model".
        resolved_model = resolve_model(environment=environment)
        config = build_smoke_config(
            population_size=population_size,
            generations=generations,
            seed=seed,
            model=resolved_model,
            benchmark_path=benchmark_path,
            llm=settings,
        )
        actual_executor = LLMExecutor.from_env(execution=settings)

    runner = ExperimentRunner(config, executor=actual_executor)

    if isinstance(actual_executor, LLMExecutor):
        probe_population = PopulationFactory(
            seed=seed,
            model=config.model,
        ).create(size=1)
        _probe_provider(actual_executor, probe_population, tasks)

    result = runner.run()

    stats: dict = {}

    if isinstance(actual_executor, LLMExecutor):
        stats = actual_executor.execution_stats()
        _validate_execution_stats(stats)

    metadata = _build_metadata(
        config=config,
        executor=actual_executor,
        tasks=tasks,
        result=result,
        stats=stats,
    )

    saved = result.model_copy(update={"metadata": metadata})

    if result_path is not None:
        ExperimentRunner.save_result(saved, result_path)

    return saved


def _probe_provider(
    executor: LLMExecutor,
    population: Population,
    tasks: list[BenchmarkTask],
) -> None:
    """
    Verify the provider is reachable with a single cheap call before
    spending the full experiment.

    A failed probe fails the smoke experiment immediately with a clear
    provider message instead of producing a silently useless run.
    """
    genome = population.individuals[0].genome

    probe = executor.execute(
        agent_id="smoke_probe",
        genome=genome,
        task=tasks[0],
    )

    if not probe.success:
        detail = (
            f" ({probe.error.rstrip('.')})"
            if probe.error
            else ""
        )
        raise SmokeExperimentError(
            "Real-LLM smoke experiment cannot reach the provider"
            f"{detail}. Check EVOAGENT_LLM_BASE_URL (an OpenAI-compatible "
            "endpoint), EVOAGENT_LLM_MODEL, credentials, and network access."
        )


def _validate_execution_stats(stats: dict) -> None:
    """
    Enforce that the run completed cleanly.

    A budget-exhausted or failure-containing run raises a clear error so a
    flagged result is never persisted as a successful smoke test.
    """
    if stats.get("budget_exhausted"):
        raise SmokeExperimentError(
            "Real-LLM smoke run was incomplete: the call budget was exhausted "
            f"({stats['budget_used_calls']}/{stats['budget_max_calls']} calls). "
            "Increase llm.max_calls or check the provider."
        )

    if stats.get("failed_calls", 0) > 0:
        raise SmokeExperimentError(
            f"Real-LLM smoke run recorded {stats['failed_calls']} failed "
            "provider calls; the pipeline did not complete cleanly."
        )


def _build_metadata(
    config: ExperimentConfig,
    executor: AgentExecutor,
    tasks: list[BenchmarkTask],
    result: EvolutionResult,
    stats: dict,
) -> dict:
    """
    Assemble provenance metadata for the smoke experiment result.

    The note about seeded reproducibility is deliberate: fixing the seed
    only makes evolution reproducible, not the LLM provider's output.
    """
    guardrails = executor.execution.model_dump() if isinstance(
        executor, LLMExecutor
    ) else config.llm.model_dump()

    if isinstance(executor, LLMExecutor):
        settings = executor.settings
        provider = {
            "base_url": settings.base_url,
            "api_key_configured": bool(settings.api_key),
            "timeout_seconds": settings.timeout_seconds,
            "default_max_tokens": settings.default_max_tokens,
            "model": config.model,
        }
    else:
        provider = {
            "executor_override": type(executor).__name__,
        }

    return {
        "experiment": "smoke-llm",
        "executor": type(executor).__name__,
        "executor_name": config.executor_name,
        "provider": provider,
        "configuration": {
            "population_size": config.population_size,
            "generations": config.generations,
            "task_count": len(tasks),
            "mutation_rate": config.mutation_rate,
            "tournament_size": config.tournament_size,
            "elite_count": config.elite_count,
            "seed": config.seed,
            "model": config.model,
            "benchmark_path": config.benchmark_path,
        },
        "llm_guardrails": guardrails,
        "llm_execution": stats,
        "fitness_progression": [
            {
                "generation": generation.generation,
                "best_fitness": generation.best_fitness,
                "average_fitness": generation.average_fitness,
                "best_agent_id": generation.best_agent_id,
            }
            for generation in result.generations
        ],
        "best_fitness": result.best_fitness,
        "final_fitness": result.final_fitness,
        "reproducibility_note": (
            "The fixed seed controls only evolutionary randomness; LLM "
            "provider outputs are non-deterministic, so identical runs "
            "should not be expected to reproduce identical fitness values."
        ),
    }