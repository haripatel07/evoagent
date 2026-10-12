import random
from collections.abc import Callable

from evoagent.agents.genome import (
    AgentGenome,
    PlanningStrategy,
    ReasoningStrategy,
    VerificationStrategy,
)
from evoagent.evolution.individual import Individual
from evoagent.evolution.mutation import validate_frozen_genes
from evoagent.evolution.population import Population

# Generation-dependent seed offset for diversity-preservation immigrants.
# Distinct generations must draw from distinct random streams, and the
# derivation must never collide with the experiment's own base seed.
IMMIGRANT_SEED_STRIDE = 1_000_003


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
        fixed_genes: dict | None = None,
        initial_genomes: list[AgentGenome] | None = None,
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

        validate_frozen_genes(fixed_genes)
        self._random = random.Random(seed)
        self._model = model
        self._temperature_min = temperature_min
        self._temperature_max = temperature_max
        self.fixed_genes = dict(fixed_genes) if fixed_genes else {}
        # Optional hand-designed initial genomes (case study): the first
        # len(initial_genomes) individuals use these genomes verbatim;
        # the rest are factory-generated as usual. None (default) keeps
        # the historical all-generated population.
        self.initial_genomes = (
            list(initial_genomes) if initial_genomes else None
        )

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

        if (
            self.initial_genomes is not None
            and len(self.initial_genomes) > size
        ):
            raise ValueError(
                "initial_genomes cannot exceed the population size "
                f"({len(self.initial_genomes)} > {size})."
            )

        individuals = [
            self._create_individual(index)
            for index in range(size)
        ]

        return Population(
            generation=generation,
            individuals=individuals,
        )

    def _create_individual(self, index: int) -> Individual:
        if (
            self.initial_genomes is not None
            and index < len(self.initial_genomes)
        ):
            return Individual(
                id=f"agent_{index + 1:03d}",
                genome=self.initial_genomes[index],
            )

        planning = self.fixed_genes.get(
            "planning_strategy",
            self._random.choice(list(PlanningStrategy)),
        )
        reasoning = self.fixed_genes.get(
            "reasoning_strategy",
            self._random.choice(list(ReasoningStrategy)),
        )
        verification = self.fixed_genes.get(
            "verification_strategy",
            self._random.choice(list(VerificationStrategy)),
        )
        if "temperature" in self.fixed_genes:
            temperature = float(self.fixed_genes["temperature"])
        else:
            temperature = round(
                self._random.uniform(
                    self._temperature_min,
                    self._temperature_max,
                ),
                2,
            )

        genome = AgentGenome(
            model=self._model,
            system_prompt="You are a coding assistant.",
            planning_strategy=planning,
            reasoning_strategy=reasoning,
            verification_strategy=verification,
            temperature=temperature,
        )

        return Individual(
            id=f"agent_{index + 1:03d}",
            genome=genome,
        )


def immigrant_factory_builder(
    base_seed: int,
    *,
    model: str = "mock-model",
    temperature_min: float = 0.0,
    temperature_max: float = 1.0,
    fixed_genes: dict | None = None,
) -> Callable[[int], PopulationFactory]:
    """
    Build the factory used for diversity-preservation immigrants (E8).

    Returns a callable that, given the generation being created, yields a
    fresh ``PopulationFactory`` seeded with the documented derived seed::

        seed(generation) = base_seed + IMMIGRANT_SEED_STRIDE * (generation + 1)

    so every generation draws from its own deterministic stream (the offset
    guarantees the derived seed never equals ``base_seed``). Immigrants are
    therefore reproducible under a fixed seed, generation-dependent, and
    built by the same factory that creates the initial population — no
    second genome-generation implementation. The factory performs no LLM
    calls.
    """

    def build(generation: int) -> PopulationFactory:
        return PopulationFactory(
            seed=base_seed + IMMIGRANT_SEED_STRIDE * (generation + 1),
            model=model,
            temperature_min=temperature_min,
            temperature_max=temperature_max,
            fixed_genes=fixed_genes,
        )

    return build
