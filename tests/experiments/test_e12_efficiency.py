"""E12 efficiency analysis tests — offline only (zero provider calls).

Covers ``src/evoagent/experiments/e12_efficiency.py`` and the closed
driver ``scripts/run_e12.py``: every inventoried source path exists,
measured telemetry spot-checks match the artifacts exactly, absent
telemetry is reported ``null`` with a reason, derived math is
reproducible (cache lookups/hit rates, attempt sums, aggregate sum),
the E8 follow-up documentation discrepancy is flagged and left
unchanged, the module and driver contain no network/provider surface,
and the fresh ``results/final/e12_efficiency/result.json`` artifact is
written once with overwrite refusal.

Historical result artifacts are read-only here (protected md5 checks
run separately via the validation flow).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

from evoagent.experiments import e12_efficiency as e12

ROOT = Path(__file__).resolve().parents[2]

_BANNED_PATTERNS = (
    r"\brequests\b",
    r"\bhttpx\b",
    r"\burllib\b",
    r"\bsocket\b",
    r"\bsubprocess\b",
    r"urlopen",
    r"https?://",
    r"evoagent\.llm\.",
    r"evoagent\.agents\.",
    r"\bimport\b[^\n]*authorization",
    r"\bfrom\b[^\n]*authorization",
)


@pytest.fixture(scope="module")
def analysis() -> dict:
    return e12.e12_analysis(ROOT)


@pytest.fixture(scope="module")
def records(analysis: dict) -> dict[str, dict]:
    return {r["id"]: r for r in analysis["measured_records"]}


# --- A. source inventory ------------------------------------------------------


def test_every_inventoried_path_exists() -> None:
    assert e12.e12_verify_sources(ROOT)


def test_inventory_shape() -> None:
    analyzed = [
        s for s in e12.E12_SOURCES if s.get("analyzed", True) and s.get("path")
    ]
    assert len(analyzed) == 23
    reuse = [s for s in e12.E12_SOURCES if s["id"] == "group_b_reuse_arms"]
    assert reuse and reuse[0]["path"] is None
    excluded_ids = {s["id"] for s in e12.E12_SOURCES if not s.get("analyzed", True)}
    assert excluded_ids == {
        "e1_partial_caches",
        "e4_attempt1_failure",
        "e11_pop_6_attempt1_failure",
        "group_b_reuse_arms",
        "historical_research_result",
    }


# --- B. measured telemetry spot-checks ---------------------------------------


def test_spot_checks(analysis: dict, records: dict) -> None:
    e13 = records["e13"]["measured"]["provider_calls"]
    assert (e13["budget_used_calls"], e13["successful_calls"],
            e13["failed_calls"]) == (55, 55, 0)

    e6 = records["e6"]
    gm = e6["measured"]["llm_guided_mutation"]
    assert e6["measured"]["provider_calls"]["budget_used_calls"] == 51
    assert gm["evaluation_provider_calls"] == 42
    assert gm["total_provider_calls"] == 51
    assert gm["llm_guided_mutation_fallbacks"] == 2
    assert gm["random_mutation_calls"] == 2

    ctl = records["e14_control"]["measured"]["provider_calls"]
    assert (ctl["budget_used_calls"], ctl["cache_hits"],
            ctl["cache_misses"]) == (54, 43, 54)

    assert records["e2"]["measured"]["provider_calls"]["budget_used_calls"] == 19
    assert records["e0"]["measured"]["provider_calls"]["budget_used_calls"] == 12

    e4 = records["e4"]["measured"]
    assert e4["provider_calls"]["budget_used_calls"] == 217  # combined view
    assert e4["attempt_1"]["provider_calls"]["budget_used_calls"] == 216
    assert e4["recovery_run"]["successful_calls"] == 1
    assert e4["latency"]["count"] == 1  # attempt_2_only scope

    p6 = records["e11_pop_6"]["measured"]
    p6_calls = p6["provider_calls"]
    assert p6_calls["budget_used_calls"] == 73
    assert p6_calls["successful_calls"] == 72
    assert p6_calls["failed_calls"] == 1
    assert p6_calls["cache_hits"] == 145
    assert p6_calls["cache_misses"] == 73
    assert p6["latency"]["count"] == 1  # recovery run only
    assert p6["attempt_1"]["provider_calls"]["budget_used_calls"] == 72

    assert analysis["provider_calls_made_by_e12"] == 0
    assert analysis["model_pulls"] == 0
    assert analysis["status"] == "COMPLETED"
    assert analysis["authorization_sheet"] is None


# --- C. unavailable → null with reasons --------------------------------------


def test_unavailable_telemetry_is_null_with_reason(
    analysis: dict, records: dict
) -> None:
    assert records["e0"]["measured"]["wall_clock"] is None
    assert "wall_clock" in records["e0"]["unavailable"]
    assert records["e1"]["measured"]["wall_clock"] is None
    assert "wall_clock" in records["e1"]["unavailable"]
    assert "historical_latency_tokens" in records["e1"]["unavailable"]
    assert records["e1"]["measured"]["task_evaluations"]["count"] is None

    missing = analysis["missing_telemetry"]
    assert missing["wall_clock_unavailable"] == ["e0", "e1"]
    assert missing["task_evaluations_unavailable"] == ["e1"]
    assert "e13" not in missing["token_integrity_caveat_scope"]
    assert "e2" not in missing["token_integrity_caveat_scope"]
    assert set(missing["token_integrity_caveat_scope"]) == {
        r["id"]
        for r in analysis["measured_records"]
        if r["measured"]["token_integrity"] == "stale_duplicate_possible"
    }

    for rec in analysis["measured_records"]:
        if rec["id"] in ("e0", "e1"):
            assert rec["measured"]["wall_clock"] is None
        elif rec["id"] in ("e4", "e11_pop_6"):
            assert rec["measured"]["wall_clock"]["span_seconds_derived"] > 0
        else:
            w = rec["measured"]["wall_clock"]
            assert w is None or w["span_seconds_derived"] > 0


# --- D. derived math ----------------------------------------------------------


def test_derived_cache_math(analysis: dict, records: dict) -> None:
    dv = analysis["derived"]
    arm_a = dv["e5_arm_a"]
    assert arm_a["cache_lookups_derived"] == 73  # 49 hits + 24 misses
    assert arm_a["cache_hit_rate_derived"] == pytest.approx(49 / 73, abs=1e-6)
    assert arm_a["tokens_per_task_evaluation_derived"] is None  # caveat

    e2 = dv["e2"]
    assert e2["cache_lookups_derived"] == 19
    assert e2["cache_hit_rate_derived"] == 0.0
    assert e2["tokens_per_provider_call_derived"] == pytest.approx(
        1628 / 19, abs=1e-6
    )  # cache-OFF/zero-hit scope → exact → rates allowed

    e13 = dv["e13"]
    assert e13["tokens_per_provider_call_derived"] == pytest.approx(
        5070 / 55, abs=1e-6
    )  # cache OFF: misses stay 0 → budget_used is the call count
    assert e13["tokens_per_task_evaluation_derived"] == pytest.approx(
        5070 / 54, abs=1e-6
    )

    for rid, d in dv.items():
        rec = records[rid]["measured"]
        hits = rec["provider_calls"]["cache_hits"] or 0
        misses = rec["provider_calls"]["cache_misses"] or 0
        assert d["cache_lookups_derived"] == hits + misses
        if hits + misses:
            assert d["cache_hit_rate_derived"] == pytest.approx(
                hits / (hits + misses), abs=1e-6
            )
        else:
            assert d["cache_hit_rate_derived"] is None


def test_derived_attempt_sums(analysis: dict) -> None:
    dv = analysis["derived"]
    e4 = dv["e4"]["attempt_sums"]
    assert e4["provider_calls_combined_recorded"] == 217  # never 433
    assert e4["latency_count_derived"] == 217  # 216 + 1
    assert e4["latency_total_ms_derived"] == pytest.approx(
        1801183.558 + 51216.145, abs=0.5
    )
    assert e4["tokens_total_derived"] == 25410 + 17376

    p6 = dv["e11_pop_6"]["attempt_sums"]
    assert p6["provider_calls_combined_recorded"] == 73
    assert p6["latency_count_derived"] == 73
    assert p6["tokens_total_derived"] == 7795 + 3080

    assert dv["e4"]["task_evaluations"]["count"] == 216  # recorded budget
    assert dv["e14_control"]["task_evaluations"]["count"] == 96


def test_aggregate_is_self_consistent(analysis: dict) -> None:
    total = sum(
        r["measured"]["provider_calls"]["budget_used_calls"] or 0
        for r in analysis["measured_records"]
    )
    assert analysis["aggregate_derived"][
        "sum_provider_calls_over_analyzed_records"
    ] == total
    assert analysis["aggregate_derived"]["record_count"] == 23
    assert total == 1546  # regression guard against artifact drift


# --- E. E8 follow-up discrepancy ---------------------------------------------


def test_e8_followup_discrepancy_flagged(analysis: dict, records: dict) -> None:
    for rid in ("e8f_off", "e8f_on"):
        assert records[rid]["doc_discrepancy"]
        assert records[rid]["status"] == "COMPLETED"
        assert records[rid]["measured"]["provider_calls"][
            "budget_used_calls"
        ] > 0
    assert any("E8_FOLLOWUP" in f for f in analysis["findings"])
    inv = {s["id"]: s for s in analysis["inventory"]}
    assert inv["e8f_off"]["doc_discrepancy"] and inv["e8f_on"]["doc_discrepancy"]


def test_findings_reference_recorded_values(analysis: dict) -> None:
    joined = "\n".join(analysis["findings"])
    assert "1546 provider calls" in joined
    assert "E6 special mode" in joined
    assert "E13 efficiency" in joined
    assert "E14 cache-mediated variation" in joined
    assert "E4 two-attempt efficiency" in joined
    assert "Cache hit rate" in joined


# --- F. zero-network surface --------------------------------------------------


def test_module_and_driver_have_no_network_surface() -> None:
    for rel in (
        "src/evoagent/experiments/e12_efficiency.py",
        "scripts/run_e12.py",
    ):
        text = (ROOT / rel).read_text(encoding="utf-8")
        for pattern in _BANNED_PATTERNS:
            assert not re.search(pattern, text), f"{rel}: {pattern}"


def test_driver_never_imports_the_authorization_gate() -> None:
    text = (ROOT / "scripts" / "run_e12.py").read_text(encoding="utf-8")
    assert "AUTHORIZATION" not in text.upper() or "no authorization" in text
    assert "e14_ablation" not in text  # driver reads via module inventory only


# --- G. artifact writing ------------------------------------------------------


def test_write_artifact_to_temp_and_refuse_overwrite(
    analysis: dict, tmp_path: Path
) -> None:
    out = e12.e12_write_artifact(tmp_path, analysis)
    assert out == tmp_path / e12.E12_OUTPUT_ROOT / e12.E12_RESULT_NAME
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["experiment"] == "E12"
    assert payload["provider_calls_made_by_e12"] == 0
    with pytest.raises(e12.E12Error, match="overwrite"):
        e12.e12_write_artifact(tmp_path, analysis)


def test_repo_artifact_exists_and_matches_analysis(analysis: dict) -> None:
    out = ROOT / e12.E12_OUTPUT_ROOT / e12.E12_RESULT_NAME
    assert out.exists(), "run scripts/run_e12.py first"
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["status"] == "COMPLETED"
    assert payload["provider_calls_made_by_e12"] == 0
    assert payload["model_pulls"] == 0
    assert payload["aggregate_derived"] == analysis["aggregate_derived"]
    assert len(payload["measured_records"]) == len(analysis["measured_records"])


def test_write_refuses_overwrite_on_repo_path() -> None:
    out = ROOT / e12.E12_OUTPUT_ROOT / e12.E12_RESULT_NAME
    if out.exists():  # always true after the driver ran in this session
        with pytest.raises(e12.E12Error, match="overwrite"):
            e12.e12_write_artifact(ROOT, {"experiment": "E12"})
