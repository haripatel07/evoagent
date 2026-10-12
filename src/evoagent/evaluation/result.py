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

    scorer_version: str = Field(
        default="v1",
        description=(
            "Which scorer produced this number. 'v1' is the shipped, "
            "format-sensitive evaluator that produced every historical "
            "artifact; 'v2' is the format-tolerant successor. Historical "
            "numbers are never recomputed under a different version."
        ),
    )