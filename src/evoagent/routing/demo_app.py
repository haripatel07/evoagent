#!/usr/bin/env python3
"""
ConfigRouter live demo server.

Standalone stdlib HTTP server (no external deps) serving an interactive
page for the ConfigRouter live demo.

Run: python -m evoagent.routing.demo_app

Environment:
    GROQ_API_KEY            (required for live model calls)
    EVOAGENT_DEMO_BASE_URL  (default https://api.groq.com/openai/v1)
    EVOAGENT_DEMO_MODEL     (default openai/gpt-oss-20b)
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.benchmarks.task import BenchmarkTask, TaskScoring
from evoagent.evaluation.evaluator import Evaluator
from evoagent.llm.config import LLMExecutionConfig, LLMSettings
from evoagent.llm.client import OpenAICompatibleClient
from evoagent.routing.pool import load_candidate_pool
from evoagent.routing.router import ConfigRouter


# Configuration
DEMO_PORT = 8770
DEMO_MODEL = os.environ.get("EVOAGENT_DEMO_MODEL", "openai/gpt-oss-20b")
DEMO_BASE_URL = os.environ.get(
    "EVOAGENT_DEMO_BASE_URL", "https://api.groq.com/openai/v1"
)
DEMO_API_KEY = os.environ.get("GROQ_API_KEY", "")

# Paths
# Demo-track artifacts (produced by scripts/run_demo_refit.py) are preferred;
# the evidence-track artifacts are used as a fallback if the demo refit was
# never run. The two tracks are never mixed in one run.
DEMO_ROUTER_PATH = Path("results/router/router_demo.json")
DEMO_POOL_PATH = Path("results/router/candidate_pool_demo.json")
ROUTER_PATH = Path("results/router/router.json")
POOL_PATH = Path("results/router/candidate_pool.json")
BENCHMARK_PATH = Path("benchmarks/ifeval_test.yaml")
DEMO_CACHE_PATH = Path("results/router/demo_cache.json")
DEMO_CACHE_LOCK = threading.Lock()

# Resolved artifact paths (chosen in main())
_router_path: Path = DEMO_ROUTER_PATH
_pool_path: Path = DEMO_POOL_PATH

# Global state (populated in main())
_executor: LLMExecutor | None = None
_evaluator = Evaluator()
_router: ConfigRouter | None = None
_router_fallback: str = ""
_candidates_by_id: dict[str, Any] = {}
_tasks_by_id: dict[str, BenchmarkTask] = {}
_demo_task_ids: list[str] = []


def _set_demo_tasks(limit: int = 20) -> None:
    """Load the IFEval test partition, keeping a subset for the dropdown."""
    global _tasks_by_id, _demo_task_ids
    tasks = load_benchmark(str(BENCHMARK_PATH))
    _tasks_by_id = {t.id: t for t in tasks}
    _demo_task_ids = [t.id for t in tasks[:limit]]


def _init_executor() -> LLMExecutor:
    """Build the demo executor backed by the Groq OpenAI-compatible endpoint."""
    if not DEMO_API_KEY:
        raise RuntimeError(
            "GROQ_API_KEY not set. Set it in the environment for the live demo."
        )

    execution = LLMExecutionConfig(
        max_calls=1000,
        max_retries=2,
        retry_delay_seconds=1.0,
        use_cache=True,
        cache_path=str(DEMO_CACHE_PATH),
        timeout_seconds=30.0,
    )
    settings = LLMSettings(
        base_url=DEMO_BASE_URL,
        api_key=DEMO_API_KEY,
        timeout_seconds=30.0,
        default_max_tokens=512,
    )
    return LLMExecutor(
        client=OpenAICompatibleClient(settings),
        settings=settings,
        execution=execution,
    )


def _get_executor() -> LLMExecutor:
    global _executor
    if _executor is None:
        _executor = _init_executor()
    return _executor


def _load_router() -> tuple[ConfigRouter, str]:
    """Load the trained router and its fallback config id."""
    router = ConfigRouter.load(_router_path)
    return router, router.get_fallback() or ""


def _load_candidates() -> dict[str, Any]:
    pool = load_candidate_pool(_pool_path)
    candidates = {c.config_id: c for c in pool.all_candidates}
    for candidate in candidates.values():
        # The evidence pool pins the evidence model (local Ollama). The demo
        # targets its own provider/model, so override the genome's model;
        # otherwise a local-only model id is sent to the remote endpoint.
        candidate.genome.model = DEMO_MODEL
    return candidates


def _load_demo_cache() -> dict:
    if DEMO_CACHE_PATH.exists():
        with DEMO_CACHE_PATH.open() as f:
            return json.load(f)
    return {}


def _save_demo_cache(cache: dict) -> None:
    DEMO_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with DEMO_CACHE_LOCK:
        with DEMO_CACHE_PATH.open("w") as f:
            json.dump(cache, f, indent=2)


def _cache_key(config_id: str, task: BenchmarkTask) -> str:
    digest = hashlib.md5(task.input.encode("utf-8")).hexdigest()[:16]
    return f"{DEMO_MODEL}:{config_id}:{task.id}:{digest}"


def _run_config(config_id: str, task: BenchmarkTask) -> dict:
    """Run one config on a task, with a persistent demo cache."""
    cache = _load_demo_cache()
    key = _cache_key(config_id, task)
    if key in cache:
        return {**cache[key], "cached": True}

    candidate = _candidates_by_id.get(config_id)
    if candidate is None:
        return {
            "config_id": config_id,
            "output": "",
            "score": None,
            "correct": None,
            "success": False,
            "error": f"unknown config_id: {config_id}",
            "cached": False,
        }

    executor = _get_executor()
    result = executor.execute(
        f"demo_{config_id}", candidate.genome, task, seed=42
    )

    if result.success:
        if task.category == "custom":
            # No reference answer exists for a free-text prompt: report the
            # output but do not manufacture a score or a correctness verdict.
            score = None
            correct = None
        else:
            eval_result = _evaluator.evaluate(result, task)
            score = eval_result.score
            correct = eval_result.correct
    else:
        score = None
        correct = None

    result_dict = {
        "config_id": config_id,
        "output": result.output,
        "score": score,
        "correct": correct,
        "success": result.success,
        "error": result.error,
        "cached": False,
    }

    cache[key] = result_dict
    _save_demo_cache(cache)
    return result_dict


def _route(task: BenchmarkTask) -> dict:
    """Route a task through the trained router."""
    if _router is None:
        return {
            "config_id": _router_fallback,
            "confidence": 0.0,
            "decision_path": [],
            "feature_vector": [],
            "fallback_used": True,
        }
    decision = _router.route_task(task)
    return {
        "config_id": decision.config_id,
        "confidence": decision.confidence,
        "decision_path": decision.decision_path,
        "feature_vector": decision.feature_vector,
        "fallback_used": decision.fallback_used,
    }


def _custom_task(prompt: str) -> BenchmarkTask:
    """Wrap a free-text prompt as a task (no reference answer)."""
    return BenchmarkTask(
        id="custom",
        description="Custom prompt",
        input=prompt,
        expected_output="(no reference answer)",
        category="custom",
        difficulty=3,
        scoring=TaskScoring(mode="exact"),
    )


class DemoHandler(BaseHTTPRequestHandler):
    """HTTP request handler for the demo server."""

    def do_OPTIONS(self) -> None:
        """CORS preflight: the dashboard SPA (port 8765) calls this demo server."""
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept")
        self.end_headers()

    def _send_json(self, data: dict, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        # Cross-origin reads from the dashboard SPA; the demo server stays a
        # separate process, and the dashboard API itself remains GET-only.
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def _send_html(self, html: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(html.encode())

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            self._serve_demo_page()
        elif self.path == "/api/tasks":
            self._send_json({
                "tasks": [
                    {"id": tid, "prompt": _tasks_by_id[tid].input}
                    for tid in _demo_task_ids
                ]
            })
        elif self.path == "/api/health":
            self._send_json({
                "status": "ok",
                "model": DEMO_MODEL,
                "router_loaded": _router is not None,
                "fallback_config_id": _router_fallback,
                "config_count": len(_candidates_by_id),
            })
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self) -> None:
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length).decode()
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            self._send_json({"error": "Invalid JSON"}, 400)
            return

        try:
            if self.path == "/api/route":
                self._handle_route(data)
            elif self.path == "/api/run":
                self._handle_run(data)
            elif self.path == "/api/compare":
                self._handle_compare(data)
            else:
                self._send_json({"error": "Not found"}, 404)
        except Exception as exc:  # noqa: BLE001 - surface errors to the UI
            self._send_json({"error": str(exc)}, 500)

    def _resolve_task(self, data: dict) -> BenchmarkTask | None:
        task_id = str(data.get("task_id", "")).strip()
        if task_id and task_id in _tasks_by_id:
            return _tasks_by_id[task_id]
        prompt = str(data.get("prompt", "")).strip()
        if prompt:
            return _custom_task(prompt)
        return None

    def _handle_route(self, data: dict) -> None:
        task = self._resolve_task(data)
        if task is None:
            self._send_json({"error": "task_id or prompt required"}, 400)
            return
        self._send_json(_route(task))

    def _handle_run(self, data: dict) -> None:
        task = self._resolve_task(data)
        config_id = str(data.get("config_id", "")).strip()
        if task is None or not config_id:
            self._send_json({"error": "task_id (or prompt) and config_id required"}, 400)
            return
        self._send_json(_run_config(config_id, task))

    def _handle_compare(self, data: dict) -> None:
        """Run a side-by-side comparison: fixed baseline vs dynamic (routed)."""
        task = self._resolve_task(data)
        if task is None:
            self._send_json({"error": "task_id or prompt required"}, 400)
            return

        mode = data.get("mode", "benchmark")  # benchmark | custom
        fixed_config_id = str(data.get("fixed_config", "")).strip() or _router_fallback

        route_result = _route(task)
        dynamic_config = route_result["config_id"]

        start = time.time()
        fixed_result = _run_config(fixed_config_id, task)
        fixed_ms = int((time.time() - start) * 1000)

        start = time.time()
        dynamic_result = _run_config(dynamic_config, task)
        dynamic_ms = int((time.time() - start) * 1000)

        # Verdict only when a reference answer exists (benchmark mode).
        verdict = None
        if mode == "benchmark" and fixed_result["correct"] is not None:
            fc = bool(fixed_result["correct"])
            dc = bool(dynamic_result["correct"])
            if dc and not fc:
                verdict = "dynamic"
            elif fc and not dc:
                verdict = "fixed"
            elif fc and dc:
                verdict = "tie"
            else:
                verdict = "both_wrong"

        self._send_json({
            "mode": mode,
            "fixed": {
                "config_id": fixed_config_id,
                "output": fixed_result["output"],
                "score": fixed_result.get("score"),
                "correct": fixed_result.get("correct"),
                "latency_ms": fixed_ms,
                "cached": fixed_result.get("cached", False),
                "error": fixed_result.get("error"),
            },
            "dynamic": {
                "config_id": dynamic_config,
                "output": dynamic_result["output"],
                "score": dynamic_result.get("score"),
                "correct": dynamic_result.get("correct"),
                "latency_ms": dynamic_ms,
                "cached": dynamic_result.get("cached", False),
                "error": dynamic_result.get("error"),
            },
            "routing": {
                "selected_config": dynamic_config,
                "confidence": route_result["confidence"],
                "decision_path": route_result["decision_path"],
                "feature_vector": route_result["feature_vector"],
                "fallback_used": route_result["fallback_used"],
            },
            "verdict": verdict,
        })

    def _serve_demo_page(self) -> None:
        self._send_html(_DEMO_HTML)


_DEMO_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>EvoAgent ConfigRouter — Live Demo</title>
    <style>
        * { box-sizing: border-box; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; padding: 20px; background: #f5f5f5; color: #333; }
        .container { max-width: 1200px; margin: 0 auto; }
        h1 { color: #2c3e50; margin-bottom: 0.5rem; }
        .subtitle { color: #666; margin-bottom: 2rem; }
        .mode-toggle { display: flex; gap: 1rem; margin-bottom: 1.5rem; }
        .mode-btn { padding: 0.75rem 1.5rem; border: 2px solid #ddd; background: white; border-radius: 8px; cursor: pointer; font-weight: 500; }
        .mode-btn.active { border-color: #3498db; background: #e8f4fd; color: #2980b9; }
        .panel { display: none; }
        .panel.active { display: block; }
        .input-group { display: flex; gap: 1rem; margin-bottom: 1.5rem; }
        textarea { flex: 1; min-height: 120px; padding: 1rem; border: 1px solid #ddd; border-radius: 8px; font-family: monospace; font-size: 14px; resize: vertical; width: 100%; }
        .btn { padding: 0.75rem 1.5rem; background: #3498db; color: white; border: none; border-radius: 8px; cursor: pointer; font-weight: 600; font-size: 1rem; }
        .btn:disabled { opacity: 0.6; cursor: not-allowed; }
        .btn:hover:not(:disabled) { background: #2980b9; }
        .loading { display: inline-block; width: 16px; height: 16px; border: 2px solid #fff; border-top-color: transparent; border-radius: 50%; animation: spin 1s linear infinite; margin-right: 8px; vertical-align: middle; }
        @keyframes spin { to { transform: rotate(360deg); } }
        .result { display: grid; grid-template-columns: 1fr 1fr; gap: 1.5rem; margin-top: 2rem; }
        .card { background: white; border-radius: 12px; padding: 1.5rem; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }
        .card h3 { margin-top: 0; color: #2c3e50; }
        .card-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem; }
        .badge { display: inline-block; padding: 0.25rem 0.75rem; border-radius: 20px; font-size: 0.85rem; font-weight: 600; }
        .badge-cached { background: #fff3cd; color: #856404; }
        .badge-live { background: #d4edda; color: #155724; }
        .output { background: #f8f9fa; border-radius: 8px; padding: 1rem; font-family: monospace; white-space: pre-wrap; max-height: 300px; overflow-y: auto; }
        .metrics { display: flex; gap: 1.5rem; margin-top: 1rem; padding-top: 1rem; border-top: 1px solid #eee; }
        .metric { text-align: center; }
        .metric-value { font-size: 1.5rem; font-weight: 700; color: #2c3e50; }
        .metric-label { font-size: 0.85rem; color: #666; }
        .verdict { padding: 1rem; border-radius: 8px; text-align: center; font-weight: 600; font-size: 1.1rem; margin-top: 1.5rem; }
        .verdict-dynamic { background: #d4edda; color: #155724; }
        .verdict-fixed { background: #f8d7da; color: #721c24; }
        .verdict-tie { background: #fff3cd; color: #856404; }
        .verdict-both_wrong { background: #f5c6cb; color: #721c24; }
        .routing-info { background: #e8f4fd; border-radius: 8px; padding: 1rem; margin-bottom: 1.5rem; }
        .routing-path { font-family: monospace; font-size: 0.85rem; background: #f8f9fa; padding: 0.75rem; border-radius: 4px; margin-top: 0.5rem; white-space: pre-wrap; }
        .task-selector { margin-bottom: 1rem; }
        select { padding: 0.5rem 1rem; border: 1px solid #ddd; border-radius: 8px; font-size: 1rem; max-width: 100%; }
        .footer { margin-top: 2rem; padding-top: 1rem; border-top: 1px solid #eee; color: #666; font-size: 0.9rem; }
        .status { padding: 0.5rem 1rem; border-radius: 8px; margin-bottom: 1rem; }
        .status-ok { background: #d4edda; color: #155724; }
        .status-warn { background: #fff3cd; color: #856404; }
    </style>
</head>
<body>
    <div class="container">
        <h1>EvoAgent ConfigRouter — Live Demo</h1>
        <p class="subtitle">Per-prompt configuration routing for instruction-following agents</p>

        <div class="status" id="status">
            <span id="status-text">Initializing...</span>
        </div>

        <div class="mode-toggle">
            <button class="mode-btn active" data-mode="benchmark">Benchmark Mode</button>
            <button class="mode-btn" data-mode="custom">Custom Prompt</button>
        </div>

        <div class="panel active" id="panel-benchmark">
            <div class="task-selector">
                <label><strong>Select a benchmark task:</strong></label>
                <select id="task-select">
                    <option value="">-- Choose a task --</option>
                </select>
            </div>
            <div class="input-group">
                <textarea id="prompt-input" placeholder="Task prompt will appear here..." readonly></textarea>
            </div>
            <button class="btn" id="run-btn" onclick="runComparison()">
                <span class="loading" id="loading-spinner" style="display:none;"></span>
                <span id="btn-text">Run Comparison</span>
            </button>
        </div>

        <div class="panel" id="panel-custom">
            <div class="input-group">
                <textarea id="custom-prompt" placeholder="Enter your own instruction..."></textarea>
            </div>
            <button class="btn" id="custom-run-btn" onclick="runCustom()">
                <span class="loading" id="custom-loading" style="display:none;"></span>
                <span id="custom-btn-text">Run</span>
            </button>
        </div>

        <div id="results" style="display:none;">
            <div class="routing-info">
                <strong>Routing Decision:</strong> <span id="routed-config">—</span>
                <span class="badge" id="fallback-badge" style="display:none;">Fallback Used</span>
                <div class="routing-path" id="decision-path">—</div>
            </div>

            <div class="result">
                <div class="card">
                    <div class="card-header">
                        <h3>Fixed Baseline</h3>
                        <span class="badge" id="fixed-badge">Loading...</span>
                    </div>
                    <div class="output" id="fixed-output">—</div>
                    <div class="metrics">
                        <div class="metric">
                            <div class="metric-value" id="fixed-score">—</div>
                            <div class="metric-label">Score</div>
                        </div>
                        <div class="metric">
                            <div class="metric-value" id="fixed-latency">—</div>
                            <div class="metric-label">Latency (ms)</div>
                        </div>
                    </div>
                </div>

                <div class="card">
                    <div class="card-header">
                        <h3>Dynamic (Routed)</h3>
                        <span class="badge" id="dynamic-badge">Loading...</span>
                    </div>
                    <div class="output" id="dynamic-output">—</div>
                    <div class="metrics">
                        <div class="metric">
                            <div class="metric-value" id="dynamic-score">—</div>
                            <div class="metric-label">Score</div>
                        </div>
                        <div class="metric">
                            <div class="metric-value" id="dynamic-latency">—</div>
                            <div class="metric-label">Latency (ms)</div>
                        </div>
                    </div>
                </div>
            </div>

            <div class="verdict" id="verdict" style="display:none;">—</div>
        </div>

        <div class="footer">
            <p>EvoAgent ConfigRouter — Per-prompt configuration routing for instruction-following agents.</p>
            <p><strong>Note:</strong> Results are cached for demo reliability. <span class="badge badge-cached">CACHED REPLAY</span> = replayed from cache; <span class="badge badge-live">LIVE</span> = fresh model call.</p>
        </div>
    </div>

    <script>
        let currentMode = 'benchmark';
        const taskMap = {};

        document.addEventListener('DOMContentLoaded', async () => {
            await checkHealth();
            await loadTasks();
        });

        async function checkHealth() {
            try {
                const res = await fetch('/api/health');
                const data = await res.json();
                const statusEl = document.getElementById('status');
                const statusText = document.getElementById('status-text');
                if (data.router_loaded) {
                    statusEl.className = 'status status-ok';
                    statusText.textContent = `Router loaded | Model: ${data.model} | ${data.config_count} configs | fallback: ${data.fallback_config_id}`;
                } else {
                    statusEl.className = 'status status-warn';
                    statusText.textContent = 'Router not loaded — check server logs';
                }
            } catch (e) {
                document.getElementById('status-text').textContent = 'Server unavailable';
            }
        }

        async function loadTasks() {
            try {
                const res = await fetch('/api/tasks');
                const data = await res.json();
                const select = document.getElementById('task-select');
                data.tasks.forEach(t => {
                    taskMap[t.id] = t.prompt;
                    const opt = document.createElement('option');
                    opt.value = t.id;
                    const label = t.prompt.length > 90 ? t.prompt.slice(0, 90) + '...' : t.prompt;
                    opt.textContent = label;
                    select.appendChild(opt);
                });
            } catch (e) {
                console.error('Failed to load tasks:', e);
            }
        }

        document.querySelectorAll('.mode-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('.mode-btn').forEach(b => b.classList.remove('active'));
                document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
                btn.classList.add('active');
                document.getElementById(`panel-${btn.dataset.mode}`).classList.add('active');
                currentMode = btn.dataset.mode;
            });
        });

        document.getElementById('task-select').addEventListener('change', (e) => {
            const prompt = taskMap[e.target.value];
            document.getElementById('prompt-input').value = prompt || '';
        });

        async function runComparison() {
            const taskId = document.getElementById('task-select').value;
            if (!taskId) return alert('Please select a task first');
            const prompt = taskMap[taskId];

            setLoading(true, 'run-btn', 'loading-spinner', 'btn-text');
            document.getElementById('results').style.display = 'none';
            try {
                const res = await fetch('/api/compare', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ task_id: taskId, prompt, mode: 'benchmark' })
                });
                const data = await res.json();
                if (data.error) { alert('Error: ' + data.error); return; }
                renderResult(data);
            } catch (e) {
                alert('Error: ' + e.message);
            } finally {
                setLoading(false, 'run-btn', 'loading-spinner', 'btn-text');
            }
        }

        async function runCustom() {
            const prompt = document.getElementById('custom-prompt').value.trim();
            if (!prompt) return alert('Please enter a prompt');

            setLoading(true, 'custom-run-btn', 'custom-loading', 'custom-btn-text');
            document.getElementById('results').style.display = 'none';
            try {
                const res = await fetch('/api/compare', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ prompt, mode: 'custom' })
                });
                const data = await res.json();
                if (data.error) { alert('Error: ' + data.error); return; }
                renderResult(data);
            } catch (e) {
                alert('Error: ' + e.message);
            } finally {
                setLoading(false, 'custom-run-btn', 'custom-loading', 'custom-btn-text');
            }
        }

        function setLoading(loading, btnId, spinnerId, textId) {
            const btn = document.getElementById(btnId);
            const spinner = document.getElementById(spinnerId);
            const text = document.getElementById(textId);
            btn.disabled = loading;
            spinner.style.display = loading ? 'inline-block' : 'none';
            text.textContent = loading ? 'Running...' : (textId === 'btn-text' ? 'Run Comparison' : 'Run');
        }

        function fmtScore(s) {
            return (s === null || s === undefined) ? '—' : Number(s).toFixed(3);
        }

        function renderResult(data) {
            const resultsDiv = document.getElementById('results');
            resultsDiv.style.display = 'block';

            document.getElementById('routed-config').textContent = data.routing.selected_config;
            document.getElementById('fallback-badge').style.display = data.routing.fallback_used ? 'inline-block' : 'none';
            document.getElementById('decision-path').textContent = JSON.stringify(data.routing.decision_path, null, 2);

            document.getElementById('fixed-badge').className = 'badge ' + (data.fixed.cached ? 'badge-cached' : 'badge-live');
            document.getElementById('fixed-badge').textContent = data.fixed.cached ? 'CACHED REPLAY' : 'LIVE';
            document.getElementById('fixed-output').textContent = data.fixed.output || (data.fixed.error || '');
            document.getElementById('fixed-score').textContent = fmtScore(data.fixed.score);
            document.getElementById('fixed-latency').textContent = data.fixed.latency_ms + ' ms';

            document.getElementById('dynamic-badge').className = 'badge ' + (data.dynamic.cached ? 'badge-cached' : 'badge-live');
            document.getElementById('dynamic-badge').textContent = data.dynamic.cached ? 'CACHED REPLAY' : 'LIVE';
            document.getElementById('dynamic-output').textContent = data.dynamic.output || (data.dynamic.error || '');
            document.getElementById('dynamic-score').textContent = fmtScore(data.dynamic.score);
            document.getElementById('dynamic-latency').textContent = data.dynamic.latency_ms + ' ms';

            const verdictEl = document.getElementById('verdict');
            if (data.verdict) {
                const labels = {
                    'dynamic': 'Dynamic Wins',
                    'fixed': 'Fixed Baseline Wins',
                    'tie': 'Tie',
                    'both_wrong': 'Both Incorrect',
                };
                verdictEl.style.display = 'block';
                verdictEl.className = 'verdict verdict-' + data.verdict;
                verdictEl.textContent = labels[data.verdict] || data.verdict;
            } else if (data.mode === 'custom') {
                verdictEl.style.display = 'block';
                verdictEl.className = 'verdict';
                verdictEl.style.background = '#e2e3e5';
                verdictEl.style.color = '#383d41';
                verdictEl.textContent = 'Custom mode: no reference answer, so no correctness verdict.';
            } else {
                verdictEl.style.display = 'none';
            }

            resultsDiv.scrollIntoView({ behavior: 'smooth' });
        }
    </script>
</body>
</html>
"""


def main() -> None:
    global _router, _router_fallback, _candidates_by_id, _router_path, _pool_path

    print("Initializing ConfigRouter live demo...")

    _set_demo_tasks()
    print(f"Loaded {len(_tasks_by_id)} benchmark tasks ({len(_demo_task_ids)} in dropdown)")

    # Prefer the demo-track refit artifacts; fall back to the evidence track.
    if DEMO_ROUTER_PATH.exists():
        _router_path, _pool_path = DEMO_ROUTER_PATH, DEMO_POOL_PATH
        print(f"Using demo-track artifacts: {DEMO_ROUTER_PATH}")
    elif ROUTER_PATH.exists():
        _router_path, _pool_path = ROUTER_PATH, POOL_PATH
        print(f"Demo artifacts not found; using evidence-track artifacts: {ROUTER_PATH}")
    else:
        print("Warning: no router artifacts found; run scripts/run_demo_refit.py first.")

    try:
        _candidates_by_id = _load_candidates()
        print(f"Loaded {len(_candidates_by_id)} candidate configs")
    except Exception as exc:  # noqa: BLE001
        print(f"Warning: could not load candidate pool: {exc}")
        _candidates_by_id = {}

    try:
        _router, _router_fallback = _load_router()
        print(f"Router loaded (fallback: {_router_fallback})")
    except Exception as exc:  # noqa: BLE001
        print(f"Warning: could not load router: {exc}")
        _router = None
        _router_fallback = ""

    if not DEMO_API_KEY:
        print("Warning: GROQ_API_KEY not set; model calls will fail until it is provided.")
    print(f"Demo server starting on http://localhost:{DEMO_PORT}")

    server = HTTPServer(("127.0.0.1", DEMO_PORT), DemoHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.shutdown()


if __name__ == "__main__":
    main()
