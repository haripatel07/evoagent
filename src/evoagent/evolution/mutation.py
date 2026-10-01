import random
from enum import Enum

class MutationStrategy(str, Enum):
    """Configurable mutation strategies (backward-compatible; default INDEPENDENT)."""
    INDEPENDENT = "independent"
    BLOCK = "block"
    SINGLE = "single"
    LLM_GUIDED = "llm_guided"



from evoagent.agents.genome import (
    AgentGenome,
    PlanningStrategy,
    ReasoningStrategy,
    VerificationStrategy,
)

# The four mutable ablation genes (A13). model/system_prompt are fixed
# experiment attributes, never ablatable.
ABLATION_GENES = frozenset(
    {
        "planning_strategy",
        "reasoning_strategy",
        "verification_strategy",
        "temperature",
    }
)


def validate_frozen_genes(frozen_genes: dict | None) -> dict | None:
    """
    Reject unknown ablation gene names. Values are validated later by
    AgentGenome when applied.
    """
    if not frozen_genes:
        return frozen_genes
    unknown = set(frozen_genes) - ABLATION_GENES
    if unknown:
        raise ValueError(
            "Unknown frozen gene(s): "
            + ", ".join(sorted(unknown))
            + ". Allowed: "
            + ", ".join(sorted(ABLATION_GENES))
        )
    return frozen_genes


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
        frozen_genes: dict | None = None,
    ) -> None:
        if not 0.0 <= mutation_rate <= 1.0:
            raise ValueError(
                "Mutation rate must be between 0.0 and 1.0."
            )

        self.mutation_rate = mutation_rate
        self.strategy = strategy
        validate_frozen_genes(frozen_genes)
        self.frozen_genes = dict(frozen_genes) if frozen_genes else {}
        self._random = random.Random(seed)

    def mutate(self, genome: AgentGenome) -> AgentGenome:
        data = genome.model_dump()
        if self.strategy == MutationStrategy.LLM_GUIDED:
            # LLM-guided path is handled by LLGuidedMutator; the base
            # GenomeMutator never makes network calls. Fall back to
            # independent behavior only if constructed directly with this
            # strategy (fail-safe: no silent network use).
            strategy_branch = MutationStrategy.INDEPENDENT
        else:
            strategy_branch = self.strategy

        if strategy_branch == MutationStrategy.BLOCK:
            if self._should_mutate():
                for key, choices in [
                    ("planning_strategy", PlanningStrategy),
                    ("reasoning_strategy", ReasoningStrategy),
                    ("verification_strategy", VerificationStrategy),
                ]:
                    if key in self.frozen_genes:
                        continue
                    data[key] = self._different_value(
                        current=getattr(genome, key), choices=list(choices)
                    ).value
                if "temperature" not in self.frozen_genes:
                    data["temperature"] = self._mutate_temperature(genome.temperature)
        elif strategy_branch == MutationStrategy.SINGLE:
            mutable = [
                ("planning_strategy", PlanningStrategy),
                ("reasoning_strategy", ReasoningStrategy),
                ("verification_strategy", VerificationStrategy),
                ("temperature", None),
            ]
            if self.frozen_genes:
                mutable = [
                    (key, choices)
                    for key, choices in mutable
                    if key not in self.frozen_genes
                ]
            if self._should_mutate() and mutable:
                key, choices = self._random.choice(mutable)
                if choices is not None:
                    data[key] = self._different_value(
                        current=getattr(genome, key), choices=list(choices)
                    ).value
                else:
                    data["temperature"] = self._mutate_temperature(genome.temperature)
        else:  # INDEPENDENT (default)
            if "planning_strategy" not in self.frozen_genes and self._should_mutate():
                data["planning_strategy"] = self._different_value(
                    current=genome.planning_strategy, choices=list(PlanningStrategy)
                ).value
            if "reasoning_strategy" not in self.frozen_genes and self._should_mutate():
                data["reasoning_strategy"] = self._different_value(
                    current=genome.reasoning_strategy, choices=list(ReasoningStrategy)
                ).value
            if "verification_strategy" not in self.frozen_genes and self._should_mutate():
                data["verification_strategy"] = self._different_value(
                    current=genome.verification_strategy, choices=list(VerificationStrategy)
                ).value
            if "temperature" not in self.frozen_genes and self._should_mutate():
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
