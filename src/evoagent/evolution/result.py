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

    @property
    def best_fitness(self) -> float:
        return max(
            generation.best_fitness
            for generation in self.generations
        )

    @property
    def final_fitness(self) -> float:
        return self.generations[-1].best_fitness