from pydantic import BaseModel, ConfigDict, Field

from evoagent.agents.genome import AgentGenome


class Individual(BaseModel):
    """
    Represents one candidate agent in the evolutionary population.
    """

    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1)
    genome: AgentGenome