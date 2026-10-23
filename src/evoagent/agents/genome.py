from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PlanningStrategy(str, Enum):
    """Strategies used to plan how an agent approaches a task."""

    DIRECT = "direct"
    PLAN_FIRST = "plan_first"


class ReasoningStrategy(str, Enum):
    """Reasoning styles available to an agent."""

    CONCISE = "concise"
    STRUCTURED = "structured"


class VerificationStrategy(str, Enum):
    """Strategies used to verify an agent's output."""

    NONE = "none"
    SELF_CHECK = "self_check"


class AgentGenome(BaseModel):
    """
    Genetic representation of an EvoAgent candidate.

    A genome contains the configurable properties of an agent.
    Evolutionary operators will later modify these properties.
    """

    model_config = ConfigDict(use_enum_values=True)

    model: str = Field(min_length=1)
    system_prompt: str = Field(min_length=1)

    planning_strategy: PlanningStrategy
    reasoning_strategy: ReasoningStrategy
    verification_strategy: VerificationStrategy

    temperature: float = Field(ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1)

    @field_validator("model", "system_prompt")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        """Reject empty or whitespace-only strings."""

        value = value.strip()

        if not value:
            raise ValueError("Value cannot be empty or whitespace.")

        return value