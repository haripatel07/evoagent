from pydantic import BaseModel, Field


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