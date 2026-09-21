"""Stage 4 — Safe patch validation and evaluation (no auto-apply to main repo by default)."""
from .patch import SafePatch, PatchOp
from .evaluation import TaskEvaluation, EvalStatus
from pathlib import Path

class PatchEvaluator:
    PROTECTED_FILES = {
        "results/review1_result.json",
        "benchmarks/review1_tasks.yaml",
        "results/diagnostic_result.json",
    }

    def validate(self, patch: SafePatch) -> list[str]:
        findings = []
        # Path checks done by SafePatch validator; double-check protection
        if patch.target_path in self.PROTECTED_FILES:
            findings.append("Protected file target rejected")
        if patch.operation == PatchOp.ADD and not patch.content:
            findings.append("ADD patch missing content")
        return findings

    def evaluate(self, task_id: str, patch: SafePatch) -> TaskEvaluation:
        findings = self.validate(patch)
        if findings:
            return TaskEvaluation(
                task_id=task_id,
                patch_id=patch.id,
                validation_findings=findings,
                status=EvalStatus.REJECTED,
                warnings=["Patch validation failed; not applied"],
            )
        # No automatic application to main repo
        return TaskEvaluation(
            task_id=task_id,
            patch_id=patch.id,
            validation_findings=["Patch structure valid"],
            status=EvalStatus.INCOMPLETE,
            warnings=["Patch not applied; evaluation requires approved test execution (Stage 3 integration)"],
        )
