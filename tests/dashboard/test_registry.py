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
    # 28 completed result.json + 1 incomplete failure.json that no result.json
    # ever superseded (E16 llama3_2). Recovered attempts (e4, e11 pop_6) keep
    # their result.json only and are never double counted.
    assert len(records) == 29
    assert len([r for r in records if r["artifact_path"].endswith("failure.json")]) == 1
    ids = [record["id"] for record in records]
    assert len(ids) == len(set(ids)), "ids must be unique"


def test_discovery_order_is_stable(registry):
    first = [record["id"] for record in registry.discover()]
    second = [record["id"] for record in registry.discover()]
    assert first == second
    experiments = [record["experiment"] for record in registry.discover()]
    assert experiments[0] == "E0"
    # E0..E15, then both E16 arms.
    assert experiments[-2:] == ["E16", "E16"]
    assert experiments.index("E15") == len(experiments) - 3


def test_every_record_normalizes(registry):
    for record in registry.discover():
        assert record["id"]
        assert record["experiment"]
        assert record["artifact_path"].startswith("results/final/")
        assert record["status"] in {
            "COMPLETED",
            "COMPLETED_VIA_RECOVERY",
            "ANALYSIS_ONLY",
            "INCOMPLETE_NOT_COMPLETED",
        }
        assert "read_only" not in record  # added by the API layer, not the schema


def test_incomplete_failure_json_is_discovered_without_its_superseded_twins(registry):
    """Only an unsuperseded failure.json becomes a record."""
    by_path = {r["artifact_path"]: r for r in registry.discover()}
    incomplete = "results/final/e16_crossmodel/llama3_2/failure.json"
    assert incomplete in by_path
    # Superseded by a later result.json in the same directory: not surfaced.
    assert "results/final/e4_random_search/failure.json" not in by_path
    assert "results/final/e11_popsize/pop_6/failure.json" not in by_path
    # ...but their completed artifacts are.
    assert "results/final/e4_random_search/result.json" in by_path
    assert "results/final/e11_popsize/pop_6/result.json" in by_path


def test_incomplete_record_carries_its_own_config_not_its_status(registry):
    """config.json supplies configuration; the artifact keeps its own status."""
    record = registry.get("e16_crossmodel__llama3_2")
    assert record is not None
    assert record["status"] == "INCOMPLETE_NOT_COMPLETED"
    assert record["model"] == "llama3.2:latest"
    assert record["endpoint"] == "http://localhost:11434/v1"
    assert record["task_set"] == "T6"
    assert record["batch"] == "B6"
    assert record["timestamp"] == "2026-10-06T13:03:06.324857+00:00"
    # Pre-execution snapshots in config.json must not leak into the record.
    assert record["status"] != "PREPARED_NOT_EXECUTED"
    # Real telemetry from the failed attempt, not synthesized.
    assert record["calls"] == {
        "used": 54,
        "max": 99,
        "successful": 51,
        "failed": 3,
        "retries": 0,
        "cache_hits": 43,
        "cache_misses": 54,
        "budget_exhausted": False,
        "analysis_only": False,
    }
    # No completed fitness block, but the partial generations are surfaced.
    assert record["fitness"] is None
    assert record["partial"]["generations_completed"] == 4
    assert record["partial"]["fitness_progression"][-1]["best_fitness"] == 0.8333333333333334
    assert record["authorization"]["granted"] is True


def test_call_totals_cover_every_discovered_artifact(registry):
    records = registry.discover()
    e0_e15 = sum(
        (r.get("calls") or {}).get("used") or 0
        for r in records
        if r["experiment"] != "E16"
    )
    e16 = sum((r.get("calls") or {}).get("used") or 0 for r in records if r["experiment"] == "E16")
    assert e0_e15 == 1720
    assert e16 == 102
    assert e0_e15 + e16 == 1822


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
