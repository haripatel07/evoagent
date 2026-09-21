"""Stage 4 — Evaluation interface (structured, serialized, safe)."""
from enum import Enum
from pydantic import BaseModel
from typing import Optional, List

class EvalStatus(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    INCOMPLETE = "incomplete"
    REJECTED = "rejected"
    EXECUTION_ERROR = "execution_error"
    UNSUPPORTED = "unsupported"

class TaskEvaluation(BaseModel):
    task_id: str
    patch_id: Optional[str] = None
    repo_context_ref: Optional[str] = None
    validation_findings: List[str] = []
    test_results: List[str] = []
    acceptance_criteria_met: Optional[bool] = None
    execution_errors: List[str] = []
    warnings: List[str] = []
    status: EvalStatus = EvalStatus.INCOMPLETE

    # No fabrication of scores; only observed data
