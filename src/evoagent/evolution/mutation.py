import random
from enum import Enum

class MutationStrategy(str, Enum):
    """Configurable mutation strategies (backward-compatible; default INDEPENDENT)."""
    INDEPENDENT = "independent"
    BLOCK = "block"
    SINGLE = "single"



from evoagent.agents.genome import (
    AgentGenome,
    PlanningStrategy,
    ReasoningStrategy,
    VerificationStrategy,
)


class GenomeMutator:
    """
    Produces mutated variants of AgentGenome instances.

    Each mutable gene has an independent probability of mutation.
    """

    def __init__(
        self,
        mutation_rate: float = 0.2,
        seed: int | None = None,
        strategy: MutationStrategy = MutationStrategy.INDEPENDENT,
    ) -> None:
        if not 0.0 <= mutation_rate <= 1.0:
            raise ValueError(
                "Mutation rate must be between 0.0 and 1.0."
            )

        self.mutation_rate = mutation_rate
        self.strategy = strategy
        self._random = random.Random(seed)

    def mutate(self, genome: AgentGenome) -> AgentGenome:
        data = genome.model_dump()
        if self.strategy == MutationStrategy.BLOCK:
            if self._should_mutate():
                for key, choices in [
                    ("planning_strategy", PlanningStrategy),
                    ("reasoning_strategy", ReasoningStrategy),
                    ("verification_strategy", VerificationStrategy),
                ]:
                    data[key] = self._different_value(
                        current=getattr(genome, key), choices=list(choices)
                    ).value
                data["temperature"] = self._mutate_temperature(genome.temperature)
        elif self.strategy == MutationStrategy.SINGLE:
            mutable = [
                ("planning_strategy", PlanningStrategy),
                ("reasoning_strategy", ReasoningStrategy),
                ("verification_strategy", VerificationStrategy),
                ("temperature", None),
            ]
            if self._should_mutate():
                key, choices = self._random.choice(mutable)
                if choices is not None:
                    data[key] = self._different_value(
                        current=getattr(genome, key), choices=list(choices)
                    ).value
                else:
                    data["temperature"] = self._mutate_temperature(genome.temperature)
        else:  # INDEPENDENT (default)
            if self._should_mutate():
                data["planning_strategy"] = self._different_value(
                    current=genome.planning_strategy, choices=list(PlanningStrategy)
                ).value
            if self._should_mutate():
                data["reasoning_strategy"] = self._different_value(
                    current=genome.reasoning_strategy, choices=list(ReasoningStrategy)
                ).value
            if self._should_mutate():
                data["verification_strategy"] = self._different_value(
                    current=genome.verification_strategy, choices=list(VerificationStrategy)
                ).value
            if self._should_mutate():
                data["temperature"] = self._mutate_temperature(genome.temperature)
        return AgentGenome.model_validate(data)

    def _should_mutate(self) -> bool:
        return self._random.random() < self.mutation_rate

    def _different_value(self, current, choices):
        alternatives = [
            choice
            for choice in choices
            if choice.value != current
        ]

        return self._random.choice(alternatives)

    def _mutate_temperature(self, current: float) -> float:
        """
        Apply a small random change to temperature.
        """

        delta = self._random.uniform(-0.2, 0.2)

        return round(
            max(0.0, min(1.0, current + delta)),
            2,
        )