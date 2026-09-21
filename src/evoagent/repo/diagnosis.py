from enum import Enum
from pydantic import BaseModel
from typing import Optional, List

class DiagnosisStatus(str, Enum):
    SUCCESS = "success"
    INCOMPLETE = "incomplete"
    UNSUPPORTED = "unsupported"
    ERROR = "error"

class Diagnosis(BaseModel):
    task_id: str
    description: Optional[str] = None
    repo_context_ref: Optional[str] = None
    relevant_files: List[str] = []
    observed_evidence: List[str] = []
    error_messages: List[str] = []
    suspected_affected_files: List[str] = []
    suspected_root_cause: Optional[str] = None  # hypothesis, clearly labeled
    confidence: Optional[str] = None  # e.g., "low", "medium", "high" — optional, not fabricated
    recommended_next_action: Optional[str] = None
    warnings: List[str] = []
    status: DiagnosisStatus = DiagnosisStatus.INCOMPLETE

    def is_evidence_based(self) -> bool:
        return bool(self.observed_evidence) and not bool(self.suspected_root_cause and not self.observed_evidence)
