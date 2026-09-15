import pytest
from pydantic import ValidationError

from evoagent.agents.genome import AgentGenome
from evoagent.evolution.individual import Individual


def create_genome() -> AgentGenome:
    return AgentGenome(
        model="mock-model",
        system_prompt="You are a coding assistant.",
        planning_strategy="direct",
        reasoning_strategy="concise",
        verification_strategy="none",
        temperature=0.3,
    )


def test_individual_can_be_created():
    individual = Individual(
        id="agent_001",
        genome=create_genome(),
    )

    assert individual.id == "agent_001"
    assert individual.genome.model == "mock-model"


def test_empty_individual_id_is_rejected():
    with pytest.raises(ValidationError):
        Individual(
            id="",
            genome=create_genome(),
        )