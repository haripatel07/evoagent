"""Dashboard content builders: documented statements plus measured figures.

Every assertion here is either a documented status (owned by the synthesis
documents) or a number read from a result artifact at request time.
"""
from __future__ import annotations

import pathlib

import pytest

from evoagent.dashboard import content
from evoagent.dashboard.registry import ExperimentRegistry
from evoagent.dashboard.result_loader import ResultLoader

REPOSITORY_ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def registry():
    return ExperimentRegistry(ResultLoader(str(REPOSITORY_ROOT / "results")))


@pytest.fixture(scope="module")
def summary(registry):
    return content.build_summary(registry)


# -- summary -------------------------------------------------------------


def test_summary_totals_match_the_artifacts(summary, registry):
    records = registry.discover()
    assert summary["completed_artifacts"] == len(records) == 27
    assert summary["total_artifacts"] == 27
    assert summary["completed_experiments"] == 15
    assert summary["total_provider_calls_e0_e15"] == 1720


def test_summary_is_read_only_and_points_at_sources(summary):
    assert summary["read_only"] is True
    assert summary["endpoint_policy"] == "local_ollama_only_loopback"
    for key, path in summary["sources"].items():
        assert (REPOSITORY_ROOT / path).is_file(), f"{key}: {path}"


def test_summary_lists_limitations_first(summary):
    assert len(summary["limitations_headline"]) == 4
    assert any("no significance tests" in item for item in summary["limitations_headline"])
    assert any("RQ-S4" in item for item in summary["limitations_headline"])


def test_unanswered_questions_are_named(summary):
    assert summary["unanswered_rq_count"] == 1
    assert summary["unanswered_rqs"][0]["id"] == "RQ-S4"
    assert summary["blocked_rq_count"] == 1
    assert summary["blocked_experiments"] == ["E16"]


def test_single_model_is_reported_as_such(summary):
    assert summary["models"] == ["qwen2.5:1.5b"]
    assert summary["endpoints"] == ["http://localhost:11434/v1"]


# -- research questions --------------------------------------------------


@pytest.fixture(scope="module")
def questions(registry):
    return content.build_research_questions(registry)


def test_question_registry_is_complete(questions):
    assert questions["read_only"] is True
    assert questions["count"] == 7
    ids = [q["id"] for q in questions["questions"]]
    assert ids == ["RQ-1", "RQ-S4", "RQ-S7", "RQ-EFF", "RQ-GENES", "RQ-HORIZON", "RQ-XMODEL"]


def test_status_vocabulary_is_documented(questions):
    allowed = {"answered_descriptive", "answered_not_demonstrated", "unanswered", "blocked"}
    for question in questions["questions"]:
        assert question["status"] in allowed
        assert question["conclusion"]
        assert question["limitations"]
        assert question["source"].startswith(("results/", "docs/"))


def test_rq_s4_trigger_never_fired(questions):
    rq_s4 = next(q for q in questions["questions"] if q["id"] == "RQ-S4")
    assert rq_s4["status"] == "unanswered"
    assert len(rq_s4["trigger_evidence"]) == 6  # 3 seeds x (control, treatment)
    for row in rq_s4["trigger_evidence"]:
        assert row["triggered"] is False
        assert row["immigrant_events"] == 0
        assert all(value is not None for value in row["diversity_by_generation"])
    assert "diversity < 0.5" in rq_s4["trigger_evidence"][0]["trigger_condition"]


def test_rq_xmodel_is_blocked_not_answered(questions):
    rq_xmodel = next(q for q in questions["questions"] if q["id"] == "RQ-XMODEL")
    assert rq_xmodel["status"] == "blocked"
    conclusion = rq_xmodel["conclusion"].lower()
    assert "qwen2.5:1.5b" in conclusion and "unavailable" in conclusion
    assert "not a failed experiment" in conclusion


def test_rq_genes_ablation_shows_equal_best_fitness(questions):
    rq_genes = next(q for q in questions["questions"] if q["id"] == "RQ-GENES")
    bests = {row["best_fitness"] for row in rq_genes["ablation_evidence"]}
    assert bests == {0.8333} or len(bests) == 1, "ablation arms share one best fitness"


def test_measurements_never_invent_a_number(questions):
    for question in questions["questions"]:
        for measurement in question["measurements"]:
            if measurement["value"] is None:
                assert measurement["artifact_path"] is None or measurement["field"]


# -- evidence / limitations / system -------------------------------------


def test_evidence_surfaces_protected_note(registry):
    evidence = content.build_evidence(registry)
    assert evidence["read_only"] is True
    assert evidence["protected_artifacts_note"]
    assert len(evidence["experiment_artifacts"]) == 27
    assert "results/final/final_research/EXPERIMENT_STATUS_MATRIX.csv" in evidence["audit_documents"]


def test_limitations_are_categorised(registry):
    payload = content.build_limitations()
    assert payload["count"] == len(payload["limitations"]) > 4
    categories = {item["category"] for item in payload["limitations"]}
    assert len(categories) >= 3
    for item in payload["limitations"]:
        assert item["source"]
    assert (REPOSITORY_ROOT / payload["full_list"]).is_file()


def test_system_declares_single_dashboard_path():
    payload = content.build_system()
    assert payload["dashboard"]["methods"] == ["GET"]
    assert payload["dashboard"]["writes"] is False
    assert payload["dashboard"]["api"] == "python -m evoagent.dashboard.api_server"
    assert any("frontend/dist" in entry for entry in [payload["dashboard"]["design"]])
    assert any(row["command"] == "npm --prefix frontend run build" for row in payload["reproducibility"])


def test_test_suite_block_matches_the_documented_command():
    payload = content.build_system()
    suite = payload["test_suite"]
    assert suite["command"] == "pytest -q --ignore=tests/repo/test_evaluation.py"
    assert isinstance(suite["passed"], int) and suite["passed"] > 0
    readme = (REPOSITORY_ROOT / "README.md").read_text(encoding="utf-8")
    assert suite["command"] in readme


def test_experiment_notes_exist_for_every_documented_experiment(registry):
    for record in registry.discover():
        note = content.note_for(record["experiment"])
        assert note["text"], f"missing documented note for {record['experiment']}"
        assert note["source"]
