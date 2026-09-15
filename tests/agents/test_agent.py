import pytest
from pydantic import ValidationError

from evoagent.agents.agent import (
    Agent,
    AgentConfig,
)
from evoagent.agents.genome import (
    AgentGenome,
    PlanningStrategy,
    ReasoningStrategy,
    VerificationStrategy,
)
from evoagent.agents.prompts import (
    build_system_prompt,
    build_user_prompt,
)
from evoagent.benchmarks.task import BenchmarkTask


def create_genome() -> AgentGenome:
    return AgentGenome(
        model="mock-model",
        system_prompt="You are a coding assistant.",
        planning_strategy="plan_first",
        reasoning_strategy="structured",
        verification_strategy="self_check",
        temperature=0.4,
    )


def test_agent_config_is_built_from_genome():
    config = AgentConfig.from_genome(create_genome())

    assert config.model == "mock-model"
    assert config.system_prompt == "You are a coding assistant."
    assert config.temperature == 0.4
    assert config.planning_strategy == "plan_first"
    assert config.reasoning_strategy == "structured"
    assert config.verification_strategy == "self_check"
    assert config.max_tokens is None


def test_agent_config_is_frozen():
    config = AgentConfig.from_genome(create_genome())

    with pytest.raises(ValidationError):
        config.model = "other-model"


def test_agent_config_rejects_invalid_temperature():
    with pytest.raises(ValidationError):
        AgentConfig(
            model="mock-model",
            system_prompt="You are a coding assistant.",
            temperature=2.5,
            planning_strategy="direct",
            reasoning_strategy="concise",
            verification_strategy="none",
        )


def test_agent_is_built_from_genome():
    agent = Agent.from_genome("agent_001", create_genome())

    assert agent.id == "agent_001"
    assert isinstance(agent.config, AgentConfig)
    assert agent.config.model == "mock-model"


def test_agent_is_frozen():
    agent = Agent.from_genome("agent_001", create_genome())

    with pytest.raises(ValidationError):
        agent.id = "agent_002"


def test_system_prompt_includes_active_strategies():
    prompt = build_system_prompt(
        AgentConfig.from_genome(create_genome())
    )

    assert "You are a coding assistant." in prompt
    assert "Plan your approach" in prompt
    assert "step by step" in prompt
    assert "Verify your answer" in prompt


def test_system_prompt_excludes_inactive_strategies():
    genome = AgentGenome(
        model="mock-model",
        system_prompt="You are a coding assistant.",
        planning_strategy="direct",
        reasoning_strategy="concise",
        verification_strategy="none",
        temperature=0.3,
    )

    prompt = build_system_prompt(
        AgentConfig.from_genome(genome)
    )

    assert prompt == "You are a coding assistant."


def test_user_prompt_contains_task_details():
    task = BenchmarkTask(
        id="coding_001",
        description="Determine the output of an expression.",
        input="2 + 3",
        expected_output="5",
        category="arithmetic",
        difficulty=1,
    )

    prompt = build_user_prompt(task)

    assert "Determine the output" in prompt
    assert "2 + 3" in prompt
