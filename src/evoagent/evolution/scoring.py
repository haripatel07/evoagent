from pydantic import BaseModel, Field


class IndividualScore(BaseModel):
    """
    Fitness score associated with an individual.
    """

    individual_id: str = Field(min_length=1)
    fitness: float = Field(ge=0.0, le=1.0)