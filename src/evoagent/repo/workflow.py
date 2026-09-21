"""Stage 5 — Minimal integration of repo capabilities (explicit, inspectable, not autonomous)."""
from .inspector import SafeRepoInspector
from .diagnosis import Diagnosis, DiagnosisStatus
from .patch import SafePatch
from .execution import ControlledExecutor, ExecutionStatus
from .evaluation import TaskEvaluation, EvalStatus
from .patch_evaluator import PatchEvaluator

class RepoWorkflow:
    """Explicit workflow: inspect -> diagnose (manual input) -> patch validate -> evaluate (no auto-apply)."""
    def __init__(self, root: str):
        self.inspector = SafeRepoInspector(root)
        self.evaluator = PatchEvaluator()

    def inspect(self) -> dict:
        return self.inspector.inspect()

    def evaluate_task(self, task_id: str, patch: SafePatch) -> TaskEvaluation:
        return self.evaluator.evaluate(task_id, patch)
