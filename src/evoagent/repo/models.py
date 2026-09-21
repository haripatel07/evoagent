from pydantic import BaseModel
from typing import Optional, List

class RepoTask(BaseModel):
    id: str
    description: str
    repo_scope: Optional[str] = None
    acceptance_criteria: Optional[str] = None
    target_files: Optional[List[str]] = None
    test_commands: Optional[List[str]] = None

class BoundedContext(BaseModel):
    root: str
    discovered_files: List[str]
    warnings: List[str]
    incomplete: bool = False
