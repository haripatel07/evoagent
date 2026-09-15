import pytest

from evoagent.evolution.factory import PopulationFactory


def test_population_factory_creates_requested_size():
    factory = PopulationFactory(seed=42)

    population = factory.create(size=5)

    assert population.generation == 0
    assert population.size() == 5


def test_population_ids_are_unique():
    factory = PopulationFactory(seed=42)

    population = factory.create(size=10)

    ids = [individual.id for individual in population.individuals]

    assert len(ids) == len(set(ids))


def test_population_get_returns_individual():
    factory = PopulationFactory(seed=42)

    population = factory.create(size=5)

    individual = population.get("agent_003")

    assert individual.id == "agent_003"


def test_population_get_raises_for_unknown_id():
    factory = PopulationFactory(seed=42)

    population = factory.create(size=5)

    with pytest.raises(KeyError):
        population.get("agent_999")


def test_population_size_must_be_positive():
    factory = PopulationFactory(seed=42)

    with pytest.raises(ValueError):
        factory.create(size=0)


def test_population_is_reproducible_with_same_seed():
    population_a = PopulationFactory(seed=42).create(size=5)
    population_b = PopulationFactory(seed=42).create(size=5)

    assert population_a == population_b