"""
Phase 8A — Experimental Research Protocol.

Provides the infrastructure and protocol for rigorous, repeated research
experiments that compare a fixed manual baseline genome, the initial
population, and evolved populations on the Phase 7A/7B benchmarks.

The runner always uses a real LLM executor with Phase 6A guardrails
(call budget, retries, caching) and an explicit seed. It never silently
falls back to the MockExecutor: a MockExecutor supplied to research
orchestration is rejected explicitly.

Everything in this module supports the *protocol*; it runs no large study
itself and makes no performance claims. The metadata recording depends on
opt-in evaluation recording in the evolution engine
(``EvolutionEngine(record_evaluations=True)``), so the deterministic
baseline experiment remains byte-for-byte unchanged.

Running an actual experiment requires a provider: set ``EVOAGENT_LLM_MODEL``
(and ``EVOAGENT_LLM_BASE_URL`` when needed) so that ``resolve_model`` can
select the provider model, exactly as in the Phase 6C real-LLM experiment.
"""

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from evoagent.agents.executor import AgentExecutor
from evoagent.agents.genome import (
    AgentGenome,
    PlanningStrategy,
    ReasoningStrategy,
    VerificationStrategy,
)
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import (
    load_benchmark,
    validate_benchmark,
)
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.evolution.engine import EvolutionEngine
from evoagent.evolution.factory import PopulationFactory, immigrant_factory_builder
from evoagent.evolution.individual import Individual
from evoagent.evolution.mutation import (
    GenomeMutator,
    MutationStrategy,
    validate_frozen_genes,
)
from evoagent.evolution.crossover import GenomeCrossover
from evoagent.evolution.result import (
    EvolutionResult,
    IndividualEvaluation,
)
from evoagent.evolution.selection import TournamentSelector
from evoagent.experiments.research_metrics import (
    aggregate_per_category,
    compute_improvement_metrics,
    overall_mean,
    summarize_runs,
)
from evoagent.experiments.runner_support import (
    execution_stats,
    probe_provider,
    resolve_model,
    validate_execution_stats,
)
from evoagent.llm.config import LLMExecutionConfig

DEFAULT_RESEARCH_BENCHMARK_PATH = "benchmarks/research_tasks.yaml"
DEFAULT_RESEARCH_SEED = 42
DEFAULT_RESEARCH_POPULATION_SIZE = 10
DEFAULT_RESEARCH_GENERATIONS = 5
DEFAULT_RESEARCH_RUNS = 1

DEFAULT_RESEARCH_CACHE_PATH = "results/research_cache.json"
DEFAULT_RESEARCH_RESULT_PATH = "results/research_result.json"

BASELINE_INDIVIDUAL_ID = "manual_baseline"

_PROBE_ALLOWANCE = 1
_RETRY_HEADROOM = 2


class ResearchExperimentError(RuntimeError):
    """
    Raised when a research experiment cannot be run honestly or cleanly.
    """


class BaselineConfig(BaseModel):
    """
    A fixed, manual baseline genome used as a comparison reference.

    The baseline is an explicit, human-authored configuration documented for
    comparison. It is deliberately strategy-neutral: no superiority over the
    initial or evolved population is implied — the protocol simply makes it
    possible to compare all three after real experiments are run.
    """

    model_config = ConfigDict(use_enum_values=True)

    label: str = Field(default="manual_baseline", min_length=1)
    system_prompt: str = Field(
        default="You are a coding assistant.",
        min_length=1,
    )
    planning_strategy: PlanningStrategy = PlanningStrategy.DIRECT
    reasoning_strategy: ReasoningStrategy = ReasoningStrategy.CONCISE
    verification_strategy: VerificationStrategy = VerificationStrategy.NONE
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)

    def to_genome(self, *, model: str) -> AgentGenome:
        """
        Build the baseline genome, using ``model`` for the provider.
        """

        return AgentGenome(
            model=model,
            system_prompt=self.system_prompt,
            planning_strategy=self.planning_strategy,
            reasoning_strategy=self.reasoning_strategy,
            verification_strategy=self.verification_strategy,
            temperature=self.temperature,
        )


class ResearchExperimentConfig(BaseModel):
    """
    Configuration for a research experiment.

    Defaults: the Phase 7A research benchmark, seed 42, population 10,
    generations 5, single run. Every parameter is configurable so a study
    can be re-run with different seeds, sizes, generation counts, repeated
    runs, or a different benchmark without changing code.
    """

    benchmark_path: str = DEFAULT_RESEARCH_BENCHMARK_PATH
    seed: int = Field(default=DEFAULT_RESEARCH_SEED, ge=0)
    population_size: int = Field(
        default=DEFAULT_RESEARCH_POPULATION_SIZE,
        ge=1,
    )
    generations: int = Field(default=DEFAULT_RESEARCH_GENERATIONS, ge=1)
    runs: int = Field(default=DEFAULT_RESEARCH_RUNS, ge=1)
    mutation_rate: float = Field(default=0.2, ge=0.0, le=1.0)
    tournament_size: int = Field(default=3, ge=2)
    elite_count: int = Field(default=1, ge=0)
    temperature_min: float = Field(default=0.0, ge=0.0, le=2.0)
    temperature_max: float = Field(default=1.0, ge=0.0, le=2.0)
    mutation_strategy: str = Field(
        default="independent",
        description=(
            "Mutation strategy for research runs: independent, block, "
            "single, or llm_guided. Mirrors ExperimentConfig."
        ),
    )
    record_diversity: bool = Field(
        default=False,
        description="Record unique_genome_ratio per generation.",
    )
    record_lineage: bool = Field(
        default=False,
        description="Record per-individual lineage per generation.",
    )
    diversity_preservation: bool = Field(
        default=False,
        description=(
            "Immigrant-based diversity preservation for research runs. "
            "Off by default so existing research output is unchanged."
        ),
    )
    diversity_threshold: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description=(
            "unique_genome_ratio below which preservation injects "
            "immigrants (same domain and meaning as ExperimentConfig)."
        ),
    )
    immigrant_rate: float = Field(
        default=0.25,
        ge=0.0,
        le=1.0,
        description=(
            "Population fraction requested as immigrants when preservation "
            "triggers: k = max(1, round(rate x population)), clamped to the "
            "non-elite slots."
        ),
    )
    crossover_enabled: bool = Field(
        default=False,
        description="Enable uniform per-gene crossover before mutation.",
    )
    frozen_genes: dict | None = Field(
        default=None,
        description="Optional frozen-gene mapping for ablation arms.",
    )
    model: str | None = Field(
        default=None,
        description=(
            "Provider model used for every genome. Resolved from "
            "EVOAGENT_LLM_MODEL during a real run; tests pass it directly."
        ),
    )
    baseline: BaselineConfig = Field(default_factory=BaselineConfig)
    record_evaluations: bool = Field(
        default=True,
        description=(
            "Record per-individual, per-task results for per-category "
            "research analysis. Always enabled for research runs."
        ),
    )
    record_best_genomes: bool = Field(
        default=True,
        description="Record the best genome of every generation.",
    )
    llm: LLMExecutionConfig | None = Field(
        default=None,
        description=(
            "Execution guardrails; safe defaults covering the whole "
            "multi-run experiment are computed when omitted."
        ),
    )

    @model_validator(mode="after")
    def _check_frozen_genes(self) -> "ResearchExperimentConfig":
        validate_frozen_genes(self.frozen_genes)
        return self

    @property
    def run_seeds(self) -> list[int]:
        """
        Explicit seeds used by each repeated run.

        Repeated runs use ``seed + run_index`` so every repetition is
        identifiable and reproducible. Provider outputs remain
        non-deterministic and this is recorded in the metadata.
        """

        return [self.seed + index for index in range(self.runs)]


def build_research_llm_guardrails(
    tasks_count: int,
    population_size: int,
    generations: int,
    *,
    cache_path: str,
    runs: int = 1,
    baseline_evaluations: int = 1,
) -> LLMExecutionConfig:
    """
    Build safe default guardrails for a small research experiment.

    The budget covers the entire study: every run's population x tasks x
    generations execution, the manual baseline evaluation, one preflight
    probe, and headroom for retries. Caching is enabled so identical
    provider calls are never re-charged.
    """

    required_calls = (
        runs * population_size * tasks_count * generations
        + baseline_evaluations * tasks_count
    )

    return LLMExecutionConfig(
        max_calls=required_calls + _PROBE_ALLOWANCE + _RETRY_HEADROOM,
        max_retries=2,
        retry_delay_seconds=1.0,
        use_cache=True,
        cache_path=cache_path,
        timeout_seconds=60.0,
    )


def benchmark_identifier(path: str | Path) -> dict:
    """
    Identify a benchmark deterministically.

    Combines the canonical file name with a short SHA-256 digest of the file
    bytes so a changed benchmark file is detected as a distinct benchmark.
    """

    file_path = Path(path)

    with file_path.open("rb") as file:
        digest = hashlib.sha256(file.read()).hexdigest()[:12]

    return {
        "benchmark_path": str(file_path),
        "benchmark_id": f"{file_path.name}:{digest}",
    }


def _derive_cache_path(base: str | None, phase: str) -> str | None:
    """
    Derive a phase-specific cache file from the study's base cache path.

    ``e1_cache.json`` with phase ``seed_42`` becomes ``e1_cache_seed_42.json``;
    phase ``baseline`` becomes ``e1_cache_baseline.json``. A base of None
    yields None (a fresh in-memory cache for the phase), so phase isolation
    holds whether or not the cache is persisted.
    """

    if base is None:
        return None

    path = Path(base)

    return str(path.with_name(f"{path.stem}_{phase}{path.suffix}"))


def _seed_cache_path(base: str | None, seed: int) -> str | None:
    """Cache file for one evolutionary run's seed."""

    return _derive_cache_path(base, f"seed_{seed}")


def _baseline_cache_path(base: str | None) -> str | None:
    """Cache file for the shared manual-baseline evaluation."""

    return _derive_cache_path(base, "baseline")


def run_research_experiment(
    *,
    config: ResearchExperimentConfig | None = None,
    executor: AgentExecutor | None = None,
    model: str | None = None,
    environment: dict | None = None,
    result_path: str | Path | None = None,
    experiment_id: str | None = None,
    now: datetime | None = None,
) -> dict:
    """
    Run the Phase 8A research protocol end to end.

    Executes one or more real-LLM evolutionary runs, evaluates the manual
    baseline genome with the same executor, and assembles a comparison
    report covering per-category scores for the baseline, the initial
    population (generation 0), and the evolved population (final
    generation), plus improvement metrics and repeated-run summaries.

    Args:
        config: Experiment configuration (defaults to the Phase 8A defaults:
            research benchmark, seed 42, population 10, generations 5).
        executor: Optional executor override. A MockExecutor (or any
            non-LLM executor) is rejected explicitly; research never
            silently falls back to the mock. Tests inject an LLMExecutor
            backed by a stub client.
        model: Provider model override used when ``executor`` is injected.
            Real runs resolve it from EVOAGENT_LLM_MODEL regardless.
        environment: Environment mapping for provider/model resolution.
        result_path: When provided, the report is persisted here as JSON.
        experiment_id: Explicit experiment identifier (a UUID is generated
            when omitted).
        now: Timestamp override for deterministic metadata in tests.

    Returns:
        A research report dict (metadata, benchmark identification, baseline
        / initial / evolved per-category scores, improvement metrics,
        repeated-run summaries).

    Raises:
        ResearchExperimentError: If the provider model is unset, a
            MockExecutor or non-LLM executor is supplied, the provider is
            unreachable, the call budget is exhausted mid-run, or provider
            failures occurred during evolution.
    """

    cfg = config or ResearchExperimentConfig()

    tasks = load_benchmark(cfg.benchmark_path)

    validate_benchmark(tasks)

    settings = cfg.llm or build_research_llm_guardrails(
        tasks_count=len(tasks),
        population_size=cfg.population_size,
        generations=cfg.generations,
        cache_path=DEFAULT_RESEARCH_CACHE_PATH,
        runs=cfg.runs,
        # The manual baseline is evaluated once after all runs (shared
        # control for every seed), so it is billed exactly once — not
        # once per seed. Guardrail must match the execution path.
        baseline_evaluations=1,
    )

    actual_executor, model = _resolve_research_executor(
        cfg=cfg,
        executor=executor,
        settings=settings,
        model=model,
        environment=environment,
    )

    # Per-seed cache isolation with a shared-baseline cache: the cache key
    # does not contain the seed, so distinct seeds can in principle produce
    # identical keys. Rotate the active cache file per phase — probe and
    # each run get their own seed file; the baseline gets its own file —
    # while the single execution budget (and cumulative hit/miss stats)
    # stays shared across the whole study. Validity rule: never share a
    # cache file across seeds or compared arms.
    cache_base: str | None = None
    isolate_cache = (
        isinstance(actual_executor, LLMExecutor)
        and actual_executor.execution.use_cache
    )
    if isolate_cache:
        cache_base = actual_executor.execution.cache_path
        actual_executor.set_cache_path(
            _seed_cache_path(cache_base, cfg.run_seeds[0])
        )

    if isinstance(actual_executor, LLMExecutor):
        probe_population = PopulationFactory(
            seed=cfg.seed,
            model=model,
            temperature_min=cfg.temperature_min,
            temperature_max=cfg.temperature_max,
        ).create(size=1)

        probe_provider(
            actual_executor,
            probe_population,
            tasks,
            error_type=ResearchExperimentError,
        )

    results: list[EvolutionResult] = []

    for run_index, run_seed in enumerate(cfg.run_seeds):
        if isolate_cache:
            actual_executor.set_cache_path(
                _seed_cache_path(cache_base, run_seed)
            )

        population = PopulationFactory(
            seed=run_seed,
            model=model,
            temperature_min=cfg.temperature_min,
            temperature_max=cfg.temperature_max,
        ).create(size=cfg.population_size)

        engine = EvolutionEngine(
            executor=actual_executor,
            evaluator=Evaluator(),
            fitness_calculator=FitnessCalculator(),
            selector=TournamentSelector(
                tournament_size=cfg.tournament_size,
                seed=run_seed,
            ),
            mutator=GenomeMutator(
                mutation_rate=cfg.mutation_rate,
                seed=run_seed,
                strategy=MutationStrategy(cfg.mutation_strategy),
                frozen_genes=cfg.frozen_genes,
            ),
            elite_count=cfg.elite_count,
            record_best_genomes=cfg.record_best_genomes,
            record_evaluations=cfg.record_evaluations,
            record_diversity=cfg.record_diversity,
            record_lineage=cfg.record_lineage,
            crossover_enabled=cfg.crossover_enabled,
            crossover=(
                GenomeCrossover(seed=run_seed)
                if cfg.crossover_enabled
                else None
            ),
            diversity_preservation=cfg.diversity_preservation,
            diversity_threshold=cfg.diversity_threshold,
            immigrant_rate=cfg.immigrant_rate,
            immigrant_factory_builder=immigrant_factory_builder(
                run_seed,
                model=model,
                temperature_min=cfg.temperature_min,
                temperature_max=cfg.temperature_max,
                fixed_genes=cfg.frozen_genes,
            ),
        )

        results.append(
            engine.run(
                population=population,
                tasks=tasks,
                generations=cfg.generations,
            )
        )

    stats = execution_stats(actual_executor)

    if isinstance(actual_executor, LLMExecutor):
        validate_execution_stats(
            stats,
            error_type=ResearchExperimentError,
        )

    if isolate_cache:
        actual_executor.set_cache_path(_baseline_cache_path(cache_base))

    baseline_genome = cfg.baseline.to_genome(model=model)

    baseline_evaluation = _evaluate_individual(
        executor=actual_executor,
        individual=Individual(
            id=BASELINE_INDIVIDUAL_ID,
            genome=baseline_genome,
        ),
        tasks=tasks,
    )

    primary = results[0]

    initial_group = _group_evaluations(
        primary.generations[0].evaluations,
        generation=primary.generations[0].generation,
    )
    evolved_group = _group_evaluations(
        primary.generations[-1].evaluations,
        generation=primary.generations[-1].generation,
    )

    baseline_categories = aggregate_per_category(
        tasks,
        [baseline_evaluation],
    )
    initial_categories = aggregate_per_category(tasks, initial_group)
    evolved_categories = aggregate_per_category(tasks, evolved_group)

    baseline_mean = overall_mean(tasks, [baseline_evaluation])
    initial_mean = overall_mean(tasks, initial_group)
    evolved_mean = overall_mean(tasks, evolved_group)

    improvement = {
        "baseline_to_initial": compute_improvement_metrics(
            baseline_mean,
            initial_mean,
        ),
        "baseline_to_evolved": compute_improvement_metrics(
            baseline_mean,
            evolved_mean,
        ),
        "initial_to_evolved": compute_improvement_metrics(
            initial_mean,
            evolved_mean,
        ),
    }

    generated_id = experiment_id or str(uuid.uuid4())
    timestamp = now or datetime.now(timezone.utc)

    report = {
        "experiment_id": generated_id,
        "timestamp": timestamp.isoformat(),
        "metadata": _build_metadata(
            cfg=cfg,
            model=model,
            executor=actual_executor,
            tasks=tasks,
            results=results,
            stats=stats,
            settings=settings,
            baseline_genome=baseline_genome,
            experiment_id=generated_id,
            timestamp=timestamp,
        ),
        "benchmark": benchmark_identifier(cfg.benchmark_path),
        "baseline": {
            "label": cfg.baseline.label,
            "genome": baseline_genome.model_dump(),
            "overall_mean_score": baseline_mean,
            "per_category": baseline_categories,
        },
        "initial_population": {
            "generation": primary.generations[0].generation,
            "overall_mean_score": initial_mean,
            "per_category": initial_categories,
            "best_fitness": primary.generations[0].best_fitness,
            "average_fitness": primary.generations[0].average_fitness,
        },
        "evolved_population": {
            "generation": primary.generations[-1].generation,
            "overall_mean_score": evolved_mean,
            "per_category": evolved_categories,
            "best_fitness": primary.generations[-1].best_fitness,
            "average_fitness": primary.generations[-1].average_fitness,
        },
        "improvement": improvement,
        "repeated_runs": {
            "count": len(results),
            "run_seeds": cfg.run_seeds,
            "evolved_best_fitness": summarize_runs(
                [result.best_fitness for result in results]
            ),
            "evolved_final_fitness": summarize_runs(
                [result.final_fitness for result in results]
            ),
        },
        "notes": [
            "No improvement claim is made: this report only records scores",
            "and supports comparison of baseline, initial, and evolved",
            "populations after experiments are actually run.",
            "A fixed seed controls evolutionary randomness only; LLM",
            "provider outputs are non-deterministic.",
        ],
    }

    if result_path is not None:
        _persist_report(report, result_path)

    return report


def _resolve_research_executor(
    *,
    cfg: ResearchExperimentConfig,
    executor: AgentExecutor | None,
    settings: LLMExecutionConfig,
    model: str | None,
    environment: dict | None,
) -> tuple[AgentExecutor, str]:
    """
    Build or validate the executor for a research run.

    Research requires a real LLM executor. When no executor is supplied the
    provider model is resolved from the environment and an LLMExecutor is
    built from it. A MockExecutor (or any non-LLM executor supplied
    directly) is rejected explicitly instead of being silently used.
    """

    if executor is not None:
        if isinstance(executor, MockExecutor):
            raise ResearchExperimentError(
                "Research experiments require a real LLM executor; "
                "MockExecutor is rejected because silently substituting it "
                "would produce a fabricated (not genuine) experiment."
            )

        if not isinstance(executor, LLMExecutor):
            raise ResearchExperimentError(
                "Research experiments require an LLMExecutor backed by a "
                f"real provider; got {type(executor).__name__}."
            )

        model = cfg.model or model or "mock-model"

        return executor, model

    model = resolve_model(
        environment=environment,
        error_type=ResearchExperimentError,
    )

    return LLMExecutor.from_env(execution=settings), model


def _evaluate_individual(
    executor: AgentExecutor,
    individual: Individual,
    tasks: list[BenchmarkTask],
) -> IndividualEvaluation:
    """
    Evaluate one genome against every task, recording per-task results.
    """

    evaluator = Evaluator()

    task_results = []

    for task in tasks:
        execution = executor.execute(
            agent_id=individual.id,
            genome=individual.genome,
            task=task,
        )

        task_results.append(
            evaluator.evaluate(
                execution_result=execution,
                task=task,
            )
        )

    return IndividualEvaluation(
        individual_id=individual.id,
        task_results=task_results,
    )


def _group_evaluations(
    evaluations: list[IndividualEvaluation] | None,
    *,
    generation: int,
) -> list[IndividualEvaluation]:
    """
    Return a generation's per-individual evaluations or fail clearly.
    """

    if not evaluations:
        raise ResearchExperimentError(
            f"Generation {generation} has no recorded evaluations; enable "
            "evaluation recording for research experiments."
        )

    return evaluations


def _build_metadata(
    *,
    cfg: ResearchExperimentConfig,
    model: str,
    executor: AgentExecutor,
    tasks: list[BenchmarkTask],
    results: list[EvolutionResult],
    stats: dict,
    settings: LLMExecutionConfig,
    baseline_genome: AgentGenome,
    experiment_id: str,
    timestamp: datetime,
) -> dict:
    """
    Assemble provenance metadata for the research report.

    Everything needed to reproduce or identify the experiment is recorded
    except secrets: an API key is reduced to an api_key_configured boolean.
    """

    if isinstance(executor, LLMExecutor):
        provider = {
            "base_url": executor.settings.base_url,
            "api_key_configured": bool(executor.settings.api_key),
            "timeout_seconds": executor.settings.timeout_seconds,
            "default_max_tokens": executor.settings.default_max_tokens,
            "model": model,
        }
    else:
        provider = {
            "executor_override": type(executor).__name__,
        }

    return {
        "experiment": "research-evolution",
        "experiment_id": experiment_id,
        "timestamp": timestamp.isoformat(),
        "executor": type(executor).__name__,
        "provider": provider,
        "configuration": {
            "benchmark_path": cfg.benchmark_path,
            "seed": cfg.seed,
            "run_seeds": cfg.run_seeds,
            "runs": cfg.runs,
            "population_size": cfg.population_size,
            "generations": cfg.generations,
            "task_count": len(tasks),
            "mutation_rate": cfg.mutation_rate,
            "tournament_size": cfg.tournament_size,
            "elite_count": cfg.elite_count,
            "temperature_min": cfg.temperature_min,
            "temperature_max": cfg.temperature_max,
            "model": model,
            "mutation_strategy": cfg.mutation_strategy,
            "record_diversity": cfg.record_diversity,
            "record_lineage": cfg.record_lineage,
            "diversity_preservation": cfg.diversity_preservation,
            "diversity_threshold": cfg.diversity_threshold,
            "immigrant_rate": cfg.immigrant_rate,
            "crossover_enabled": cfg.crossover_enabled,
            "frozen_genes": cfg.frozen_genes,
            "record_evaluations": cfg.record_evaluations,
            "record_best_genomes": cfg.record_best_genomes,
        },
        "llm_guardrails": settings.model_dump(),
        "llm_execution": stats,
        "baseline": {
            "label": cfg.baseline.label,
            "genome": baseline_genome.model_dump(),
        },
        "fitness_progression": [
            {
                "run": run_index,
                "seed": cfg.run_seeds[run_index],
                "generations": [
                    {
                        "generation": generation.generation,
                        "best_fitness": generation.best_fitness,
                        "average_fitness": generation.average_fitness,
                        "best_agent_id": generation.best_agent_id,
                        "diversity": generation.diversity,
                        "diversity_population_size": (
                            generation.diversity_population_size
                        ),
                        "preservation_triggered": (
                            generation.preservation_triggered
                        ),
                        "immigrant_count": generation.immigrant_count,
                        "diversity_before": generation.diversity_before,
                        "diversity_after": generation.diversity_after,
                        "lineage": (
                            [record.model_dump() for record in generation.lineage]
                            if generation.lineage is not None
                            else None
                        ),
                    }
                    for generation in result.generations
                ],
                "best_fitness": result.best_fitness,
                "final_fitness": result.final_fitness,
            }
            for run_index, result in enumerate(results)
        ],
        "reproducibility_note": (
            "Explicit seeds control population creation, selection, and "
            "mutation in every repeated run. LLM provider outputs are "
            "non-deterministic, so a fixed seed does NOT make a research "
            "run fully deterministic."
        ),
        "limitations_note": (
            "No significance tests are performed; repeated-run summaries "
            "report only mean and standard deviation. No improvement claim "
            "is made before real experiments are run."
        ),
    }


def _persist_report(report: dict, path: str | Path) -> None:
    """
    Persist the research report as JSON (secrets are never present).
    """

    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            report,
            file,
            indent=2,
        )