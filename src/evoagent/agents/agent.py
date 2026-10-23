from pydantic import BaseModel, ConfigDict, Field

from evoagent.agents.genome import (
    AgentGenome,
    PlanningStrategy,
    ReasoningStrategy,
    VerificationStrategy,
)


class AgentConfig(BaseModel):
    """
    Concrete runnable configuration for an AI agent.

    An AgentConfig is derived from an AgentGenome and contains everything
    required to execute the agent against a real model provider.
    """

    model_config = ConfigDict(frozen=True)

    model: str = Field(min_length=1)
    system_prompt: str = Field(min_length=1)
    temperature: float = Field(ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1)

    planning_strategy: PlanningStrategy
    reasoning_strategy: ReasoningStrategy
    verification_strategy: VerificationStrategy

    @classmethod
    def from_genome(cls, genome: AgentGenome) -> "AgentConfig":
        """
        Build a runnable agent configuration from an evolved genome.
        """

        return cls(
            model=genome.model,
            system_prompt=genome.system_prompt,
            temperature=genome.temperature,
            max_tokens=genome.max_tokens,
            planning_strategy=PlanningStrategy(
                genome.planning_strategy
            ),
            reasoning_strategy=ReasoningStrategy(
                genome.reasoning_strategy
            ),
            verification_strategy=VerificationStrategy(
                genome.verification_strategy
            ),
        )


class Agent(BaseModel):
    """
    A runnable AI agent created from a genome-derived configuration.
    """

    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1)
    config: AgentConfig

    @classmethod
    def from_genome(cls, agent_id: str, genome: AgentGenome) -> "Agent":
        """
        Create an agent from a genome.
        """

        return cls(
            id=agent_id,
            config=AgentConfig.from_genome(genome),
        )
