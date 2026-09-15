import pytest
from pydantic import ValidationError

from evoagent.agents.genome import (
    AgentGenome,
    PlanningStrategy,
    ReasoningStrategy,
    VerificationStrategy,
)


def create_valid_genome() -> AgentGenome:
    return AgentGenome(
        model="mock-model",
        system_prompt="You are a coding assistant.",
        planning_strategy=PlanningStrategy.DIRECT,
        reasoning_strategy=ReasoningStrategy.CONCISE,
        verification_strategy=VerificationStrategy.NONE,
        temperature=0.3,
    )


def test_valid_genome_is_created():
    genome = create_valid_genome()

    assert genome.model == "mock-model"
    assert genome.system_prompt == "You are a coding assistant."
    assert genome.planning_strategy == "direct"
    assert genome.reasoning_strategy == "concise"
    assert genome.verification_strategy == "none"
    assert genome.temperature == 0.3


def test_temperature_cannot_be_negative():
    with pytest.raises(ValidationError):
        AgentGenome(
            model="mock-model",
            system_prompt="You are a coding assistant.",
            planning_strategy="direct",
            reasoning_strategy="concise",
            verification_strategy="none",
            temperature=-0.1,
        )


def test_temperature_cannot_exceed_two():
    with pytest.raises(ValidationError):
        AgentGenome(
            model="mock-model",
            system_prompt="You are a coding assistant.",
            planning_strategy="direct",
            reasoning_strategy="concise",
            verification_strategy="none",
            temperature=2.1,
        )


def test_invalid_planning_strategy_is_rejected():
    with pytest.raises(ValidationError):
        AgentGenome(
            model="mock-model",
            system_prompt="You are a coding assistant.",
            planning_strategy="invalid",
            reasoning_strategy="concise",
            verification_strategy="none",
            temperature=0.3,
        )


def test_invalid_reasoning_strategy_is_rejected():
    with pytest.raises(ValidationError):
        AgentGenome(
            model="mock-model",
            system_prompt="You are a coding assistant.",
            planning_strategy="direct",
            reasoning_strategy="invalid",
            verification_strategy="none",
            temperature=0.3,
        )


def test_invalid_verification_strategy_is_rejected():
    with pytest.raises(ValidationError):
        AgentGenome(
            model="mock-model",
            system_prompt="You are a coding assistant.",
            planning_strategy="direct",
            reasoning_strategy="concise",
            verification_strategy="invalid",
            temperature=0.3,
        )


def test_empty_model_is_rejected():
    with pytest.raises(ValidationError):
        AgentGenome(
            model="",
            system_prompt="You are a coding assistant.",
            planning_strategy="direct",
            reasoning_strategy="concise",
            verification_strategy="none",
            temperature=0.3,
        )


def test_whitespace_model_is_rejected():
    with pytest.raises(ValidationError):
        AgentGenome(
            model="   ",
            system_prompt="You are a coding assistant.",
            planning_strategy="direct",
            reasoning_strategy="concise",
            verification_strategy="none",
            temperature=0.3,
        )


def test_empty_system_prompt_is_rejected():
    with pytest.raises(ValidationError):
        AgentGenome(
            model="mock-model",
            system_prompt="",
            planning_strategy="direct",
            reasoning_strategy="concise",
            verification_strategy="none",
            temperature=0.3,
        )


def test_genome_can_be_serialized():
    genome = create_valid_genome()

    data = genome.model_dump()

    assert data["model"] == "mock-model"
    assert data["planning_strategy"] == "direct"
    assert data["temperature"] == 0.3


def test_genome_can_be_reconstructed_from_serialized_data():
    genome = create_valid_genome()

    data = genome.model_dump()
    reconstructed = AgentGenome.model_validate(data)

    assert reconstructed == genome