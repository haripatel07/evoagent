"""ConfigRouter demo-track re-fit tests — offline only (no provider, no network).

Verifies the demo gate is closed, the exact §26.2 confirmation string is on
file, the script refuses without authorization, and that the re-fit pipeline
runs deterministically against a fake executor/evaluator.

Status recorded: **DEMO TRACK ONLY / NOT EVIDENCE / NOT EXECUTED**.
"""

from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = ROOT / "scripts" / "run_demo_refit.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("run_demo_refit_test", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeResult:
    def __init__(self, success: bool, output: str, error=None):
        self.success = success
        self.output = output
        self.error = error


class _FakeExecutor:
    """Deterministic stand-in: encodes strategy choice in the output."""

    def execute(self, name, genome, task, seed=42):
        def _val(v):
            return getattr(v, "value", v)

        key = (
            f"{_val(genome.planning_strategy)}|"
            f"{_val(genome.reasoning_strategy)}|"
            f"{_val(genome.verification_strategy)}"
        )
        return _FakeResult(True, key, None)


class _FakeEvaluator:
    """Scores from output+task so different configs disagree."""

    def evaluate(self, result, task):
        class _Eval:
            pass

        h = (hash(result.output + task.id) % 100)
        ev = _Eval()
        ev.score = 1.0 if h < 50 else 0.0
        ev.correct = ev.score >= 1.0
        return ev


def _tasks(n: int = 8):
    from evoagent.benchmarks.loader import load_benchmark

    return load_benchmark(str(ROOT / "benchmarks" / "ifeval_test.yaml"))[:n]


# -- gate ------------------------------------------------------------------


def test_demo_gate_is_closed() -> None:
    module = _load_script()
    assert module.DEMO_REFIT_AUTHORIZATION_GRANTED is False


def test_confirmation_is_single_line() -> None:
    module = _load_script()
    assert "\n" not in module.DEMO_REFIT_CONFIRMATION
    assert module.DEMO_REFIT_CONFIRMATION.strip() == module.DEMO_REFIT_CONFIRMATION


def test_confirmation_string_is_on_file_in_authorization_doc() -> None:
    module = _load_script()
    docs = (ROOT / "docs" / "authorization.md").read_text(encoding="utf-8")
    assert module.DEMO_REFIT_CONFIRMATION in docs


def test_script_refuses_while_gate_is_closed() -> None:
    module = _load_script()
    args = argparse.Namespace(authorize=module.DEMO_REFIT_CONFIRMATION)
    with pytest.raises(SystemExit) as exc:
        module._check_authorization(args)
    assert exc.value.code == 1


def test_script_rejects_wrong_confirmation(monkeypatch) -> None:
    module = _load_script()
    monkeypatch.setattr(module, "DEMO_REFIT_AUTHORIZATION_GRANTED", True)
    args = argparse.Namespace(authorize="not the string")
    with pytest.raises(SystemExit) as exc:
        module._check_authorization(args)
    assert exc.value.code == 1


def test_script_accepts_exact_confirmation_when_open(monkeypatch) -> None:
    module = _load_script()
    monkeypatch.setattr(module, "DEMO_REFIT_AUTHORIZATION_GRANTED", True)
    args = argparse.Namespace(authorize=module.DEMO_REFIT_CONFIRMATION)
    module._check_authorization(args)  # must not raise


# -- plan mode -------------------------------------------------------------


def test_check_is_plan_only_and_needs_no_authorization(capsys) -> None:
    module = _load_script()
    rc = module.cmd_check(argparse.Namespace(tasks=4, model="test-model"))
    out = capsys.readouterr().out
    assert rc == 0
    assert "PLAN ONLY" in out
    assert "CLOSED" in out
    assert "32" in out  # 32 candidate configs


# -- pipeline (offline, fake executor) -------------------------------------


def test_run_refit_produces_pool_router_and_honest_meta() -> None:
    module = _load_script()
    tasks = _tasks(8)
    pool, router, meta = module.run_refit(
        executor=_FakeExecutor(),
        evaluator=_FakeEvaluator(),
        tasks=tasks,
        model="test-model",
        k=4,
    )

    assert meta["track"] == "demo"
    assert meta["not_evidence"] is True
    assert meta["model"] == "test-model"
    assert 1 <= len(meta["config_ids"]) <= 4
    assert meta["best_fixed_id"] in meta["config_ids"]
    assert meta["fallback_config_id"] == meta["best_fixed_id"]

    assert len(pool.selected_configs) == len(meta["config_ids"])
    assert set(pool.dev_scores)  # calibration scores present
    assert pool.search_scores == {}

    assert router.get_fallback() == meta["best_fixed_id"]
    decision = router.route_task(tasks[0])
    assert decision.config_id in meta["config_ids"]


def test_run_refit_router_roundtrips_through_disk(tmp_path) -> None:
    from evoagent.routing.router import ConfigRouter

    module = _load_script()
    tasks = _tasks(8)
    pool, router, meta = module.run_refit(
        executor=_FakeExecutor(),
        evaluator=_FakeEvaluator(),
        tasks=tasks,
        model="test-model",
        k=4,
    )

    out = tmp_path / "router_demo.json"
    router.save(out)
    reloaded = ConfigRouter.load(out)

    assert reloaded.get_fallback() == router.get_fallback()
    assert reloaded.route_task(tasks[0]).config_id == router.route_task(tasks[0]).config_id
