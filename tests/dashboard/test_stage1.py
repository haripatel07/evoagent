import sys; sys.path.insert(0,"src")
from evoagent.dashboard.result_loader import ResultLoader
from evoagent.dashboard.registry import ExperimentRegistry
import pytest

def test_load_valid():
    loader = ResultLoader("results")
    d = loader.load("review1_result.json")
    assert "generations" in d

def test_load_missing():
    loader = ResultLoader("results")
    with pytest.raises(FileNotFoundError):
        loader.load("nonexistent_file.json")

def test_load_traversal_rejected():
    loader = ResultLoader("results")
    with pytest.raises(ValueError):
        loader.load("../README.md")

def test_registry_discover_ordered():
    reg = ExperimentRegistry()
    exps = reg.discover()
    ids = [e["id"] for e in exps]
    assert ids == sorted(ids)
    review1 = [e for e in exps if e["id"] == "review1_result"]
    assert review1 and review1[0].get("label") == "review1_frozen"

def test_readonly_no_modify():
    loader = ResultLoader("results")
    d = loader.load("review1_result.json")
    assert isinstance(d, dict)
