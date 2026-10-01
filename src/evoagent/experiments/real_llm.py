"""
Phase 6C — first genuine real-LLM evolutionary experiment.

Runs the same provider-backed pipeline as the Phase 6B smoke experiment
(real provider -> LLMClient -> LLMExecutor -> Agent -> benchmark tasks ->
Evaluator -> Fitness -> EvolutionEngine -> next generation), but with a
slightly larger population and the best genome of every generation recorded
in the persisted result. This is still a deliberately small, cost-controlled
first experiment, not a performance benchmark.

What this experiment proves:
    - Real LLM responses are received from a live provider.
    - Multiple genomes are evaluated against every task.
    - Fitness is calculated from actual provider outputs.
    - Tournament selection, mutation, and elitism run across generations.
    - Later generations are evaluated against fresh (mutated) genomes.
    - Best fitness, average fitness, and the best genome per generation are
      persisted with full provenance metadata.

What it does NOT prove:
    - That LLM evolution outperforms any baseline. With an exact-match
      evaluator and a tiny task set, one small run is not evidence of
      improvement.
    - Reproducible LLM outputs. The fixed seed controls only evolutionary
      randomness; provider outputs are non-deterministic.

Safety: like the smoke experiment, this runner never silently falls back to
the MockExecutor. It uses an injected executor (tests/introspection) or a
real LLMExecutor built from the environment, probes the provider before the
run, and fails clearly if the provider is unreachable, the budget is
exhausted, or provider failures occur.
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

REAL_LLM_BENCHMARK_PATH = "benchmarks/smoke_llm_tasks.yaml"
REAL_LLM_RESULT_PATH = "results/real_llm_result.json"
REAL_LLM_CACHE_PATH = "results/real_llm_cache.json"

DEFAULT_REAL_LLM_POPULATION_SIZE = 5
DEFAULT_REAL_LLM_GENERATIONS = 2
DEFAULT_REAL_LLM_SEED = 42
DEFAULT_REAL_LLM_TEMPERATURE_MAX = 0.4


class RealLLMExperimentError(RuntimeError):
    """
    Raised when the real-LLM experiment cannot prove a clean run.
    """


def build_real_llm_config(
    *,
    population_size: int = DEFAULT_REAL_LLM_POPULATION_SIZE,
    generations: int = DEFAULT_REAL_LLM_GENERATIONS,
    seed: int = DEFAULT_REAL_LLM_SEED,
    temperature_min: float = 0.0,
    temperature_max: float = DEFAULT_REAL_LLM_TEMPERATURE_MAX,
    model: str = "mock-model",
    benchmark_path: str = REAL_LLM_BENCHMARK_PATH,
    llm: LLMExecutionConfig | None = None,
) -> ExperimentConfig:
    """
    Build the small, cost-controlled real-LLM experiment configuration.

    The config selects executor_name="llm", records the best genome of every
    generation, and constrains initial population temperatures to a
    lower-than-default range for more stable (more reproducible) outputs.
    """
    if temperature_min > temperature_max:
        raise ValueError(
            "temperature_min cannot exceed temperature_max."
        )

    tasks = load_benchmark(benchmark_path)

    settings = llm or build_llm_guardrails(
        tasks_count=len(tasks),
        population_size=population_size,
        generations=generations,
        cache_path=REAL_LLM_CACHE_PATH,
    )

    return ExperimentConfig(
        population_size=population_size,
        generations=generations,
        mutation_rate=0.2,
        tournament_size=3,
        elite_count=1,
        seed=seed,
        model=model,
        temperature_min=temperature_min,
        temperature_max=temperature_max,
        benchmark_path=benchmark_path,
        executor_name="llm",
        record_best_genomes=True,
        llm=settings,
    )


def run_real_llm_experiment(
    *,
    population_size: int = DEFAULT_REAL_LLM_POPULATION_SIZE,
    generations: int = DEFAULT_REAL_LLM_GENERATIONS,
    seed: int = DEFAULT_REAL_LLM_SEED,
    temperature_min: float = 0.0,
    temperature_max: float = DEFAULT_REAL_LLM_TEMPERATURE_MAX,
    model: str | None = None,
    benchmark_path: str = REAL_LLM_BENCHMARK_PATH,
    result_path: str | Path | None = None,
    llm: LLMExecutionConfig | None = None,
    executor: AgentExecutor | None = None,
    environment: dict | None = None,
) -> EvolutionResult:
    """
    Run the Phase 6C real-LLM experiment end to end.

    Args:
        population_size: Small experiment population size.
        generations: Small generation count (2-3 for the first run).
        seed: Random seed controlling only evolutionary randomness.
        temperature_min / temperature_max: Initial temperature range.
        model: Provider model for genomes. Real runs must set it via
            EVOAGENT_LLM_MODEL; tests provide it directly.
        benchmark_path: Benchmark file (defaults to the small smoke set).
        result_path: Where to persist the result JSON. When omitted, the
            result is returned in memory and nothing is written to disk.
        llm: Execution guardrails; safe defaults are computed when omitted.
        executor: Optional executor override (used by network-free tests).
        environment: Environment mapping for provider/model resolution.

    Returns:
        The completed EvolutionResult with metadata and best genomes.

    Raises:
        RealLLMExperimentError: If the provider model is unset, the provider
            cannot be reached, the call budget is exhausted mid-run, or
            provider failures occurred during evolution.
    """
    tasks = load_benchmark(benchmark_path)

    settings = llm or build_llm_guardrails(
        tasks_count=len(tasks),
        population_size=population_size,
        generations=generations,
        cache_path=REAL_LLM_CACHE_PATH,
    )

    if executor is not None:
        config = build_real_llm_config(
            population_size=population_size,
            generations=generations,
            seed=seed,
            temperature_min=temperature_min,
            temperature_max=temperature_max,
            model="mock-model" if model is None else model,
            benchmark_path=benchmark_path,
            llm=settings,
        )
        actual_executor: AgentExecutor = executor
    else:
        resolved_model = resolve_model(
            environment=environment,
            error_type=RealLLMExperimentError,
        )
        config = build_real_llm_config(
            population_size=population_size,
            generations=generations,
            seed=seed,
            temperature_min=temperature_min,
            temperature_max=temperature_max,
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
            temperature_min=temperature_min,
            temperature_max=temperature_max,
        ).create(size=1)
        probe_provider(
            actual_executor,
            probe_population,
            tasks,
            error_type=RealLLMExperimentError,
        )

    result = runner.run()

    stats: dict = {}

    if isinstance(actual_executor, LLMExecutor):
        stats = actual_executor.execution_stats()
        validate_execution_stats(
            stats,
            error_type=RealLLMExperimentError,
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


def compare_generations(result: EvolutionResult) -> dict:
    """
    Summarize generation 0 against the final generation.

    A convenience for reporting; improvement claims from a single small run
    must stay measured.
    """
    first = result.generations[0]
    last = result.generations[-1]

    return {
        "generation_0_best": first.best_fitness,
        "generation_0_average": first.average_fitness,
        "final_generation_best": last.best_fitness,
        "final_generation_average": last.average_fitness,
        "best_fitness_overall": result.best_fitness,
        "generations": len(result.generations),
    }


def _build_metadata(
    config: ExperimentConfig,
    executor: AgentExecutor,
    tasks: list[BenchmarkTask],
    result: EvolutionResult,
    stats: dict,
) -> dict:
    """
    Assemble provenance metadata for the real-LLM experiment result.

    Everything needed to interpret the run is recorded except secrets: the
    API key is reduced to an api_key_configured boolean.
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
        "experiment": "real-llm-evolution",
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
            "temperature_min": config.temperature_min,
            "temperature_max": config.temperature_max,
            "mutation_strategy": config.mutation_strategy,
            "frozen_genes": config.frozen_genes,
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
        "comparison": compare_generations(result),
        "best_genomes": [
            {
                "generation": generation.generation,
                "best_agent_id": generation.best_agent_id,
                "best_genome": generation.best_genome,
            }
            for generation in result.generations
            if generation.best_genome is not None
        ],
        "reproducibility_note": (
            "The fixed seed controls only evolutionary randomness; LLM "
            "provider outputs are non-deterministic, so a fixed seed does "
            "NOT make this experiment fully deterministic."
        ),
        "limitations_note": (
            "Single small run with an exact-match evaluator on a tiny task "
            "set; no improvement claim is made from this result alone."
        ),
    }