#!/usr/bin/env python3
"""Authorized E4 random-search baseline run (batch B2).

Two modes, both gated:

* **attempt 1** — authorized by the batch B2 sheet (``docs/authorization.md``
  §11), gate ``B2_AUTHORIZATION_GRANTED``.
* **resume (attempt 2)** — only after a failed attempt 1, and only with its
  own explicit in-session confirmation of the §12 resume sheet, gate
  ``E4_RESUME_AUTHORIZATION_GRANTED``. Prior usage is read from
  ``failure.json`` and pre-charged so the original 219-call ceiling is
  never reset.

Local Ollama loopback only; no cloud or paid fallback; E1 artifacts are
never touched and its caches are never reused.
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
    E4_MAX_CALLS,
    E4_RANDOM_SEARCH_K,
    RunPaths,
    assert_isolated_paths,
    build_e4_guardrails,
    load_prior_attempt,
    run_e4_random_search,
)
from evoagent.experiments.pilot import ensure_loopback_provider

BENCHMARK_PATH = "benchmarks/research_tasks.yaml"
OUTPUT_DIR = ROOT / "results" / "final" / "e4_random_search"
CACHE_NAME = "e4_cache.json"
CACHE_PATH = f"results/final/e4_random_search/{CACHE_NAME}"

# Hard gate for attempt 1 (§11 sheet). E4 executed once on 2026-09-27
# (COMPLETED, results/final/e4_random_search/result.json); the gate is
# closed again and ships closed. Flipping it is only valid together with
# typing CONFIRMATION into E4_SESSION_CONFIRMATION_RECEIVED in that same
# session.
B2_AUTHORIZATION_GRANTED = False

# Hard gate for the resume (attempt 2, §12 sheet). Separate from attempt
# 1: a resume consumes the original budget and therefore needs its own
# in-session confirmation. Also closed; ships closed.
E4_RESUME_AUTHORIZATION_GRANTED = False

# Cleared while no authorization session is open. The historical typed
# receipt (the E2+E4 paste join) stays in USER_CONFIRMATION_RECEIVED and
# USER_RESUME_CONFIRMATION_RECEIVED, so closing the gates never destroys
# evidence.
E4_SESSION_CONFIRMATION_RECEIVED = ""

E4_RESUME_SESSION_CONFIRMATION_RECEIVED = ""

SHEET = {
    "experiment": "E4",
    "name": "random search",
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
    "k": E4_RANDOM_SEARCH_K,
    "population": E4_RANDOM_SEARCH_K,
    "generations": 1,
    "selection": "none",
    "mutation": "none",
    "crossover": False,
    "diversity_recording": False,
    "diversity_preservation": False,
    "timeout_seconds": 60,
    "max_retries": 2,
    "cache": True,
    "cache_path": CACHE_PATH,
    "output": "results/final/e4_random_search/",
    "maximum_calls": E4_MAX_CALLS,
    "expected_calls": 216,
    "expected_calls_note": (
        "probe 1 + K(12) x 18 = 217 evaluations, minus 1 cache hit "
        "because the probe key equals the first sampled genome's "
        "first task; either 216 or 217 is inside the 219 ceiling"
    ),
    "cloud_fallback": "FORBIDDEN",
    "paid_fallback": "FORBIDDEN",
    "purpose": "equal-budget random-search baseline for RQ-1",
    "shared_with_e1": (
        "same evaluator, fitness calculator, task set, model, execution "
        "path, telemetry and budget semantics"
    ),
    "separate_cache": True,
}


# Verbatim confirmation received in the authorizing session, kept next to
# the canonical §11 string so the record shows exactly what was typed.
USER_CONFIRMATION_RECEIVED = (
    "I authorize this exact E2 static-baseline run (batch B2): Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T18 full research_tasks.yaml (18 tasks); Seed: 42; Population: 1 static evaluation; Generations: 1; Static genome: planning=direct, reasoning=concise, verification=none, temperature=0.0; Mutation: none; Crossover: false; Diversity recording: false; Diversity preservation: false; Timeout: 60 seconds; Retries: 2; Cache: ON at results/final/e2_static/e2_cache.json (fresh isolated file); Output: results/final/e2_static/; Maximum calls: 21 (expected 19 = probe 1 + baseline 18); Purpose: BASE-1 and controlled static baseline for RQ-1. No cloud or paid fallback is permitted. E1 caches and results are not reused or modified I authorize this exact E4 random-search run (batch B2): Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T18 full research_tasks.yaml (18 tasks); Seed: 42; K = 12 sampled genomes (population 12 × generations 1); Selection: none; Mutation: none; Crossover: false; Diversity recording: false; Diversity preservation: false; Temperature sampling range: 0.0 to 1.0; Timeout: 60 seconds; Retries: 2; Cache: ON at results/final/e4_random_search/e4_cache.json (fresh isolated file, never E1's); Output: results/final/e4_random_search/; Maximum calls: 219 (expected 216 or 217 = probe 1 + 12×18, optionally minus one cache hit); Purpose: equal-budget random-search baseline for RQ-1, using the same evaluator, fitness calculator, task set, model, execution path, telemetry and budget semantics as E1. No cloud or paid fallback is permitted. E1 caches and results are not reused or modified."
)

CONFIRMATION_VERIFICATION = (
    ("E4: exact match, all 931 characters.")
)

CONFIRMATION = (
    "I authorize this exact E4 random-search run (batch B2): "
    "Provider: local Ollama only; Endpoint: http://localhost:11434/v1; "
    "Model: qwen2.5:1.5b; Benchmark: T18 full research_tasks.yaml "
    "(18 tasks); Seed: 42; K = 12 sampled genomes (population 12 × "
    "generations 1); Selection: none; Mutation: none; Crossover: false; "
    "Diversity recording: false; Diversity preservation: false; "
    "Temperature sampling range: 0.0 to 1.0; Timeout: 60 seconds; "
    "Retries: 2; Cache: ON at results/final/e4_random_search/e4_cache.json "
    "(fresh isolated file, never E1's); Output: "
    "results/final/e4_random_search/; Maximum calls: 219 "
    "(expected 216 or 217 = probe 1 + 12×18, optionally minus one "
    "cache hit); Purpose: equal-budget "
    "random-search baseline for RQ-1, using the same evaluator, fitness "
    "calculator, task set, model, execution path, telemetry and budget "
    "semantics as E1. No cloud or paid fallback is permitted. E1 caches "
    "and results are not reused or modified."
)


# ---------------------------------------------------------------------------
# Resume (attempt 2) authorization — docs/authorization.md §12.
# ---------------------------------------------------------------------------

RESUME_CONFIRMATION = (
    "I authorize this E4 resume (attempt 2, batch B2): the first "
    "authorized attempt failed on one non-retryable provider timeout after "
    "215 successful / 1 failed calls and 216/219 used, recorded honestly "
    "in results/final/e4_random_search/failure.json with no result.json. I "
    "authorize resuming under the ORIGINAL ceiling: Provider: local Ollama "
    "only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; "
    "Benchmark: T18 (18 tasks); Seed: 42; K = 12 sampled genomes "
    "(population 12 × generations 1); Selection: none; Mutation: none; "
    "Crossover: false; Temperature sampling range: 0.0 to 1.0; Timeout: "
    "60 seconds; Retries: 2; Cache: ON at "
    "results/final/e4_random_search/e4_cache.json (215 preserved entries "
    "reused); Output: results/final/e4_random_search/; Prior usage "
    "pre-charged from failure.json: 216 of 219 (215 successful + 1 "
    "failed), 3 remaining, combined B2 usage stays within 240; "
    "config.json and failure.json from attempt 1 are preserved unchanged. "
    "Expected new provider calls: 1 (only the missing cache key), total "
    "217/219. No cloud or paid fallback is permitted. E1 caches and "
    "results are not reused or modified."
)

# Verbatim confirmation received in the authorizing session.
USER_RESUME_CONFIRMATION_RECEIVED = (
    "I authorize this E4 resume (attempt 2, batch B2): the first "
    "authorized attempt failed on one non-retryable provider timeout after "
    "215 successful / 1 failed calls and 216/219 used, recorded honestly "
    "in results/final/e4_random_search/failure.json with no result.json. I "
    "authorize resuming under the ORIGINAL ceiling: Provider: local Ollama "
    "only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; "
    "Benchmark: T18 (18 tasks); Seed: 42; K = 12 sampled genomes "
    "(population 12 × generations 1); Selection: none; Mutation: none; "
    "Crossover: false; Temperature sampling range: 0.0 to 1.0; Timeout: "
    "60 seconds; Retries: 2; Cache: ON at "
    "results/final/e4_random_search/e4_cache.json (215 preserved entries "
    "reused); Output: results/final/e4_random_search/; Prior usage "
    "pre-charged from failure.json: 216 of 219 (215 successful + 1 "
    "failed), 3 remaining, combined B2 usage stays within 240; "
    "config.json and failure.json from attempt 1 are preserved unchanged. "
    "Expected new provider calls: 1 (only the missing cache key), total "
    "217/219. No cloud or paid fallback is permitted. E1 caches and "
    "results are not reused or modified."
)

RESUME_CONFIRMATION_VERIFICATION = (
    "Exact match: 1116/1116 characters after stripping trailing "
    "whitespace; no parameter, budget, path or prohibition differed."
)


def main() -> int:
    if not B2_AUTHORIZATION_GRANTED:
        print("E4 B2 PREPARED / NOT EXECUTED", flush=True)
        print(
            "  Re-run only after the exact sheet in "
            "docs/authorization.md §11 is confirmed in this session.",
            flush=True,
        )
        print(f"  sheet: maximum_calls={SHEET['maximum_calls']}", flush=True)
        return 1

    if E4_SESSION_CONFIRMATION_RECEIVED.strip() != CONFIRMATION:
        raise SystemExit(
            "E4 confirmation mismatch: the exact §11 string was not "
            "received in this session."
        )

    ensure_loopback_provider(SHEET["endpoint"])

    if SHEET["cloud_fallback"] != "FORBIDDEN" or SHEET["paid_fallback"] != "FORBIDDEN":
        raise SystemExit("Cloud/paid fallback must be FORBIDDEN")

    guardrails = build_e4_guardrails(CACHE_PATH, k=SHEET["k"])
    if guardrails.max_calls != E4_MAX_CALLS:
        raise SystemExit(
            f"Guardrail mismatch: {guardrails.max_calls} != {E4_MAX_CALLS}"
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

    if paths.result_path.exists():
        raise SystemExit(
            f"{paths.result_path} already exists; refusing to overwrite a "
            "completed result."
        )

    resume_authorization = None
    if paths.failure_path.exists():
        # Attempt 1 failed: only an explicitly authorized resume may run,
        # and only with the prior counters pre-charged from disk.
        if not E4_RESUME_AUTHORIZATION_GRANTED:
            print("E4 RESUME NEEDED / NOT AUTHORIZED", flush=True)
            print(
                "  Attempt 1 failed; failure.json and config.json are "
                "preserved and no result.json exists.",
                flush=True,
            )
            print(
                "  Re-run only after the exact resume sheet in "
                "docs/authorization.md §12 is confirmed in this session.",
                flush=True,
            )
            return 1

        if E4_RESUME_SESSION_CONFIRMATION_RECEIVED.strip() != RESUME_CONFIRMATION:
            raise SystemExit(
                "E4 resume confirmation mismatch: the exact §12 string "
                "was not received in this session."
            )

        if USER_RESUME_CONFIRMATION_RECEIVED.strip() != RESUME_CONFIRMATION:
            raise SystemExit(
                "Resume confirmation mismatch: the exact §12 string was "
                "not received in this session."
            )

        resume_authorization = {
            "granted": True,
            "session_date": datetime.now(timezone.utc).isoformat(),
            "confirmation_string": RESUME_CONFIRMATION,
            "user_confirmation_received": USER_RESUME_CONFIRMATION_RECEIVED,
            "confirmation_verification": RESUME_CONFIRMATION_VERIFICATION,
            "requirement": (
                "Explicit per-session confirmation of the exact E4 resume "
                "sheet in docs/authorization.md §12."
            ),
            "prior_attempt": "results/final/e4_random_search/failure.json",
            "budget_never_reset": True,
        }

        prior = load_prior_attempt(
            paths, experiment="E4", expected_max=E4_MAX_CALLS
        )
        print(
            f"E4 RESUME authorized: prior {prior.successful_calls} ok / "
            f"{prior.failed_calls} failed / {prior.budget_used_calls} of "
            f"{prior.budget_max_calls} used, {prior.budget_remaining} left",
            flush=True,
        )
        print(
            f"  preserved cache entries: {prior.cache_entries}; expected "
            "new provider calls: 1 (only the missing key)",
            flush=True,
        )

    report = run_e4_random_search(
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
        k=SHEET["k"],
        resume_authorization=resume_authorization,
    )

    stats = report["llm_execution"]
    print("E4 COMPLETED", flush=True)
    print(f"  result: {paths.result_path}", flush=True)
    print(f"  categories: {', '.join(categories)}", flush=True)
    print(
        f"  fitness: best={report['fitness']['best']} "
        f"mean={report['fitness']['mean']}",
        flush=True,
    )
    print(
        f"  calls: {stats['successful_calls']} ok / "
        f"{stats['failed_calls']} failed "
        f"(history {stats.get('historical_failed_calls', 0)} failed)",
        flush=True,
    )
    print(
        f"  budget: {stats['budget_used_calls']}/{stats['budget_max_calls']}"
        f" ({stats.get('prior_budget_used_calls', 0)} pre-charged)",
        flush=True,
    )
    print(
        f"  cache hits/misses: {stats['cache_hits']}/{stats['cache_misses']}"
        " (this attempt)",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
