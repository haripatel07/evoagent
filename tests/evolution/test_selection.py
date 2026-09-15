import pytest

from evoagent.agents.genome import AgentGenome
from evoagent.evolution.individual import Individual
from evoagent.evolution.scoring import IndividualScore
from evoagent.evolution.selection import TournamentSelector


def create_individual(index: int) -> Individual:
    genome = AgentGenome(
        model="mock-model",
        system_prompt="You are a coding assistant.",
        planning_strategy="direct",
        reasoning_strategy="concise",
        verification_strategy="none",
        temperature=0.3,
    )

    return Individual(
        id=f"agent_{index:03d}",
        genome=genome,
    )


def create_population():
    return [
        create_individual(1),
        create_individual(2),
        create_individual(3),
        create_individual(4),
        create_individual(5),
    ]


def test_selection_returns_requested_number():
    individuals = create_population()

    scores = [
        IndividualScore(
            individual_id=individual.id,
            fitness=index / 5,
        )
        for index, individual in enumerate(individuals, start=1)
    ]

    selector = TournamentSelector(
        tournament_size=3,
        seed=42,
    )

    selected = selector.select(
        individuals=individuals,
        scores=scores,
        count=3,
    )

    assert len(selected) == 3


def test_selection_returns_existing_individuals():
    individuals = create_population()

    scores = [
        IndividualScore(
            individual_id=individual.id,
            fitness=0.5,
        )
        for individual in individuals
    ]

    selector = TournamentSelector(seed=42)

    selected = selector.select(
        individuals=individuals,
        scores=scores,
        count=5,
    )

    population_ids = {individual.id for individual in individuals}

    assert all(
        individual.id in population_ids
        for individual in selected
    )


def test_high_fitness_individual_can_be_selected():
    individuals = create_population()

    scores = [
        IndividualScore(
            individual_id="agent_001",
            fitness=0.1,
        ),
        IndividualScore(
            individual_id="agent_002",
            fitness=0.2,
        ),
        IndividualScore(
            individual_id="agent_003",
            fitness=0.3,
        ),
        IndividualScore(
            individual_id="agent_004",
            fitness=0.4,
        ),
        IndividualScore(
            individual_id="agent_005",
            fitness=1.0,
        ),
    ]

    selector = TournamentSelector(
        tournament_size=5,
        seed=42,
    )

    selected = selector.select(
        individuals=individuals,
        scores=scores,
        count=3,
    )

    assert all(
        individual.id == "agent_005"
        for individual in selected
    )


def test_invalid_tournament_size_is_rejected():
    with pytest.raises(ValueError):
        TournamentSelector(tournament_size=1)


def test_empty_population_is_rejected():
    selector = TournamentSelector(seed=42)

    with pytest.raises(ValueError):
        selector.select(
            individuals=[],
            scores=[],
            count=1,
        )


def test_invalid_selection_count_is_rejected():
    individuals = create_population()

    scores = [
        IndividualScore(
            individual_id=individual.id,
            fitness=0.5,
        )
        for individual in individuals
    ]

    selector = TournamentSelector(seed=42)

    with pytest.raises(ValueError):
        selector.select(
            individuals=individuals,
            scores=scores,
            count=0,
        )


def test_mismatched_scores_are_rejected():
    individuals = create_population()

    scores = [
        IndividualScore(
            individual_id="agent_001",
            fitness=0.5,
        )
    ]

    selector = TournamentSelector(seed=42)

    with pytest.raises(ValueError):
        selector.select(
            individuals=individuals,
            scores=scores,
            count=1,
        )