from pydantic import BaseModel, Field

from evoagent.evaluation.result import EvaluationResult



def compute_diversity(individuals: list) -> float:
    """Simple population diversity: ratio of unique genomes (0-1)."""
    if not individuals:
        return 0.0
    unique = len({ind.genome.model_dump_json() for ind in individuals if hasattr(ind, "genome") and ind.genome})
    return unique / len(individuals)

class IndividualEvaluation(BaseModel):
    """
    Per-task evaluation results for one individual in one generation.

    Used only for research experiments (Phase 8) that need per-task and
    per-category analysis in addition to the standard fitness summary.
    """

    individual_id: str = Field(min_length=1)
    task_results: list[EvaluationResult] = Field(min_length=1)


class LineageRecord(BaseModel):
    """
    Provenance for one individual in one generation.

    Only recorded when ExperimentConfig.record_lineage is True.
    """

    agent_id: str = Field(min_length=1)
    qualified_id: str = Field(min_length=1)
    origin: str = Field(
        description=(
            "One of: initial, elitism, mutation, crossover, immigrant."
        ),
    )
    parent_ids: list[str] = Field(default_factory=list)
    generation: int = Field(ge=0)


class GenerationResult(BaseModel):
    """
    Summary of one evolutionary generation.

    best_genome is optional and only populated when the engine is asked to
    record genomes, so the deterministic baseline output stays unchanged.
    """

    generation: int = Field(ge=0)
    best_fitness: float = Field(ge=0.0, le=1.0)
    average_fitness: float = Field(ge=0.0, le=1.0)
    best_agent_id: str = Field(min_length=1)
    best_genome: dict | None = None
    evaluations: list[IndividualEvaluation] | None = Field(
        default=None,
        description=(
            "Optional per-individual, per-task evaluation results. Only "
            "recorded when the engine is explicitly asked to, so the "
            "deterministic baseline output stays unchanged."
        ),
    )
    diversity: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description=(
            "unique_genome_ratio for this generation. Only recorded when "
            "ExperimentConfig.record_diversity is True."
        ),
    )
    diversity_population_size: int | None = Field(
        default=None,
        ge=1,
        description=(
            "Population size used as the diversity denominator. Only "
            "recorded when record_diversity is True."
        ),
    )
    lineage: list[LineageRecord] | None = Field(
        default=None,
        description=(
            "Per-individual lineage records. Only recorded when "
            "ExperimentConfig.record_lineage is True."
        ),
    )
    preservation_triggered: bool | None = Field(
        default=None,
        description=(
            "True when at least one immigrant was injected while this "
            "generation's population was being built. None when diversity "
            "preservation is disabled or this is generation 0 (the initial "
            "population is never a preservation target)."
        ),
    )
    immigrant_count: int | None = Field(
        default=None,
        ge=0,
        description=(
            "Number of immigrants injected while building this generation. "
            "None when preservation is disabled or the step did not run."
        ),
    )
    diversity_before: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description=(
            "unique_genome_ratio of this generation's population as created "
            "by the normal pipeline, before any immigrant replacement. "
            "Recorded whenever the preservation step runs (both when it "
            "triggers and when diversity is at or above the threshold), so "
            "the threshold comparison is auditable. None when preservation "
            "is disabled."
        ),
    )
    diversity_after: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description=(
            "unique_genome_ratio after the preservation step. Equals "
            "diversity_before when nothing was injected, and equals the "
            "generation's recorded diversity when immigrants were added. "
            "Never inferred or back-filled: computed from the actual "
            "population. None when preservation is disabled."
        ),
    )


class EvolutionResult(BaseModel):
    """
    Complete result of an evolutionary experiment.

    Metadata is optional and ignored by the core pipeline. Experiments that
    need to persist provenance (configuration, executor, execution
    statistics) attach it here so the standard result format and save path
    remain the single source of truth.
    """

    generations: list[GenerationResult] = Field(min_length=1)
    metadata: dict | None = None
    stopped_early: bool | None = Field(
        default=None,
        description=(
            "True when the engine stopped before the requested generation "
            "count because best fitness was flat for "
            "early_stop_flat_generations consecutive generations. None "
            "(the default) is omitted by save_result, so every historical "
            "run's recorded output stays byte-for-byte identical."
        ),
    )

    @property
    def best_fitness(self) -> float:
        return max(
            generation.best_fitness
            for generation in self.generations
        )

    @property
    def final_fitness(self) -> float:
        return self.generations[-1].best_fitness
