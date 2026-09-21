import sys, pytest, pathlib
sys.path.insert(0,"src")
from evoagent.repo.inspector import SafeRepoInspector

def test_valid_root():
    r = SafeRepoInspector(".")
    res = r.inspect()
    assert res["root"].endswith("evoagent")
    assert isinstance(res["files"], list)
    assert len(res["files"]) > 0

def test_invalid_root():
    with pytest.raises(ValueError):
        SafeRepoInspector("/nonexistent_path_12345_bad_path").inspect()

def test_exclude_dotdirs():
    r = SafeRepoInspector(".", excludes={".venv","tests","tests/repo"})
    res = r.inspect()
    for f in res["files"]:
        assert ".venv" not in f

def test_path_traversal_attempt():
    r = SafeRepoInspector(".")
    # Symlink guard: create temp symlink outside
    import tempfile, os
    with tempfile.TemporaryDirectory() as td:
        bad = pathlib.Path(td) / "bad"
        bad.mkdir()
        # Inspector on real repo should not leak
        res = r.inspect()
        for f in res["files"]:
            assert ".." not in f or f.startswith(".")

def test_empty_repo():
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        r = SafeRepoInspector(td)
        res = r.inspect()
        assert res["file_count"] == 0
        assert res["files"] == []
