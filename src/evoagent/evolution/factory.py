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
        temperature_min: float = 0.0,
        temperature_max: float = 1.0,
    ) -> None:
        if not 0.0 <= temperature_min <= 2.0:
            raise ValueError(
                "temperature_min must be between 0.0 and 2.0."
            )
        if not 0.0 <= temperature_max <= 2.0:
            raise ValueError(
                "temperature_max must be between 0.0 and 2.0."
            )
        if temperature_min > temperature_max:
            raise ValueError(
                "temperature_min cannot exceed temperature_max."
            )

        self._random = random.Random(seed)
        self._model = model
        self._temperature_min = temperature_min
        self._temperature_max = temperature_max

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
                self._random.uniform(
                    self._temperature_min,
                    self._temperature_max,
                ),
                2,
            ),
        )

        return Individual(
            id=f"agent_{index + 1:03d}",
            genome=genome,
        )