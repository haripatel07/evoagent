import pytest

from evoagent.agents.genome import AgentGenome
from evoagent.evolution.mutation import GenomeMutator


def create_genome() -> AgentGenome:
    return AgentGenome(
        model="mock-model",
        system_prompt="You are a coding assistant.",
        planning_strategy="direct",
        reasoning_strategy="concise",
        verification_strategy="none",
        temperature=0.5,
    )


def test_mutation_rate_must_be_between_zero_and_one():
    with pytest.raises(ValueError):
        GenomeMutator(mutation_rate=-0.1)

    with pytest.raises(ValueError):
        GenomeMutator(mutation_rate=1.1)


def test_zero_mutation_rate_preserves_genome():
    genome = create_genome()

    mutator = GenomeMutator(
        mutation_rate=0.0,
        seed=42,
    )

    mutated = mutator.mutate(genome)

    assert mutated == genome


def test_mutation_does_not_modify_original_genome():
    genome = create_genome()

    original = genome.model_copy(deep=True)

    mutator = GenomeMutator(
        mutation_rate=1.0,
        seed=42,
    )

    mutator.mutate(genome)

    assert genome == original


def test_full_mutation_changes_at_least_one_gene():
    genome = create_genome()

    mutator = GenomeMutator(
        mutation_rate=1.0,
        seed=42,
    )

    mutated = mutator.mutate(genome)

    assert mutated != genome


def test_mutated_genome_remains_valid():
    genome = create_genome()

    mutator = GenomeMutator(
        mutation_rate=1.0,
        seed=42,
    )

    mutated = mutator.mutate(genome)

    assert 0.0 <= mutated.temperature <= 2.0
    assert mutated.model == genome.model
    assert mutated.system_prompt == genome.system_prompt


def test_mutation_is_reproducible_with_same_seed():
    genome = create_genome()

    mutator_a = GenomeMutator(
        mutation_rate=0.5,
        seed=42,
    )

    mutator_b = GenomeMutator(
        mutation_rate=0.5,
        seed=42,
    )

    mutated_a = mutator_a.mutate(genome)
    mutated_b = mutator_b.mutate(genome)

    assert mutated_a == mutated_b


def test_zero_mutation_rate_keeps_all_genes():
    genome = create_genome()

    mutator = GenomeMutator(
        mutation_rate=0.0,
        seed=42,
    )

    mutated = mutator.mutate(genome)

    assert mutated.planning_strategy == genome.planning_strategy
    assert mutated.reasoning_strategy == genome.reasoning_strategy
    assert mutated.verification_strategy == genome.verification_strategy
    assert mutated.temperature == genome.temperature