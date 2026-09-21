import sys; sys.path.insert(0,"src")
from evoagent.repo.workflow import RepoWorkflow
from evoagent.repo.patch import SafePatch, PatchOp
from evoagent.repo.evaluation import EvalStatus

def test_workflow_inspect():
    wf = RepoWorkflow(".")
    res = wf.inspect()
    assert "files" in res and isinstance(res["files"], list)

def test_workflow_patch_eval_incomplete():
    wf = RepoWorkflow(".")
    p = SafePatch(id="p", target_path="src/foo.py", operation=PatchOp.ADD, content="x")
    res = wf.evaluate_task("t1", p)
    assert res.status == EvalStatus.INCOMPLETE
    assert res.patch_id == "p"

def test_workflow_no_auto_apply():
    wf = RepoWorkflow(".")
    p = SafePatch(id="p2", target_path="results/review1_result.json", operation=PatchOp.DELETE)
    res = wf.evaluate_task("t2", p)
    assert res.status == EvalStatus.REJECTED
    assert "Protected" in " ".join(res.validation_findings)
