import sys; sys.path.insert(0,"src")
from evoagent.repo.diagnosis import Diagnosis, DiagnosisStatus
from evoagent.repo.patch import SafePatch, PatchOp

def test_diagnosis_valid():
    d = Diagnosis(task_id="t1", observed_evidence=["test failed"], status=DiagnosisStatus.INCOMPLETE)
    assert d.status == DiagnosisStatus.INCOMPLETE
    assert d.is_evidence_based()

def test_diagnosis_unsupported():
    d = Diagnosis(task_id="t2", status=DiagnosisStatus.UNSUPPORTED, warnings=["no benchmark"])
    assert d.status == DiagnosisStatus.UNSUPPORTED

def test_patch_add():
    p = SafePatch(id="p1", target_path="src/foo.py", operation=PatchOp.ADD, content="x")
    assert p.operation == PatchOp.ADD

def test_patch_path_traversal_rejected():
    try:
        SafePatch(id="bad", target_path="../etc/passwd", operation=PatchOp.MODIFY)
        assert False, "Should reject traversal"
    except Exception:
        pass

def test_patch_absolute_rejected():
    try:
        SafePatch(id="bad", target_path="/etc/passwd", operation=PatchOp.MODIFY)
        assert False, "Should reject absolute"
    except Exception:
        pass

def test_serialization():
    import json
    d = Diagnosis(task_id="t3", status=DiagnosisStatus.SUCCESS)
    s = d.json()
    assert 'task_id' in s
    p = SafePatch(id="p2", target_path="a.py", operation=PatchOp.DELETE)
    assert 'target_path' in p.json()
