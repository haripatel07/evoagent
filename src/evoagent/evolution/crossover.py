"""
Uniform per-gene crossover over mutable genome loci (A1).

Mutable loci: planning_strategy, reasoning_strategy,
verification_strategy, temperature.

model and system_prompt are experiment-fixed and always inherited from
parent A. Temperature is selected from one parent (never averaged).

Disabled by default: ExperimentConfig.crossover_enabled=False preserves
existing selection → mutation behavior.
"""

import random

from evoagent.agents.genome import AgentGenome


class GenomeCrossover:
    """
    Uniform per-gene crossover between two parent genomes.

    For each mutable locus, a seeded Random chooses parent A or B.
    """

    def __init__(self, seed: int | None = None) -> None:
        self._random = random.Random(seed)

    def crossover(
        self,
        parent_a: AgentGenome,
        parent_b: AgentGenome,
    ) -> AgentGenome:
        """
        Produce one child genome via uniform per-gene crossover.

        - model and system_prompt always come from parent A (experiment-fixed).
        - planning_strategy, reasoning_strategy, verification_strategy,
          temperature each come from A or B based on a seeded coin flip.
        """
        data_a = parent_a.model_dump()
        data_b = parent_b.model_dump()

        child = {
            "model": data_a["model"],
            "system_prompt": data_a["system_prompt"],
        }

        for locus in (
            "planning_strategy",
            "reasoning_strategy",
            "verification_strategy",
            "temperature",
        ):
            if self._random.random() < 0.5:
                child[locus] = data_a[locus]
            else:
                child[locus] = data_b[locus]

        return AgentGenome.model_validate(child)
