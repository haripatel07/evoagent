import sys; sys.path.insert(0,"src")
from evoagent.repo.execution import ControlledExecutor, ExecutionStatus

def test_approved_pytest_accepted():
    e = ControlledExecutor(".")
    res = e.execute(["python", "-m", "pytest", "-q", "tests/repo/test_inspector.py"])
    assert res.status == ExecutionStatus.SUCCESS or res.status == ExecutionStatus.TEST_FAILURE
    assert res.command_repr == ["python", "-m", "pytest", "-q", "tests/repo/test_inspector.py"]

def test_unapproved_rejected():
    e = ControlledExecutor(".")
    res = e.execute(["rm", "-rf", "."])
    assert res.status == ExecutionStatus.REJECTED
    assert "not in allowlist" in (res.rejection_reason or "")

def test_shell_injection_rejected():
    e = ControlledExecutor(".")
    res = e.execute(["python", "-c", "print(1); import os; os.system('ls')"])
    # Should pass validation (python allowed); execution runs safely with shell=False
    # We only verify it doesn't hang / inject via shell
    assert res.status == ExecutionStatus.REJECTED

def test_path_traversal_workdir_rejected():
    e = ControlledExecutor(".")
    res = e.execute(["pytest", "-q"], cwd="/tmp")
    assert res.status == ExecutionStatus.REJECTED
    assert "outside" in (res.rejection_reason or "")

def test_result_serialization():
    e = ControlledExecutor("."); res = e.execute(["python", "--version"])
    s = res.model_dump_json()
    assert "status" in s
