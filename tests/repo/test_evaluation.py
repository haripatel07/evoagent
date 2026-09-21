import sys; sys.path.insert(0,"src")
from evoagent.repo.evaluation import TaskEvaluation, EvalStatus
from evoagent.repo.patch_evaluator import PatchEvaluator
from evoagent.repo.patch import SafePatch, PatchOp

def test_eval_success_state():
    e = TaskEvaluation(task_id="t1", status=EvalStatus.SUCCESS)
    assert e.status == EvalStatus.SUCCESS

def test_eval_rejected_protected_path():
    ev = PatchEvaluator()
    p = SafePatch(id="p1", target_path="results/review1_result.json", operation=PatchOp.MODIFY)
    res = ev.evaluate("t1", p)
    assert res.status == EvalStatus.REJECTED
    assert any("Protected" in f for f in res.validation_findings)

def test_eval_incomplete_not_applied():
    ev = PatchEvaluator()
    p = SafePatch(id="p2", target_path="src/foo.py", operation=PatchOp.ADD, content="x")
    res = ev.evaluate("t2", p)
    assert res.status == EvalStatus.INCOMPLETE
    assert "not applied" in " ".join(res.warnings)
