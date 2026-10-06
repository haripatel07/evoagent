"""Registry, loader and schema tests: discovery, ordering and honest nulls."""
from __future__ import annotations

import json
import pathlib

import pytest

from evoagent.dashboard.registry import ExperimentRegistry, _artifact_id, summary_view
from evoagent.dashboard.result_loader import ResultLoader
from evoagent.dashboard.schema import normalize

REPOSITORY_ROOT = pathlib.Path(__file__).resolve().parents[2]


# -- loader --------------------------------------------------------------


@pytest.fixture(scope="module")
def loader():
    return ResultLoader(str(REPOSITORY_ROOT / "results"))


def test_load_returns_dict(loader):
    data = loader.load("review1_result.json")
    assert isinstance(data, dict)
    assert "generations" in data


def test_missing_file_raises(loader):
    with pytest.raises(FileNotFoundError):
        loader.load("nonexistent_file.json")


@pytest.mark.parametrize("bad", ["../README.md", "/etc/passwd", "..\\windows", "a/../../b"])
def test_traversal_is_rejected(loader, bad):
    with pytest.raises(ValueError):
        loader.load(bad)


def test_loader_never_modifies_what_it_reads(tmp_path, loader):
    target = tmp_path / "sample.json"
    target.write_text(json.dumps({"generations": 2}), encoding="utf-8")
    before = target.read_bytes()
    small = ResultLoader(str(tmp_path))
    assert small.load("sample.json") == {"generations": 2}
    assert target.read_bytes() == before


# -- artifact ids --------------------------------------------------------


@pytest.mark.parametrize(
    ("relative", "expected"),
    [
        ("final/e1_research_fresh/result.json", "e1_research_fresh"),
        ("final/e5_mutation_arms/arm_a_rate_0_0/result.json", "e5_mutation_arms__arm_a_rate_0_0"),
        ("final/result.json", "result"),
    ],
)
def test_artifact_id_is_directory_relative_and_url_safe(relative, expected):
    assert _artifact_id(relative) == expected
    assert "/" not in _artifact_id(relative)


# -- discovery -----------------------------------------------------------


@pytest.fixture(scope="module")
def registry():
    return ExperimentRegistry(ResultLoader(str(REPOSITORY_ROOT / "results")))


def test_discovers_all_completed_artifacts(registry):
    records = registry.discover()
    assert len(records) == 27
    ids = [record["id"] for record in records]
    assert len(ids) == len(set(ids)), "ids must be unique"


def test_discovery_order_is_stable(registry):
    first = [record["id"] for record in registry.discover()]
    second = [record["id"] for record in registry.discover()]
    assert first == second
    experiments = [record["experiment"] for record in registry.discover()]
    assert experiments[0] == "E0"
    assert experiments.index("E15") == len(experiments) - 1


def test_every_record_normalizes(registry):
    for record in registry.discover():
        assert record["id"]
        assert record["experiment"]
        assert record["artifact_path"].startswith("results/final/")
        assert record["status"] in {"COMPLETED", "COMPLETED_VIA_RECOVERY", "ANALYSIS_ONLY"}
        assert "read_only" not in record  # added by the API layer, not the schema


def test_get_returns_only_discovered_ids(registry):
    known = registry.discover()[0]["id"]
    assert registry.get(known) is not None
    assert registry.get("does_not_exist") is None
    assert registry.get("../../README.md") is None


def test_summary_view_has_no_heavy_blocks(registry):
    record = registry.discover()[0]
    view = summary_view(record)
    assert "progression" not in view
    assert "diversity" not in view
    assert "status_note" in view
    assert view["fitness"] == record["fitness"]


def test_historical_artifacts_are_reported_not_served_as_experiments(registry):
    historical = {item["id"] for item in registry.historical_artifacts()}
    assert "review1_result" in historical
    assert "diagnostic_result" in historical
    assert not historical & {record["id"] for record in registry.discover()}


# -- schema honesty ------------------------------------------------------


def test_null_means_not_recorded_never_zero():
    record = normalize("x", "results/final/x/result.json", {"experiment": "E12"})
    assert record is not None
    # Nothing was recorded for this shape, so nothing is reported - not 0.0.
    assert record["fitness"] is None
    assert record["model"] is None
    assert record["generations"] is None


def test_analysis_only_zero_calls_are_recorded_as_zero():
    record = normalize(
        "e12",
        "results/final/e12_efficiency/result.json",
        {"experiment": "E12", "analysis_only": True, "provider_calls_made_by_e12": 0},
    )
    assert record["calls"]["used"] == 0
    assert record["calls"]["analysis_only"] is True


def test_normalize_rejects_non_object():
    assert normalize("x", "results/final/x/result.json", [1, 2, 3]) is None
    assert normalize("x", "results/final/x/result.json", "nonsense") is None


def test_fitness_sources_declare_where_each_number_came_from():
    record = normalize(
        "e1",
        "results/final/e1_research_fresh/result.json",
        {
            "experiment": "E1",
            "fitness": {"best": 0.5, "final_generation_mean": 0.4},
        },
    )
    assert record["fitness"]["best"] == 0.5
    assert record["fitness"]["final_generation_mean"] == 0.4
    sources = record["fitness_sources"]
    assert sources["best"] == "fitness.best"
    assert sources["final_generation_mean"] == "fitness.final_generation_mean"
    # No source is invented for fields that were not recorded.
    assert "mean_over_generations" not in sources


def test_missing_fields_stay_missing_across_the_record():
    record = normalize("bare", "results/final/bare/result.json", {"experiment": "E9"})
    assert record["model"] is None
    assert record["seed"] is None
    assert record["generations"] is None
    assert record["task_set"] is None
