"""Demo-app plumbing tests — offline, no provider calls.

The demo is not evidence, but it must not mislabel custom prompts, must send
its own provider model, and must answer the dashboard SPA's cross-origin
requests (the dashboard page calls this server on port 8770).
"""

from __future__ import annotations

import json
import threading
from contextlib import contextmanager
from http.server import HTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from evoagent.agents.executor import AgentExecutionResult
from evoagent.routing import demo_app

ROOT = Path(__file__).resolve().parents[2]
POOL_PATH = ROOT / "results" / "router" / "candidate_pool.json"


@contextmanager
def running_server():
    """Serve the demo handler on an ephemeral local port."""
    server = HTTPServer(("127.0.0.1", 0), demo_app.DemoHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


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


def test_dashboard_preflight_is_accepted() -> None:
    """The dashboard SPA (port 8765) posts JSON to this server cross-origin."""
    with running_server() as base:
        request = Request(f"{base}/api/route", method="OPTIONS")
        with urlopen(request, timeout=10) as response:
            assert response.status == 204
            assert response.headers.get("Access-Control-Allow-Origin") == "*"
            assert "POST" in (response.headers.get("Access-Control-Allow-Methods") or "")
            assert "Content-Type" in (response.headers.get("Access-Control-Allow-Headers") or "")


def test_demo_json_responses_carry_cors_headers() -> None:
    with running_server() as base:
        with urlopen(f"{base}/api/health", timeout=10) as response:
            assert response.headers.get("Access-Control-Allow-Origin") == "*"
            payload = json.loads(response.read())
        assert payload["status"] == "ok"

        bad = Request(
            f"{base}/api/route",
            data=b"not-json",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urlopen(bad, timeout=10)
        except HTTPError as exc:
            assert exc.code == 400
            assert exc.headers.get("Access-Control-Allow-Origin") == "*"
        else:
            raise AssertionError("expected HTTP 400 for a non-JSON body")
