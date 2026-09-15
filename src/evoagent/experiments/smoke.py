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

from pathlib import Path

from evoagent.agents.executor import AgentExecutor
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evolution.factory import PopulationFactory
from evoagent.evolution.result import EvolutionResult
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.runner import ExperimentRunner
from evoagent.experiments.runner_support import (
    build_llm_guardrails,
    probe_provider,
    resolve_model,
    validate_execution_stats,
)
from evoagent.llm.config import LLMExecutionConfig

SMOKE_BENCHMARK_PATH = "benchmarks/smoke_llm_tasks.yaml"
SMOKE_RESULT_PATH = "results/smoke_llm_result.json"
SMOKE_CACHE_PATH = "results/smoke_llm_cache.json"

DEFAULT_SMOKE_POPULATION_SIZE = 3
DEFAULT_SMOKE_GENERATIONS = 2
DEFAULT_SMOKE_SEED = 42


class SmokeExperimentError(RuntimeError):
    """
    Raised when the smoke experiment cannot prove a clean real-LLM run.
    """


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

    settings = llm or build_llm_guardrails(
        tasks_count=len(tasks),
        population_size=population_size,
        generations=generations,
        cache_path=SMOKE_CACHE_PATH,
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

    settings = llm or build_llm_guardrails(
        tasks_count=len(tasks),
        population_size=population_size,
        generations=generations,
        cache_path=SMOKE_CACHE_PATH,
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
        resolved_model = resolve_model(
            environment=environment,
            error_type=SmokeExperimentError,
        )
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
        probe_provider(
            actual_executor,
            probe_population,
            tasks,
            error_type=SmokeExperimentError,
        )

    result = runner.run()

    stats: dict = {}

    if isinstance(actual_executor, LLMExecutor):
        stats = actual_executor.execution_stats()
        validate_execution_stats(
            stats,
            error_type=SmokeExperimentError,
        )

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