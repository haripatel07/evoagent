"""Reduced-design (§26.4) tests — offline only (no provider, no network)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = ROOT / "scripts" / "run_router_reduced.py"


def _load():
    spec = importlib.util.spec_from_file_location("run_router_reduced_test", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tasks(n: int):
    from evoagent.benchmarks.loader import load_benchmark

    return load_benchmark(str(ROOT / "benchmarks" / "ifeval_test.yaml"))[:n]


def _fake_eval(executor, evaluator, candidate, tasks):
    from evoagent.routing.pool import ConfigScore

    scores = []
    for t in tasks:
        h = (hash(candidate.config_id + t.id) % 100)
        scores.append(1.0 if h < 55 else 0.0)
    n = len(scores)
    return ConfigScore(
        config_id=candidate.config_id,
        mean_score=sum(scores) / n if n else 0.0,
        strict_accuracy=sum(1 for s in scores if s >= 1.0) / n if n else 0.0,
        per_task_scores=scores,
        task_ids=[t.id for t in tasks],
    )


def test_gate_ships_closed_by_default() -> None:
    assert _load().ROUTER_AUTHORIZATION_GRANTED is False


def test_gate_opens_with_env(monkeypatch) -> None:
    monkeypatch.setenv("ROUTER_AUTHORIZATION_GRANTED", "1")
    assert _load().ROUTER_AUTHORIZATION_GRANTED is True


def test_portfolio_is_four_unique_real_configs() -> None:
    from evoagent.routing.pool import build_candidate_pool

    m = _load()
    assert len(m.PORTFOLIO) == 4
    assert len(set(m.PORTFOLIO)) == 4
    ids = {c.config_id for c in build_candidate_pool(model="qwen2.5:1.5b")}
    assert set(m.PORTFOLIO).issubset(ids)


def test_main_refuses_when_gate_closed(monkeypatch, capsys) -> None:
    m = _load()
    monkeypatch.setattr(m, "ROUTER_AUTHORIZATION_GRANTED", False)
    assert m.main(["--authorize", "anything"]) == 1
    assert "gate is closed" in capsys.readouterr().err


def test_run_reduced_end_to_end_offline() -> None:
    m = _load()
    dev = _tasks(20)
    test = _tasks(28)[20:28]

    pool, router, meta, report = m.run_reduced(
        object(), object(), dev, test, _fake_eval
    )

    assert meta["design"] == "reduced"
    assert meta["amendment"] == "26.4"
    assert meta["dev_partition"] == "search"
    assert meta["dev_samples"] == len(dev)
    assert meta["test_samples"] == len(test)
    assert meta["best_fixed_id"] in meta["config_ids"]
    assert router.get_fallback() == meta["best_fixed_id"]

    assert len(pool.selected_configs) == 4
    assert [c.config_id for c in pool.all_candidates] == list(m.PORTFOLIO)
    assert set(pool.dev_scores) == set(m.PORTFOLIO)

    assert report.test_task_ids == [t.id for t in test]
    assert report.config_ids == list(m.PORTFOLIO)
    assert report.best_fixed_id == meta["best_fixed_id"]
    assert 0.0 <= report.dynamic_accuracy <= 1.0


def test_artifacts_roundtrip(tmp_path) -> None:
    from evoagent.routing.pool import load_candidate_pool, save_candidate_pool
    from evoagent.routing.router import ConfigRouter

    m = _load()
    pool, router, meta, report = m.run_reduced(
        object(), object(), _tasks(16), _tasks(20)[16:20], _fake_eval
    )

    save_candidate_pool(pool, tmp_path / "pool.json")
    router.save(tmp_path / "router.json")
    report.save(tmp_path / "report.json")

    loaded_pool = load_candidate_pool(tmp_path / "pool.json")
    loaded_router = ConfigRouter.load(tmp_path / "router.json")
    assert [c.config_id for c in loaded_pool.selected_configs] == list(m.PORTFOLIO)
    assert loaded_router.get_fallback() == router.get_fallback()


def test_groq_confirmation_is_distinct_and_named() -> None:
    m = _load()
    local = m._load_driver().ROUTER_CONFIRMATION
    assert m.GROQ_CONFIRMATION != local
    assert "Groq" in m.GROQ_CONFIRMATION
    assert "non-local" in m.GROQ_CONFIRMATION


def test_main_rejects_wrong_string_for_groq(monkeypatch, capsys) -> None:
    m = _load()
    monkeypatch.setattr(m, "ROUTER_AUTHORIZATION_GRANTED", True)
    rc = m.main(["--authorize", "not-the-string", "--provider", "groq"])
    assert rc == 1
    assert "mismatch" in capsys.readouterr().err


def test_build_executor_requires_groq_key(monkeypatch) -> None:
    m = _load()
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(SystemExit):
        m._build_executor("groq", "results/router/cache_groq.json")


def test_model_is_baked_into_genomes() -> None:
    from evoagent.routing.pool import build_candidate_pool

    for c in build_candidate_pool(model="openai/gpt-oss-20b"):
        assert c.genome.model == "openai/gpt-oss-20b"
