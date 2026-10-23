"""Demo-app plumbing tests — offline, no provider calls.

The demo is not evidence, but it must not mislabel custom prompts or send the
evidence model to a different provider. These tests pin both behaviours.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from evoagent.agents.executor import AgentExecutionResult
from evoagent.routing import demo_app

ROOT = Path(__file__).resolve().parents[2]
POOL_PATH = ROOT / "results" / "router" / "candidate_pool.json"


class _FakeExecutor:
    def execute(self, agent_id, genome, task, seed=None):  # noqa: ANN001
        return AgentExecutionResult(
            agent_id=agent_id,
            task_id=task.id,
            output="hello",
            success=True,
        )


def test_candidates_are_rebound_to_the_demo_model(monkeypatch) -> None:
    monkeypatch.setattr(demo_app, "_pool_path", POOL_PATH)
    monkeypatch.setattr(demo_app, "DEMO_MODEL", "openai/gpt-oss-20b")

    candidates = demo_app._load_candidates()

    assert len(candidates) == 4
    assert all(c.genome.model == "openai/gpt-oss-20b" for c in candidates.values())


def test_cache_key_is_scoped_to_the_demo_model(monkeypatch) -> None:
    task = demo_app._custom_task("Reply with one word: hello")
    monkeypatch.setattr(demo_app, "DEMO_MODEL", "model-a")
    first = demo_app._cache_key("cfg", task)
    monkeypatch.setattr(demo_app, "DEMO_MODEL", "model-b")
    second = demo_app._cache_key("cfg", task)
    assert first.startswith("model-a:")
    assert second.startswith("model-b:")
    assert first != second


def test_custom_prompt_is_not_scored(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(demo_app, "DEMO_CACHE_PATH", tmp_path / "demo_cache.json")
    monkeypatch.setattr(demo_app, "_candidates_by_id", {"cfg": SimpleNamespace(genome=None)})
    monkeypatch.setattr(demo_app, "_get_executor", lambda: _FakeExecutor())

    task = demo_app._custom_task("Reply with one word: hello")
    result = demo_app._run_config("cfg", task)

    assert result["success"] is True
    assert result["output"] == "hello"
    assert result["score"] is None
    assert result["correct"] is None
