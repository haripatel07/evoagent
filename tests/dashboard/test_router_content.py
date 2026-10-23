"""ConfigRouter dashboard content: honest status, artifact-backed numbers.

Follows the dashboard rule that no measured number may drift from the
evidence. While the experiment is unexecuted there is no report artifact, so
the builder must report PREPARED / NOT EXECUTED and never invent a score.
"""

from __future__ import annotations

import json
import pathlib

from evoagent.dashboard import content

REPO = pathlib.Path(__file__).resolve().parents[2]
SPLIT_PATH = REPO / "results" / "router" / "split.json"
REPORT_PATH = REPO / "results" / "router" / "router_report.json"
META_PATH = REPO / "results" / "router" / "router_meta.json"


def _load(relative: str) -> dict:
    return json.loads((REPO / relative).read_text(encoding="utf-8"))


def test_payload_is_read_only_and_documented() -> None:
    payload = content.build_router()
    assert payload["read_only"] is True
    assert payload["documented_in"] == "docs/ROUTER_PLAN.md"
    assert "§26" in payload["authorization"]


def test_split_block_matches_the_manifest() -> None:
    payload = content.build_router()
    split = payload["split"]
    assert split["available"] is True
    manifest = _load("results/router/split.json")
    assert split["seed"] == manifest["seed"]
    assert split["total_tasks"] == manifest["total_tasks"]
    assert split["label"] == manifest["label"]
    assert split["hash"] == manifest["hash"]
    assert split["partitions"] == {
        "search": 150,
        "dev": 250,
        "test": 141,
    }
    assert split["source"] == "results/router/split.json"


def test_report_status_is_honest_when_unexecuted() -> None:
    payload = content.build_router()
    if META_PATH.is_file():
        # Executed: the page must echo the real run metadata, not the plan.
        meta = _load("results/router/router_meta.json")
        assert payload["executed"]["available"] is True
        assert payload["executed"]["source"] == "results/router/router_meta.json"
        assert payload["executed"]["design"] == meta["design"]
        assert payload["executed"]["provider"] == meta["provider"]
        assert payload["executed"]["dev_samples"] == meta["dev_samples"]
        assert payload["executed"]["test_samples"] == meta["test_samples"]
        assert payload["executed"]["config_ids"] == meta["config_ids"]
    else:
        assert payload["executed"]["available"] is False
    if REPORT_PATH.is_file():
        # Executed: the decision must be one of the pre-registered outcomes.
        assert payload["decision"] in {"POSITIVE", "INCONCLUSIVE", "NEGATIVE"}
        assert payload["report"]["available"] is True
    else:
        assert "PREPARED / NOT EXECUTED" in payload["status"]
        assert payload["decision"] == "NOT TESTED"
        assert payload["report"]["available"] is False
        # No fabricated measurement.
        assert "fixed_accuracy" not in payload["report"]


def test_plan_parameters_are_frozen_and_complete() -> None:
    plan = content.build_router()["plan"]
    assert plan["feature"] == "ConfigRouter"
    assert plan["domain"] == "IFEval Instruction-Following Agent"
    assert plan["split"] == {
        "search": 150,
        "dev": 250,
        "test": 141,
        "seed": 42,
        "label": "internal holdout (no official IFEval train split exists locally)",
    }
    assert plan["provider"]["model"] == "qwen2.5:1.5b"
    assert plan["provider"]["max_tokens"] == 512
    assert plan["provider"]["temperature"] == 0.3
    assert plan["router"]["max_depth"] == 3
    assert plan["router"]["min_samples_leaf"] == 12
    assert plan["configs"] == {
        "prompt_templates": 4,
        "strategy_combinations": 8,
        "candidates": 32,
        "finalists": 4,
    }
    assert len(plan["statistics"]) == 4


def test_demo_track_is_separated_from_evidence() -> None:
    plan = content.build_router()["plan"]
    assert plan["demo"]["provider"] == "Groq"
    assert plan["demo"]["model"] == "openai/gpt-oss-20b"
    assert plan["demo"]["track"] != plan["provider"]["track"]


def test_test_suite_figure_matches_the_documented_constant() -> None:
    payload = content.build_router()
    assert payload["test_suite"]["passed"] == content.TEST_SUITE["passed"]
    assert payload["test_suite"]["verified_on"] == content.TEST_SUITE["verified_on"]
