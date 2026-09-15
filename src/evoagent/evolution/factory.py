import random

from evoagent.agents.genome import (
    AgentGenome,
    PlanningStrategy,
    ReasoningStrategy,
    VerificationStrategy,
)
from evoagent.evolution.individual import Individual
from evoagent.evolution.population import Population


class PopulationFactory:
    """
    Creates initial populations of candidate agents.
    """

    def __init__(
        self,
        seed: int | None = None,
        *,
        model: str = "mock-model",
    ) -> None:
        self._random = random.Random(seed)
        self._model = model

    def create(
        self,
        size: int,
        generation: int = 0,
    ) -> Population:
        """
        Create an initial population.

        Args:
            size: Number of individuals.
            generation: Generation number.

        Returns:
            A new Population.
        """

        if size < 1:
            raise ValueError("Population size must be at least 1.")

        individuals = [
            self._create_individual(index)
            for index in range(size)
        ]

        return Population(
            generation=generation,
            individuals=individuals,
        )

    def _create_individual(self, index: int) -> Individual:
        genome = AgentGenome(
            model=self._model,
            system_prompt="You are a coding assistant.",
            planning_strategy=self._random.choice(
                list(PlanningStrategy)
            ),
            reasoning_strategy=self._random.choice(
                list(ReasoningStrategy)
            ),
            verification_strategy=self._random.choice(
                list(VerificationStrategy)
            ),
            temperature=round(
                self._random.uniform(0.0, 1.0),
                2,
            ),
        )

        return Individual(
            id=f"agent_{index + 1:03d}",
            genome=genome,
        )