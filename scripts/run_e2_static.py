#!/usr/bin/env python3
"""Authorized E2 static-baseline run (batch B2) — PREPARED / NOT EXECUTED.

Executes only after an explicit in-session confirmation of the exact B2
sheet in ``docs/authorization.md`` (section 11). Local Ollama loopback
only; no cloud or paid fallback; E1 artifacts are never touched.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.benchmarks.loader import load_benchmark, validate_benchmark
from evoagent.experiments.b2_baselines import (
    E2_MAX_CALLS,
    RunPaths,
    assert_isolated_paths,
    build_e2_guardrails,
    run_e2_static,
)
from evoagent.experiments.pilot import ensure_loopback_provider

BENCHMARK_PATH = "benchmarks/research_tasks.yaml"
OUTPUT_DIR = ROOT / "results" / "final" / "e2_static"
CACHE_NAME = "e2_cache.json"
CACHE_PATH = f"results/final/e2_static/{CACHE_NAME}"

# Hard gate for the §11 E2 sheet. E2 executed once on 2026-09-27
# (COMPLETED, results/final/e2_static/result.json); the gate is closed
# again and ships closed. Flipping it is only valid together with typing
# CONFIRMATION into E2_SESSION_CONFIRMATION_RECEIVED in that same session.
B2_AUTHORIZATION_GRANTED = False

# Cleared while no authorization session is open. The historical typed
# receipt (the E2+E4 paste join) stays in USER_CONFIRMATION_RECEIVED and
# in the result.json authorization block, so closing the gate never
# destroys evidence.
E2_SESSION_CONFIRMATION_RECEIVED = ""

SHEET = {
    "experiment": "E2",
    "name": "static baseline",
    "batch": "B2",
    "provider": "local Ollama only",
    "endpoint": "http://localhost:11434/v1",
    "model": "qwen2.5:1.5b",
    "task_set": "T18",
    "benchmark_path": BENCHMARK_PATH,
    "task_count": 18,
    "seed": 42,
    "temperature_min": 0.0,
    "temperature_max": 1.0,
    "population": 1,
    "generations": 1,
    "static_genome": {
        "planning_strategy": "direct",
        "reasoning_strategy": "concise",
        "verification_strategy": "none",
        "temperature": 0.0,
    },
    "mutation": "none",
    "crossover": False,
    "diversity_recording": False,
    "diversity_preservation": False,
    "timeout_seconds": 60,
    "max_retries": 2,
    "cache": True,
    "cache_path": CACHE_PATH,
    "output": "results/final/e2_static/",
    "maximum_calls": E2_MAX_CALLS,
    "expected_calls": 19,
    "cloud_fallback": "FORBIDDEN",
    "paid_fallback": "FORBIDDEN",
    "purpose": "BASE-1 and controlled static baseline for RQ-1",
}


# Verbatim confirmation received in the authorizing session, kept next to
# the canonical §11 string so the record shows exactly what was typed.
USER_CONFIRMATION_RECEIVED = (
    "I authorize this exact E2 static-baseline run (batch B2): Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T18 full research_tasks.yaml (18 tasks); Seed: 42; Population: 1 static evaluation; Generations: 1; Static genome: planning=direct, reasoning=concise, verification=none, temperature=0.0; Mutation: none; Crossover: false; Diversity recording: false; Diversity preservation: false; Timeout: 60 seconds; Retries: 2; Cache: ON at results/final/e2_static/e2_cache.json (fresh isolated file); Output: results/final/e2_static/; Maximum calls: 21 (expected 19 = probe 1 + baseline 18); Purpose: BASE-1 and controlled static baseline for RQ-1. No cloud or paid fallback is permitted. E1 caches and results are not reused or modified I authorize this exact E4 random-search run (batch B2): Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T18 full research_tasks.yaml (18 tasks); Seed: 42; K = 12 sampled genomes (population 12 × generations 1); Selection: none; Mutation: none; Crossover: false; Diversity recording: false; Diversity preservation: false; Temperature sampling range: 0.0 to 1.0; Timeout: 60 seconds; Retries: 2; Cache: ON at results/final/e4_random_search/e4_cache.json (fresh isolated file, never E1's); Output: results/final/e4_random_search/; Maximum calls: 219 (expected 216 or 217 = probe 1 + 12×18, optionally minus one cache hit); Purpose: equal-budget random-search baseline for RQ-1, using the same evaluator, fitness calculator, task set, model, execution path, telemetry and budget semantics as E1. No cloud or paid fallback is permitted. E1 caches and results are not reused or modified."
)

CONFIRMATION_VERIFICATION = (
    ("E2: identical for the first 779/780 characters; the only "
        "difference is the terminal period dropped at the paste join "
        "between the two strings. No parameter, budget, path or "
        "prohibition differs.")
)

CONFIRMATION = (
    "I authorize this exact E2 static-baseline run (batch B2): "
    "Provider: local Ollama only; Endpoint: http://localhost:11434/v1; "
    "Model: qwen2.5:1.5b; Benchmark: T18 full research_tasks.yaml "
    "(18 tasks); Seed: 42; Population: 1 static evaluation; "
    "Generations: 1; Static genome: planning=direct, reasoning=concise, "
    "verification=none, temperature=0.0; Mutation: none; Crossover: false; "
    "Diversity recording: false; Diversity preservation: false; "
    "Timeout: 60 seconds; Retries: 2; Cache: ON at "
    "results/final/e2_static/e2_cache.json (fresh isolated file); "
    "Output: results/final/e2_static/; Maximum calls: 21 "
    "(expected 19 = probe 1 + baseline 18); Purpose: BASE-1 and "
    "controlled static baseline for RQ-1. No cloud or paid fallback is "
    "permitted. E1 caches and results are not reused or modified."
)


def main() -> int:
    if not B2_AUTHORIZATION_GRANTED:
        print("E2 B2 PREPARED / NOT EXECUTED", flush=True)
        print(
            "  Re-run only after the exact sheet in "
            "docs/authorization.md §11 is confirmed in this session.",
            flush=True,
        )
        print(f"  sheet: maximum_calls={SHEET['maximum_calls']}", flush=True)
        return 1

    if E2_SESSION_CONFIRMATION_RECEIVED.strip() != CONFIRMATION:
        raise SystemExit(
            "E2 confirmation mismatch: the exact §11 string was not "
            "received in this session."
        )

    ensure_loopback_provider(SHEET["endpoint"])

    if SHEET["cloud_fallback"] != "FORBIDDEN" or SHEET["paid_fallback"] != "FORBIDDEN":
        raise SystemExit("Cloud/paid fallback must be FORBIDDEN")

    guardrails = build_e2_guardrails(CACHE_PATH)
    if guardrails.max_calls != E2_MAX_CALLS:
        raise SystemExit(
            f"Guardrail mismatch: {guardrails.max_calls} != {E2_MAX_CALLS}"
        )

    tasks = load_benchmark(BENCHMARK_PATH)
    # Raises on any integrity violation; returns the category list.
    categories = validate_benchmark(tasks)
    if len(tasks) != SHEET["task_count"]:
        raise SystemExit(
            f"Task set is {len(tasks)} tasks, sheet requires 18"
        )

    executor = LLMExecutor.from_env(execution=guardrails)
    ensure_loopback_provider(executor.settings.base_url)
    if executor.settings.base_url != SHEET["endpoint"]:
        raise SystemExit(
            f"Endpoint mismatch: {executor.settings.base_url} != "
            f"{SHEET['endpoint']}"
        )

    paths = RunPaths.build(OUTPUT_DIR, CACHE_NAME)
    assert_isolated_paths(paths, root=ROOT)

    report = run_e2_static(
        paths=paths,
        executor=executor,
        model=SHEET["model"],
        tasks=tasks,
        sheet=SHEET,
        authorization={
            "granted": True,
            "session_date": datetime.now(timezone.utc).isoformat(),
            "confirmation_string": CONFIRMATION,
            "user_confirmation_received": USER_CONFIRMATION_RECEIVED,
            "confirmation_verification": CONFIRMATION_VERIFICATION,
            "requirement": (
                "Explicit per-session confirmation of the exact B2 sheet "
                "in docs/authorization.md §11."
            ),
        },
        benchmark_path=BENCHMARK_PATH,
        root=ROOT,
    )

    stats = report["llm_execution"]
    print("E2 COMPLETED", flush=True)
    print(f"  result: {paths.result_path}", flush=True)
    print(f"  categories: {', '.join(categories)}", flush=True)
    print(f"  fitness: {report['fitness']}", flush=True)
    print(
        f"  calls: {stats['successful_calls']} ok / "
        f"{stats['failed_calls']} failed",
        flush=True,
    )
    print(
        f"  budget: {stats['budget_used_calls']}/{stats['budget_max_calls']}",
        flush=True,
    )
    print(
        f"  cache hits/misses: {stats['cache_hits']}/{stats['cache_misses']}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
