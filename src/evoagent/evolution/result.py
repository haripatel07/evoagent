from pydantic import BaseModel, Field


class GenerationResult(BaseModel):
    """
    Summary of one evolutionary generation.
    """

    generation: int = Field(ge=0)
    best_fitness: float = Field(ge=0.0, le=1.0)
    average_fitness: float = Field(ge=0.0, le=1.0)
    best_agent_id: str = Field(min_length=1)


class EvolutionResult(BaseModel):
    """
    Complete result of an evolutionary experiment.
    """

    generations: list[GenerationResult] = Field(min_length=1)

    @property
    def best_fitness(self) -> float:
        return max(
            generation.best_fitness
            for generation in self.generations
        )

    @property
    def final_fitness(self) -> float:
        return self.generations[-1].best_fitness