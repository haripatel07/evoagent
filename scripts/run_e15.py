#!/usr/bin/env python3
"""E15 10-generation driver — EXECUTED / COMPLETED (2026-09-29).

Executes experiment E15 (batch B5): one single T6 run at population 4,
generations 10, seed 42 — the pre-registered ``docs/experiment.md``
matrix row executed as written (independent mutation at rate 0.2,
crossover OFF, elitism 1, diversity recording ON, lineage recording ON,
cache ON with one isolated cache file). Budgets recomputed from source:
**243 maximum / 186 expected** provider calls (the matrix estimate
"~187 / ~243" reconciles as ceiling-exact with the probe counted
separately by the matrix line).

This script ran exactly once under §21 (2026-09-29: 10 generations
COMPLETED, 84/243 calls, 0 failed) and the gate was reset to closed
immediately afterwards. Running it is a real-LLM execution and
requires **both**:

1. the E15 gate ``E15_AUTHORIZATION_GRANTED = True`` (closed; it was
   opened only for the authorized 2026-09-29 run), and
2. ``E15_USER_CONFIRMATION_RECEIVED`` matching the exact §21
   confirmation string in ``docs/authorization.md`` byte-for-byte
   (the same string as ``e15_ten_gen.E15_CONFIRMATION``, 3110 chars,
   sha256 ``087a7e022a9b1d20…``).

A test harness must never reach execution: when ``PYTEST_CURRENT_TEST``
is set, the driver refuses with exit code 3 (after the gate and
confirmation checks, before any file or provider access).

Exit codes: 1 = gate closed (NOT EXECUTED), 2 = would overwrite an
existing artifact (fresh sheet required), 3 = test harness, 4 = the run
failed (incomplete; failure.json recorded, no result.json).

Local Ollama loopback only; no cloud or paid fallback; no model pulls.
Only ``results/final/e15_ten_gen/`` is ever written — E0, E1, E2, E4,
E5–E14 and every protected artifact stay byte-identical.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.experiments.b3_batch import (
    CLOUD_FALLBACK,
    ENDPOINT,
    MODEL,
    PAID_FALLBACK,
)
from evoagent.experiments.e15_ten_gen import (
    E15_ARM,
    E15_AUTHORIZATION_BATCH,
    E15_BATCH,
    E15_CONFIRMATION,
    E15_EXPECTED_CALLS,
    E15_MAX_CALLS,
    E15_OUTPUT_ROOT,
    E15_SHEET_SECTION,
    E15Error,
    e15_assert_isolation,
    e15_assert_no_overwrite,
    e15_budget_summary,
    e15_executor_guardrails,
    e15_run_paths,
    e15_sheet,
    load_e15_tasks,
    run_e15,
)
from evoagent.experiments.pilot import ensure_loopback_provider

# Hard gate for E15. Flipping this is only valid together with an
# explicit in-session confirmation of the exact §21 string in
# docs/authorization.md (3110 chars, sha256 087a7e022a9b1d20…).
#
# AUTHORIZED + EXECUTED 2026-09-29: the exact §21 string was typed in
# this executing session and verified byte-exact against
# e15_ten_gen.E15_CONFIRMATION (3110 chars, sha256 087a7e02…), and it
# is on file in docs/authorization.md §21. The gate is reset to False
# immediately after the run finishes (recorded in §21.7); any future
# run needs a fresh in-session confirmation of a sheet that exists
# then.
E15_AUTHORIZATION_GRANTED = False

# Verbatim confirmation received in the authorizing session (typed
# 2026-09-29, byte-exact with E15_CONFIRMATION); cleared again when
# the gate is reset after execution.
E15_USER_CONFIRMATION_RECEIVED = ""


def _refuse(message: str, code: int = 1) -> int:
    print(f"e15_ten_gen: NOT EXECUTED by this invocation — {message}",
          flush=True)
    return code


def main() -> int:
    # --- 1. authorization gate (nothing else runs without it) -----------
    if not E15_AUTHORIZATION_GRANTED:
        return _refuse(
            "gate E15_AUTHORIZATION_GRANTED is False (the "
            f"{E15_SHEET_SECTION} run happened once on 2026-09-29 and "
            "that sheet is spent; a fresh sheet and a fresh in-session "
            "confirmation are required for any further run)"
        )

    if E15_USER_CONFIRMATION_RECEIVED.strip() != E15_CONFIRMATION:
        raise SystemExit(
            "e15_ten_gen confirmation mismatch: the exact §21 string "
            "was not received in this session."
        )

    # --- 2. test harnesses must never reach execution --------------------
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return _refuse(
            "PYTEST_CURRENT_TEST is set; production drivers refuse to "
            "execute under a test harness.",
            code=3,
        )

    # --- 3. freshness: refuse before touching anything --------------------
    try:
        e15_assert_no_overwrite(ROOT)
    except E15Error as exc:
        return _refuse(
            f"refusing to overwrite an existing artifact: {exc}. An "
            "incomplete or completed run is never resumed under the "
            "same sheet — a fresh sheet is required.",
            code=2,
        )

    # --- 4. the exact §21 string must be on file --------------------------
    docs_path = ROOT / "docs" / "authorization.md"
    if not docs_path.exists():
        raise SystemExit("docs/authorization.md missing")
    docs = docs_path.read_text(encoding="utf-8")
    if E15_CONFIRMATION not in docs or "## 21." not in docs:
        raise SystemExit(
            f"{E15_SHEET_SECTION} with the exact confirmation string is "
            "missing from docs/authorization.md — refusing."
        )

    # --- 5. application-level validation (no provider generation) ---------
    sheet = e15_sheet()
    ensure_loopback_provider(sheet["endpoint"])
    if sheet["endpoint"] != ENDPOINT:
        raise SystemExit(
            f"Endpoint mismatch: {sheet['endpoint']} != {ENDPOINT}"
        )
    if sheet["model"] != MODEL:
        raise SystemExit(f"Model mismatch: {sheet['model']} != {MODEL}")
    if sheet["cloud_fallback"] != CLOUD_FALLBACK or (
        sheet["paid_fallback"] != PAID_FALLBACK
    ):
        raise SystemExit("Cloud/paid fallback must be FORBIDDEN")

    budget = e15_budget_summary()
    if sheet["maximum_calls"] != E15_MAX_CALLS:
        raise SystemExit(
            f"Ceiling {sheet['maximum_calls']} != {E15_MAX_CALLS}"
        )
    if sheet["expected_calls"] != E15_EXPECTED_CALLS:
        raise SystemExit(
            f"Expected {sheet['expected_calls']} != {E15_EXPECTED_CALLS}"
        )
    if budget["maximum_calls"] != E15_MAX_CALLS:
        raise SystemExit("Budget summary mismatch")
    if budget["expected_calls"] != E15_EXPECTED_CALLS:
        raise SystemExit("Budget summary mismatch (expected)")

    tasks = load_e15_tasks()
    if len(tasks) != sheet["task_count"]:
        raise SystemExit("Task set is not exactly T6")

    # Offline design verification (fail closed before any provider call).
    e15_assert_isolation(ROOT)

    authorization = {
        "granted": True,
        "session_date": datetime.now(timezone.utc).isoformat(),
        "confirmation_string": E15_CONFIRMATION,
        "user_confirmation_received": E15_USER_CONFIRMATION_RECEIVED,
        "requirement": (
            "Explicit per-session confirmation of the exact E15 "
            f"10-generation sheet in {E15_SHEET_SECTION}."
        ),
        "sheet": E15_SHEET_SECTION,
        "batch": E15_AUTHORIZATION_BATCH,
        "experiment": E15_BATCH,
        "batch_ceiling": E15_MAX_CALLS,
        "batch_expected": E15_EXPECTED_CALLS,
    }

    paths = e15_run_paths(ROOT)
    guardrails = e15_executor_guardrails(paths)

    executor = LLMExecutor.from_env(execution=guardrails)
    ensure_loopback_provider(executor.settings.base_url)
    if executor.settings.base_url != ENDPOINT:
        raise SystemExit(
            f"Executor endpoint mismatch: {executor.settings.base_url}"
        )
    env_model = os.environ.get("EVOAGENT_LLM_MODEL")
    if env_model and env_model != MODEL:
        raise SystemExit(
            f"EVOAGENT_LLM_MODEL={env_model!r} != sheet model {MODEL!r}"
        )

    # --- 6. single-run execution -------------------------------------------
    try:
        report = run_e15(
            paths=paths,
            executor=executor,
            tasks=tasks,
            authorization=authorization,
            root=ROOT,
        )
    except Exception as exc:
        print(
            f"{E15_ARM.arm_id}: FAILED — {type(exc).__name__}: {exc}",
            file=sys.stderr,
            flush=True,
        )
        print(
            f"  incomplete record: {paths.failure_path} "
            "(result.json was not written)",
            flush=True,
        )
        print(
            "e15_ten_gen: RUN INCOMPLETE — this sheet never resumes an "
            f"incomplete run; a fresh {E15_SHEET_SECTION}-style sheet "
            "is required for any further execution.",
            flush=True,
        )
        return 4

    stats = report["llm_execution"]
    print(f"{E15_ARM.arm_id} COMPLETED", flush=True)
    print(f"  result: {paths.result_path}", flush=True)
    print(
        f"  fitness: best={report['fitness']['best']} "
        f"final_gen_best={report['fitness']['final_generation_best']} "
        f"final_gen_mean={report['fitness']['final_generation_mean']}",
        flush=True,
    )
    print(
        f"  generations: {len(report['fitness_progression'])} recorded",
        flush=True,
    )
    print(
        f"  calls: {stats['successful_calls']} ok / "
        f"{stats['failed_calls']} failed; budget "
        f"{stats['budget_used_calls']}/{stats['budget_max_calls']}; "
        f"cache {stats.get('cache_hits', 0)} hits / "
        f"{stats.get('cache_misses', 0)} misses",
        flush=True,
    )
    print("e15_ten_gen RUN COMPLETED (1/1)", flush=True)
    print(f"  output root: {ROOT / E15_OUTPUT_ROOT}", flush=True)
    print(
        f"  provider calls: {stats['budget_used_calls']} used of "
        f"{E15_MAX_CALLS} authorized (expected {E15_EXPECTED_CALLS})",
        flush=True,
    )
    print(
        "  NOTE: descriptive only (single run, seed 42, no "
        "significance); no convergence, superiority, efficiency or "
        "generalization claim without the post-execution analysis.",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
