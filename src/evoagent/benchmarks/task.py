from pydantic import BaseModel, ConfigDict, Field


class BenchmarkTask(BaseModel):
    """
    Represents a single task used to evaluate an AI agent.
    """

    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    input: str = Field(min_length=1)
    expected_output: str = Field(min_length=1)
    category: str = Field(min_length=1)
    difficulty: int = Field(ge=1, le=5)