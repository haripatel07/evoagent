"""
Phase 12 OpenCode pilot — the smallest authorized real-LLM evolutionary run.

Runs the deterministic evolutionary pipeline against a real, local Ollama
provider using exactly one frozen arithmetic benchmark task. Every parameter
is fixed by the authorization sheet in docs/authorization.md section 8:

    provider  local Ollama only (loopback endpoint required)
    model     qwen2.5:1.5b
    task      coding_001  (arithmetic: print(2 + 3 * 4) -> 14)   -- exactly one
    pop       2
    gens      1
    seed      42
    budget    5 max calls (2 nominal + 1 preflight probe + headroom)
    timeout   30 s
    retry     1
    cache     disabled
    output    results/phase12_opencode_pilot/
    fallback  none (cloud/paid APIs forbidden)

This entry point is a tripwire, not a security boundary: it never executes a
provider call implicitly. `run_pilot_experiment()` requires authorized=True,
which OpenCode passes only after the user explicitly confirms the exact
authorization sheet in a fresh session. Without authorization the honest
STOPPED_BEFORE_CALLS artifact is written and no provider is contacted.

No synthetic results, no fallback, no bypass.
"""

from pathlib import Path
from urllib.parse import urlparse

from evoagent.agents.executor import AgentExecutor
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evolution.factory import PopulationFactory
from evoagent.evolution.result import EvolutionResult
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.runner import ExperimentRunner
from evoagent.experiments.runner_support import (
    probe_provider,
    resolve_model,
    validate_execution_stats,
)
from evoagent.llm.config import LLMExecutionConfig

PILOT_BENCHMARK_PATH = "benchmarks/review1_tasks.yaml"
PILOT_TASK_ID = "coding_001"

PILOT_RESULT_DIR = "results/phase12_opencode_pilot"
PILOT_CONFIG_PATH = f"{PILOT_RESULT_DIR}/config.json"
PILOT_RESULT_PATH = f"{PILOT_RESULT_DIR}/result.json"

PILOT_MODEL_DEFAULT = "qwen2.5:1.5b"
PILOT_POPULATION_SIZE = 2
PILOT_GENERATIONS = 1
PILOT_SEED = 42
PILOT_MAX_CALLS = 5
PILOT_TIMEOUT_SECONDS = 30.0
PILOT_MAX_RETRIES = 1
PILOT_RETRY_DELAY_SECONDS = 1.0
PILOT_USE_CACHE = False

_NOT_AUTHORIZED_REASON = "execution_not_authorized"


class PilotError(RuntimeError):
    """
    Raised when a pilot cannot prove a clean, authorized, local-only run.
    """


def build_pilot_guardrails() -> LLMExecutionConfig:
    """
    Build the exact pilot execution guardrails from the authorization sheet.
    """
    return LLMExecutionConfig(
        max_calls=PILOT_MAX_CALLS,
        max_retries=PILOT_MAX_RETRIES,
        retry_delay_seconds=PILOT_RETRY_DELAY_SECONDS,
        use_cache=PILOT_USE_CACHE,
        cache_path=None,
        timeout_seconds=PILOT_TIMEOUT_SECONDS,
    )


def build_pilot_config(
    *,
    model: str = PILOT_MODEL_DEFAULT,
    llm: LLMExecutionConfig | None = None,
) -> ExperimentConfig:
    """
    Build the fixed pilot experiment configuration.

    The configuration selects exactly one task id (coding_001), the "llm"
    executor, and the exact guardrails from the authorization sheet.
    """
    return ExperimentConfig(
        population_size=PILOT_POPULATION_SIZE,
        generations=PILOT_GENERATIONS,
        mutation_rate=0.2,
        tournament_size=3,
        elite_count=1,
        seed=PILOT_SEED,
        model=model,
        temperature_min=0.0,
        temperature_max=1.0,
        benchmark_path=PILOT_BENCHMARK_PATH,
        task_ids=[PILOT_TASK_ID],
        executor_name="llm",
        record_best_genomes=True,
        llm=llm or build_pilot_guardrails(),
    )


def select_pilot_task(tasks: list[BenchmarkTask]) -> BenchmarkTask:
    """
    Return the single pilot task, validating that exactly the expected task
    exists in the frozen benchmark.
    """
    matches = [task for task in tasks if task.id == PILOT_TASK_ID]

    if len(matches) != 1:
        raise PilotError(
            f"Expected exactly one task id '{PILOT_TASK_ID}' in "
            f"'{PILOT_BENCHMARK_PATH}', found {len(matches)}."
        )

    task = matches[0]

    if task.category != "arithmetic":
        raise PilotError(
            f"Pilot task '{PILOT_TASK_ID}' must be arithmetic, "
            f"got category '{task.category}'."
        )

    if task.expected_output.strip() != "14":
        raise PilotError(
            f"Pilot task '{PILOT_TASK_ID}' must expect '14', "
            f"got '{task.expected_output}'."
        )

    return task


def ensure_loopback_provider(base_url: str) -> None:
    """
    Enforce the local-only provider policy before any provider call.

    Only loopback endpoints (localhost / 127.0.0.1 / ::1) are allowed. This
    is the no-cloud/no-paid-fallback guard; a non-loopback base URL fails
    the pilot before a single call is attempted.
    """
    host = urlparse(base_url).hostname

    if host not in ("localhost", "127.0.0.1", "::1"):
        raise PilotError(
            "Pilot permits only the local Ollama provider (loopback "
            f"endpoint). Refusing non-loopback base URL: {base_url}"
        )


def write_json(data: dict, path: str | Path) -> None:
    """
    Write a record to disk, creating parent directories as needed.
    """
    import json

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)


def prepare_pilot(
    *,
    result_dir: str | Path = PILOT_RESULT_DIR,
    model: str = PILOT_MODEL_DEFAULT,
) -> dict:
    """
    Write the proposed pilot config.json without contacting any provider.

    Safe, network-free preparaation step: validates the task exists, writes
    the exact proposed parameters to config.json, and returns the sheet.
    """
    tasks = load_benchmark(PILOT_BENCHMARK_PATH)
    select_pilot_task(tasks)

    task = select_pilot_task(tasks)

    config = {
        "pilot": "phase12_opencode_pilot",
        "status": "prepared_no_calls",
        "model": model,
        "provider": "local_ollama_only",
        "endpoint_required": "http://localhost:11434",
        "benchmark_path": PILOT_BENCHMARK_PATH,
        "task_ids": [PILOT_TASK_ID],
        "task_input": task.input,
        "task_expected_output": task.expected_output,
        "task_category": task.category,
        "config": {
            "pop": PILOT_POPULATION_SIZE,
            "gens": PILOT_GENERATIONS,
            "seed": PILOT_SEED,
            "budget_max": PILOT_MAX_CALLS,
            "timeout_sec": PILOT_TIMEOUT_SECONDS,
            "retry_max": PILOT_MAX_RETRIES,
            "cache_enabled": PILOT_USE_CACHE,
        },
        "cloud_or_paid_fallback": "forbidden",
        "notes": (
            "Prepared only: no provider call was made. Execution requires "
            "explicit user authorization per docs/authorization.md."
        ),
    }

    write_json(config, Path(result_dir) / "config.json")

    return config


def run_pilot_experiment(
    *,
    model: str | None = None,
    result_dir: str | Path = PILOT_RESULT_DIR,
    llm: LLMExecutionConfig | None = None,
    executor: AgentExecutor | None = None,
    environment: dict | None = None,
    authorized: bool = False,
) -> EvolutionResult | None:
    """
    Run the authorized Phase 12 pilot end to end, or record a clean stop.

    Args:
        model: Provider model; defaults to qwen2.5:1.5b (the authorization
            sheet default) unless EVOAGENT_LLM_MODEL is set.
        result_dir: Output directory for result.json.
        llm: Execution guardrails; the exact authorization-sheet guardrails
            are used when omitted.
        executor: Optional executor override (used by network-free tests).
        environment: Environment mapping for model resolution.
        authorized: Must be True to allow provider calls. When False
            (default), an honest STOPPED_BEFORE_CALLS result is written and
            PilotError is raised with no provider call attempted.

    Returns:
        The completed EvolutionResult when authorized.

    Raises:
        PilotError: If the run is unauthorized, the task is missing, the
            provider is not loopback, the provider is unreachable (probe
            failed), or the run did not complete cleanly.
    """
    try:
        return _run_authorized_experiment(
            model=model,
            result_dir=result_dir,
            llm=llm,
            executor=executor,
            environment=environment,
            authorized=authorized,
        )
    except PilotError as exc:
        # For authorized runs, record the honest failure fact (overwriting a
        # stale STOPPED_BEFORE_CALLS artifact if present). Unauthorized runs
        # keep the fresh STOPPED record the inner path just wrote.
        if authorized:
            write_honest_probe_failure(
                result_dir=result_dir,
                model=model or PILOT_MODEL_DEFAULT,
                error=str(exc),
                calls_attempted=getattr(exc, "calls_attempted", 0),
                calls_failed=getattr(exc, "calls_failed", 0),
                retries=getattr(exc, "retries", 0),
            )
        raise


def _run_authorized_experiment(
    *,
    model: str | None = None,
    result_dir: str | Path = PILOT_RESULT_DIR,
    llm: LLMExecutionConfig | None = None,
    executor: AgentExecutor | None = None,
    environment: dict | None = None,
    authorized: bool = False,
) -> EvolutionResult | None:
    """
    Run the authorized Phase 12 pilot end to end (or record a clean stop).

    Args:
        model: Provider model. Defaults to qwen2.5:1.5b unless
            EVOAGENT_LLM_MODEL is set.
        result_dir: Output directory for result.json.
        llm: Execution guardrails; the exact authorization-sheet guardrails
            are used when omitted.
        executor: Optional executor override (used by network-free tests).
        environment: Environment mapping for model resolution.
        authorized: Must be True to allow provider calls. False (default)
            writes an honest STOPPED_BEFORE_CALLS result and raises.

    Returns:
        The completed EvolutionResult when authorized. Unauthorized runs
        write the honest stopped record and raise PilotError rather than
        returning None.

    Raises:
        PilotError: If the task is missing, the run is unauthorized, the
            provider is not local, the provider is unreachable, or the run
            did not complete cleanly (budget exhausted / provider failures).
    """
    tasks = load_benchmark(PILOT_BENCHMARK_PATH)
    task = select_pilot_task(tasks)

    if not authorized:
        _write_honest_stopped(
            result_dir=result_dir,
            model=model or PILOT_MODEL_DEFAULT,
            reason=_NOT_AUTHORIZED_REASON,
        )
        raise PilotError(
            "Pilot execution requires explicit user authorization. No calls "
            "attempted (STOPPED_BEFORE_CALLS written to result.json)."
        )

    settings = llm or build_pilot_guardrails()

    if executor is not None:
        resolved_model = model or PILOT_MODEL_DEFAULT
        config = build_pilot_config(model=resolved_model, llm=settings)
        actual_executor: AgentExecutor = executor
    else:
        if model is not None:
            resolved_model = model
        else:
            resolved_model = resolve_model(
                environment=environment,
                error_type=PilotError,
            )
        config = build_pilot_config(model=resolved_model, llm=settings)
        actual_executor = LLMExecutor.from_env(execution=settings)

    if isinstance(actual_executor, LLMExecutor):
        ensure_loopback_provider(actual_executor.settings.base_url)
        probe_population = PopulationFactory(
            seed=config.seed,
            model=config.model,
            temperature_min=config.temperature_min,
            temperature_max=config.temperature_max,
        ).create(size=1)
        try:
            probe_provider(
                actual_executor,
                probe_population,
                [task],
                error_type=PilotError,
            )
        except PilotError as exc:
            probe_stats = actual_executor.execution_stats()
            successful = probe_stats.get("successful_calls", 0)
            failed = probe_stats.get("failed_calls", 0)
            exc.calls_attempted = max(successful + failed, 1)
            exc.calls_failed = max(exc.calls_attempted - successful, failed)
            exc.retries = probe_stats.get("retries", 0)
            raise

    runner = ExperimentRunner(config, executor=actual_executor)

    result = runner.run()

    stats: dict = {}

    if isinstance(actual_executor, LLMExecutor):
        stats = actual_executor.execution_stats()
        try:
            validate_execution_stats(
                stats,
                error_type=PilotError,
            )
        except PilotError as exc:
            exc.calls_attempted = (
                stats.get("successful_calls", 0)
                + stats.get("failed_calls", 0)
            )
            exc.calls_failed = stats.get("failed_calls", 0)
            exc.retries = stats.get("retries", 0)
            raise

    metadata = _build_metadata(
        config=config,
        executor=actual_executor,
        task=task,
        result=result,
        stats=stats,
        authorized=True,
    )

    saved = result.model_copy(update={"metadata": metadata})

    ExperimentRunner.save_result(saved, Path(result_dir) / "result.json")

    return saved


def _write_honest_stopped(
    *,
    result_dir: str | Path,
    model: str,
    reason: str,
) -> None:
    """
    Record an honest stopped-by-design result with zero fabrication.
    """
    write_json(
        {
            "pilot": "phase12_opencode_pilot",
            "status": "execution_stopped_before_calls",
            "model": model,
            "provider": "local_ollama_only",
            "config": {
                "task_ids": [PILOT_TASK_ID],
                "pop": PILOT_POPULATION_SIZE,
                "gens": PILOT_GENERATIONS,
                "seed": PILOT_SEED,
                "budget_max": PILOT_MAX_CALLS,
                "timeout_sec": PILOT_TIMEOUT_SECONDS,
                "retry_max": PILOT_MAX_RETRIES,
                "cache_enabled": PILOT_USE_CACHE,
            },
            "execution": "STOPPED_BEFORE_CALLS",
            "reason": reason,
            "calls_attempted": 0,
            "calls_successful": 0,
            "calls_failed": 0,
            "cache_hits": 0,
            "cache_misses": 0,
            "retries": 0,
            "completion_status": "incomplete_pilot_stopped",
            "fitness_recorded": False,
            "best_agent_recorded": False,
            "diversity_recorded": False,
            "errors": [],
            "notes": (
                "No artificial results. No provider call was made; "
                "authorization was not granted or was declined."
            ),
        },
        Path(result_dir) / "result.json",
    )


def write_honest_probe_failure(
    *,
    result_dir: str | Path,
    model: str,
    error: str,
    calls_attempted: int = 0,
    calls_failed: int = 0,
    retries: int = 0,
) -> None:
    """
    Record an honest authorized-run failure with zero fabrication.

    Written when an authorized run fails before completing (provider probe
    failure, non-loopback rejection, missing task, or execution validation
    failure), overwriting any stale STOPPED_BEFORE_CALLS artifact so the
    on-disk result matches reality: authorization was granted and the run
    genuinely failed. Call counts are the failure handler's known
    accounting: zero when no call was issued, or the executor's own stats
    when calls were made. No fitness, best-agent, or diversity result is
    fabricated.
    """
    write_json(
        {
            "pilot": "phase12_opencode_pilot",
            "status": "execution_failed",
            "model": model,
            "provider": "local_ollama_only",
            "config": {
                "task_ids": [PILOT_TASK_ID],
                "pop": PILOT_POPULATION_SIZE,
                "gens": PILOT_GENERATIONS,
                "seed": PILOT_SEED,
                "budget_max": PILOT_MAX_CALLS,
                "timeout_sec": PILOT_TIMEOUT_SECONDS,
                "retry_max": PILOT_MAX_RETRIES,
                "cache_enabled": PILOT_USE_CACHE,
            },
            "execution": "AUTHORIZED_RUN_FAILED",
            "reason": error,
            "calls_attempted": calls_attempted,
            "calls_successful": max(calls_attempted - calls_failed, 0),
            "calls_failed": calls_failed,
            "cache_hits": 0,
            "cache_misses": 0,
            "retries": retries,
            "completion_status": "incomplete_pilot_failed",
            "fitness_recorded": False,
            "best_agent_recorded": False,
            "diversity_recorded": False,
            "errors": [error],
            "notes": (
                "Authorized run failed before completion; see reason. "
                "No fitness, best-agent, or diversity result is fabricated."
            ),
        },
        Path(result_dir) / "result.json",
    )


def _build_metadata(
    config: ExperimentConfig,
    executor: AgentExecutor,
    task: BenchmarkTask,
    result: EvolutionResult,
    stats: dict,
    *,
    authorized: bool,
) -> dict:
    """
    Assemble provenance metadata for the pilot result.

    Records every authorization-sheet parameter, honest execution
    statistics, and the authorization facts (a separate concern from
    application validation and from actual execution).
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

    generations = len(result.generations)

    return {
        "experiment": "phase12_opencode_pilot",
        "executor": type(executor).__name__,
        "executor_name": config.executor_name,
        "provider": provider,
        "configuration": {
            "population_size": config.population_size,
            "generations": config.generations,
            "task_ids": [task.id],
            "task_count": 1,
            "mutation_rate": config.mutation_rate,
            "tournament_size": config.tournament_size,
            "elite_count": config.elite_count,
            "seed": config.seed,
            "model": config.model,
            "temperature_min": config.temperature_min,
            "temperature_max": config.temperature_max,
            "mutation_strategy": config.mutation_strategy,
            "frozen_genes": config.frozen_genes,
            "benchmark_path": config.benchmark_path,
        },
        "llm_guardrails": guardrails,
        "llm_execution": stats,
        "authorization": {
            "granted": authorized,
            "requirement": (
                "Explicit per-session user confirmation of the exact "
                "authorization sheet (docs/authorization.md)."
            ),
        },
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
        "best_genomes": [
            {
                "generation": generation.generation,
                "best_agent_id": generation.best_agent_id,
                "best_genome": generation.best_genome,
            }
            for generation in result.generations
            if generation.best_genome is not None
        ],
        "status": "COMPLETED" if generations else "STOPPED_EARLY",
        "reproducibility_note": (
            "The fixed seed controls only evolutionary randomness; LLM "
            "provider outputs are non-deterministic, so a fixed seed does "
            "NOT make this pilot fully deterministic."
        ),
        "limitations_note": (
            "Single arithmetic task, one generation, population 2. Pilot "
            "only: no improvement claim is made from this result."
        ),
    }