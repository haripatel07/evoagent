"""Finalizer tests — offline. The finalizer turns the report artifact into the
results doc; these tests pin the predeclared verdict logic and the refusal to
write without a report.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = ROOT / "scripts" / "finalize_router_results.py"


def _load():
    spec = importlib.util.spec_from_file_location("finalize_router_results_test", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _report(fixed: float, dynamic: float, ci_lower: float, ci_upper: float) -> dict:
    return {
        "test_task_ids": [f"ifeval_{i}" for i in range(10)],
        "config_ids": ["c0", "c1", "c2", "c3"],
        "best_fixed_id": "c0",
        "bootstrap_ci": [ci_lower, ci_upper],
        "mcnemar_p_value": 0.03125,
        "win_loss_tie": [3, 1, 6],
        "fixed_accuracy": fixed,
        "dynamic_accuracy": dynamic,
        "random_accuracy": 0.40,
        "oracle_accuracy": 0.90,
        "total_calls": 40,
    }


def test_verdict_positive_when_ci_lower_above_zero() -> None:
    m = _load()
    assert m.verdict_for(0.50, 0.60, 0.02, 0.18) == "POSITIVE"


def test_verdict_negative_when_point_estimate_not_better() -> None:
    m = _load()
    assert m.verdict_for(0.60, 0.55, -0.12, 0.02) == "NEGATIVE"


def test_verdict_negative_when_ci_upper_at_or_below_zero() -> None:
    m = _load()
    assert m.verdict_for(0.50, 0.50, -0.10, 0.0) == "NEGATIVE"


def test_verdict_inconclusive_when_ci_includes_zero_but_point_positive() -> None:
    m = _load()
    assert m.verdict_for(0.50, 0.53, -0.01, 0.07) == "INCONCLUSIVE"


def test_doc_reports_verdict_and_numbers() -> None:
    m = _load()
    doc = m.build_results_doc(_report(0.50, 0.60, 0.02, 0.18), "2026-10-19")
    assert "**EXECUTED**" in doc
    assert "**POSITIVE**" in doc
    assert "0.6000" in doc and "0.5000" in doc
    assert "[+0.0200, +0.1800]" in doc
    assert "`c0`" in doc  # best-fixed id rendered


def test_doc_marks_inconclusive_honestly() -> None:
    m = _load()
    doc = m.build_results_doc(_report(0.50, 0.53, -0.01, 0.07), "2026-10-19")
    assert "INCONCLUSIVE" in doc
    assert "includes zero" in doc


def test_doc_reflects_reduced_design_from_meta() -> None:
    m = _load()
    meta = {"design": "reduced", "amendment": "26.4"}
    doc = m.build_results_doc(_report(0.50, 0.60, 0.02, 0.18), "2026-10-19", meta)
    assert "reduced (§26.4)" in doc
    assert "a priori" in doc
    assert "Candidate portfolio (4 configs, a priori)" in doc


def test_doc_defaults_to_full_design_without_meta() -> None:
    m = _load()
    doc = m.build_results_doc(_report(0.50, 0.60, 0.02, 0.18), "2026-10-19")
    assert "full (§26.3)" in doc
    assert "Candidate pool (32 configs)" in doc


def test_doc_labels_provider_substitution() -> None:
    m = _load()
    meta = {"design": "reduced", "provider": "groq", "model": "openai/gpt-oss-20b"}
    doc = m.build_results_doc(_report(0.50, 0.60, 0.02, 0.18), "2026-10-19", meta)
    assert "Groq" in doc
    assert "§26.5" in doc
    assert "non-local" in doc


def test_main_refuses_without_report(monkeypatch, tmp_path, capsys) -> None:
    m = _load()
    monkeypatch.setattr(m, "REPORT_PATH", tmp_path / "missing.json")
    monkeypatch.setattr(m, "DOC_PATH", tmp_path / "out.md")
    rc = m.main([])
    assert rc == 1
    assert not (tmp_path / "out.md").exists()
    assert "Refusing" in capsys.readouterr().err


def test_main_writes_doc_from_report(monkeypatch, tmp_path) -> None:
    m = _load()
    rp = tmp_path / "report.json"
    rp.write_text(__import__("json").dumps(_report(0.50, 0.60, 0.02, 0.18)))
    out = tmp_path / "results.md"
    monkeypatch.setattr(m, "REPORT_PATH", rp)
    monkeypatch.setattr(m, "DOC_PATH", out)
    assert m.main(["--verified-on", "2026-10-19"]) == 0
    assert out.exists()
    assert "POSITIVE" in out.read_text()
