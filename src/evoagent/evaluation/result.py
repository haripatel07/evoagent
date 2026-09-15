from pydantic import BaseModel, ConfigDict, Field


class EvaluationResult(BaseModel):
    """
    Result of evaluating an agent's output against a benchmark task.
    """

    model_config = ConfigDict(frozen=True)

    agent_id: str = Field(min_length=1)
    task_id: str = Field(min_length=1)

    expected_output: str
    actual_output: str

    correct: bool
    score: float = Field(ge=0.0, le=1.0)