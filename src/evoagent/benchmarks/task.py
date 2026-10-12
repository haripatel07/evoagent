import json
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


class TaskScoring(BaseModel):
    """
    Deterministic scoring contract for a benchmark task.

    The scoring mode decides how the evaluator turns an agent output into a
    score. The contract is generic (no per-task evaluator hacks): each task
    supplies the criteria and the evaluator applies them uniformly.

    Modes:
        exact       Normalized equality with expected_output (default).
        accepted    Normalized equality with any accepted answer
                    (expected_output plus scoring.accepted aliases).
        contains    Every required substring must appear for full credit;
                    partial credit for a subset of required substrings.
        json_keys   Output must be valid JSON; every required key must be
                    present and equal to the expected value cast to string;
                    partial credit for matched keys.
        numeric_em  GSM8K-style numeric exact match: the final answer is
                    extracted from a `#### <answer>` marker (the last one
                    wins); commas, currency symbols, and surrounding
                    whitespace are stripped; the result is compared to
                    expected_output numerically when both parse as floats
                    and by normalized string otherwise. No marker, an
                    unparseable answer, or a mismatch scores 0.0.
        ifeval      IFEval instruction-following constraints (vendored
                    official Google Research checkers). `constraints` must
                    list the instruction ids + kwargs; the score is the
                    fraction of constraints followed. Prompt-level strict
                    correctness is score == 1.0.
    """

    mode: Literal[
        "exact",
        "accepted",
        "contains",
        "json_keys",
        "numeric_em",
        "ifeval",
    ] = "exact"
    accepted: list[str] = Field(
        default_factory=list,
        description=(
            "Additional accepted answers for the 'accepted' mode. "
            "expected_output is always accepted too."
        ),
    )
    required: list[str] = Field(
        default_factory=list,
        description=(
            "Required substrings ('contains') or JSON keys ('json_keys')."
        ),
    )
    weights: list[float] | None = Field(
        default=None,
        description=(
            "Per-item partial credit contribution (same length as required). "
            "When omitted, items are weighted equally. Weights are expected "
            "to sum to 1.0; the final score is clamped to [0.0, 1.0]."
        ),
    )
    constraints: list[dict] | None = Field(
        default=None,
        description=(
            "IFEval constraints for the 'ifeval' mode: a list of "
            "{'id': <instruction_id>, 'kwargs': {...}} dicts mirroring "
            "the benchmark's instruction_id_list/kwargs."
        ),
    )

    @model_validator(mode="after")
    def validate_scoring(self) -> "TaskScoring":
        if self.mode in ("contains", "json_keys") and not self.required:
            raise ValueError(
                "'required' must list at least one item for "
                f"the '{self.mode}' mode."
            )

        if self.mode == "accepted":
            for alias in self.accepted:
                if not alias.strip():
                    raise ValueError(
                        "'accepted' aliases cannot be empty or whitespace."
                    )

        for item in self.required:
            if not item.strip():
                raise ValueError(
                    "'required' items cannot be empty or whitespace."
                )

        if self.weights is not None:
            if len(self.weights) != len(self.required):
                raise ValueError(
                    "'weights' must have the same length as 'required'."
                )

            if any(weight < 0.0 for weight in self.weights):
                raise ValueError("'weights' cannot be negative.")

        if self.mode == "ifeval":
            if not self.constraints:
                raise ValueError(
                    "'constraints' must list at least one IFEval "
                    "constraint for the 'ifeval' mode."
                )

            for constraint in self.constraints:
                if (
                    not isinstance(constraint, dict)
                    or not str(constraint.get("id", "")).strip()
                ):
                    raise ValueError(
                        "Each 'ifeval' constraint must be a dict with a "
                        "non-empty 'id'."
                    )

        return self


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
    tags: list[str] = Field(
        default_factory=list,
        description=(
            "Optional machine-readable markers that group tasks beyond their "
            "category, for example 'code_ai' capability tags. Defaults to an "
            "empty list so existing task definitions are unaffected."
        ),
    )
    scoring: TaskScoring | None = Field(
        default=None,
        description=(
            "Optional deterministic scoring contract. When absent the task "
            "is scored with exact normalized equality (the historical "
            "behavior), so existing benchmarks are unaffected."
        ),
    )

    @model_validator(mode="after")
    def validate_task(self) -> "BenchmarkTask":
        for tag in self.tags:
            if not tag.strip():
                raise ValueError(
                    "'tags' items cannot be empty or whitespace."
                )

        scoring = self.scoring

        if scoring is None or scoring.mode != "json_keys":
            return self

        try:
            json.loads(self.expected_output)
        except json.JSONDecodeError as exc:
            raise ValueError(
                "Tasks scored with 'json_keys' must have an expected_output "
                "that is valid JSON."
            ) from exc

        return self