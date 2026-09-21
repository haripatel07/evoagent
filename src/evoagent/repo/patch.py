from enum import Enum
from pydantic import BaseModel, validator
from typing import Optional, List

class PatchOp(str, Enum):
    ADD = "add"
    MODIFY = "modify"
    DELETE = "delete"

class SafePatch(BaseModel):
    id: str
    task_id: Optional[str] = None
    target_path: str  # repo-relative
    operation: PatchOp
    content: Optional[str] = None
    explanation: Optional[str] = None
    validation_metadata: Optional[str] = None
    warnings: List[str] = []
    status: Optional[str] = "proposed"  # proposed / invalid / rejected

    @validator("target_path")
    def check_path(cls, v):
        if v.startswith("/") or ".." in v.split("/") or "\\" in v:
            raise ValueError("Invalid path: must be repository-relative, no absolute or traversal")
        return v
    
    @validator("operation")
    def check_op(cls, v):
        if v not in PatchOp:
            raise ValueError("Invalid operation")
        return v
