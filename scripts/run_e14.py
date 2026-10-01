#!/usr/bin/env python3
"""Authorized E14 gene-ablation driver — EXECUTED / COMPLETED (2026-09-29).

Executes experiment E14 (batch B5): a control arm plus four frozen-gene
ablation arms over the four mutable genome dimensions, one arm at a
time, sequentially:

    control            frozen_genes = None
    freeze_planning    {"planning_strategy": "direct"}
    freeze_reasoning   {"reasoning_strategy": "concise"}
    freeze_verification {"verification_strategy": "self_check"}
    freeze_temperature {"temperature": 0.24}

All five arms share the identical E14 configuration (T6, population 4,
generations 4, seed 42, independent mutation at rate 0.2, crossover
OFF, elitism 1) and differ only in the frozen-gene treatment plus each
arm's own isolated output directory and cache path. Budgets recomputed
from source: 99 maximum / 78 expected per arm; 495 / 390 batch
(5 fresh arms).

This script ran exactly once under §20 (2026-09-29: 5/5 arms
COMPLETED, 240/495 calls, 0 failed) and the gate was reset to closed
immediately afterwards. Running it is a real-LLM execution and
requires **both**:

1. the E14 gate ``E14_AUTHORIZATION_GRANTED = True`` (closed; it was
   opened only for the authorized 2026-09-29 run), and
2. ``E14_USER_CONFIRMATION_RECEIVED`` matching the exact §20
   confirmation string in ``docs/authorization.md`` byte-for-byte
   (the same string as ``e14_ablation.E14_CONFIRMATION``).

A test harness must never reach execution: when ``PYTEST_CURRENT_TEST``
is set, the driver refuses with exit code 3 (after the gate and
confirmation checks, before any file or provider access).

Exit codes: 1 = gate closed (NOT EXECUTED), 2 = would overwrite an
existing artifact (fresh sheet required), 3 = test harness, 4 = an arm
failed mid-batch (incomplete batch; failure.json recorded, no
result.json for that arm).

Local Ollama loopback only; no cloud or paid fallback; no model pulls.
Only ``results/final/e14_ablation/`` is ever written — E1, E2, E4, E8,
E13, E0 and every protected artifact stay byte-identical.

The authorized execution of 2026-09-29 recorded its run in
docs/authorization.md §20.6 and reset ``E14_AUTHORIZATION_GRANTED`` to
``False`` with ``E14_USER_CONFIRMATION_RECEIVED`` cleared immediately
afterwards (run + reset chained in one command). That sheet
authorized exactly one batch execution and is now spent: any further
run needs a fresh sheet and a fresh in-session confirmation.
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
from evoagent.experiments.e14_ablation import (
    E14_ARMS,
    E14_AUTHORIZATION_BATCH,
    E14_BATCH,
    E14_CONFIRMATION,
    E14_EXPECTED_CALLS_TOTAL,
    E14_MAX_CALLS_TOTAL,
    E14_OUTPUT_ROOT,
    E14_SHEET_SECTION,
    E14Error,
    e14_assert_isolation,
    e14_assert_no_overwrite,
    e14_assert_only_field_divergence,
    e14_budget_summary,
    e14_executor_guardrails,
    e14_frozen_values_evidence,
    e14_run_paths,
    e14_sheet,
    load_e14_tasks,
    run_e14_arm,
)
from evoagent.experiments.pilot import ensure_loopback_provider

# Hard gate for the E14 batch. Flipping this is only valid together
# with an explicit in-session confirmation of the exact §20 string in
# docs/authorization.md (3011 chars, sha256 c9247ddd6b2b2947…).
#
# AUTHORIZED + EXECUTED 2026-09-29: the exact §20 string was typed in
# this executing session and verified byte-exact against
# e14_ablation.E14_CONFIRMATION (3011 chars, sha256 c9247ddd…), and it
# is on file in docs/authorization.md §20. The gate is reset to False
# immediately after the batch finishes (recorded in §20.6); any future
# run needs a fresh in-session confirmation of a sheet that exists
# then.
E14_AUTHORIZATION_GRANTED = False

# Verbatim confirmation received in the authorizing session (typed
# 2026-09-29, byte-exact with E14_CONFIRMATION); cleared again when
# the gate is reset after execution.
E14_USER_CONFIRMATION_RECEIVED = ""


def _refuse(message: str, code: int = 1) -> int:
    print(f"e14_ablation: NOT EXECUTED by this invocation — {message}",
          flush=True)
    return code


def main() -> int:
    # --- 1. authorization gate (nothing else runs without it) -----------
    if not E14_AUTHORIZATION_GRANTED:
        return _refuse(
            "gate E14_AUTHORIZATION_GRANTED is False (the "
            f"{E14_SHEET_SECTION} batch ran once on 2026-09-29 and that "
            "sheet is spent; a fresh sheet and a fresh in-session "
            "confirmation are required for any further run."
        )

    if E14_USER_CONFIRMATION_RECEIVED.strip() != E14_CONFIRMATION:
        raise SystemExit(
            "e14_ablation confirmation mismatch: the exact §20 string "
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
        e14_assert_no_overwrite(ROOT)
    except E14Error as exc:
        return _refuse(
            f"refusing to overwrite an existing artifact: {exc}. An "
            "incomplete or completed batch is never resumed under the "
            "same sheet — a fresh sheet is required.",
            code=2,
        )

    # --- 4. the exact §20 string must be on file --------------------------
    docs_path = ROOT / "docs" / "authorization.md"
    if not docs_path.exists():
        raise SystemExit("docs/authorization.md missing")
    docs = docs_path.read_text(encoding="utf-8")
    if E14_CONFIRMATION not in docs or "## 20." not in docs:
        raise SystemExit(
            f"{E14_SHEET_SECTION} with the exact confirmation string is "
            "missing from docs/authorization.md — refusing."
        )

    # --- 5. application-level validation (no provider generation) ---------
    batch_sheet = e14_sheet()
    ensure_loopback_provider(batch_sheet["endpoint"])
    if batch_sheet["endpoint"] != ENDPOINT:
        raise SystemExit(
            f"Endpoint mismatch: {batch_sheet['endpoint']} != {ENDPOINT}"
        )
    if batch_sheet["model"] != MODEL:
        raise SystemExit(f"Model mismatch: {batch_sheet['model']} != {MODEL}")
    if batch_sheet["cloud_fallback"] != CLOUD_FALLBACK or (
        batch_sheet["paid_fallback"] != PAID_FALLBACK
    ):
        raise SystemExit("Cloud/paid fallback must be FORBIDDEN")

    budget = e14_budget_summary()
    if batch_sheet["maximum_calls"] != E14_MAX_CALLS_TOTAL:
        raise SystemExit(
            f"Batch ceiling {batch_sheet['maximum_calls']} != "
            f"{E14_MAX_CALLS_TOTAL}"
        )
    if batch_sheet["expected_calls"] != E14_EXPECTED_CALLS_TOTAL:
        raise SystemExit(
            f"Batch expected {batch_sheet['expected_calls']} != "
            f"{E14_EXPECTED_CALLS_TOTAL}"
        )
    if budget["batch_maximum_calls"] != E14_MAX_CALLS_TOTAL:
        raise SystemExit("Budget summary mismatch")
    if budget["batch_expected_calls"] != E14_EXPECTED_CALLS_TOTAL:
        raise SystemExit("Budget summary mismatch (expected)")

    tasks = load_e14_tasks()
    if len(tasks) != batch_sheet["task_count"]:
        raise SystemExit("Task set is not exactly T6")

    # Offline design verification (fail closed before any provider call).
    e14_assert_isolation(ROOT)
    e14_assert_only_field_divergence()
    evidence = e14_frozen_values_evidence(ROOT)

    base_authorization = {
        "granted": True,
        "session_date": datetime.now(timezone.utc).isoformat(),
        "confirmation_string": E14_CONFIRMATION,
        "user_confirmation_received": E14_USER_CONFIRMATION_RECEIVED,
        "requirement": (
            "Explicit per-session confirmation of the exact E14 "
            f"gene-ablation sheet in {E14_SHEET_SECTION}."
        ),
        "sheet": E14_SHEET_SECTION,
        "batch": E14_AUTHORIZATION_BATCH,
        "experiment": E14_BATCH,
        "batch_ceiling": E14_MAX_CALLS_TOTAL,
        "batch_expected": E14_EXPECTED_CALLS_TOTAL,
        "frozen_values_evidence": evidence["evidence_status"],
    }

    completed: list[str] = []
    total_used = 0

    # --- 6. sequential execution: control first, then the ablations -------
    for arm in E14_ARMS:
        paths = e14_run_paths(ROOT, arm)
        # Absolute, arm-isolated cache path (never CWD-dependent).
        guardrails = e14_executor_guardrails(arm, paths)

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

        authorization = dict(base_authorization)
        authorization["arm_id"] = arm.arm_id
        authorization["frozen_genes"] = (
            dict(arm.frozen_genes) if arm.frozen_genes else None
        )

        try:
            report = run_e14_arm(
                arm=arm,
                paths=paths,
                executor=executor,
                tasks=tasks,
                authorization=authorization,
                root=ROOT,
            )
        except Exception as exc:
            print(
                f"{arm.arm_id}: FAILED — {type(exc).__name__}: {exc}",
                file=sys.stderr,
                flush=True,
            )
            print(
                f"  incomplete record: {paths.failure_path} "
                "(result.json was not written)",
                flush=True,
            )
            print(
                "e14_ablation: BATCH INCOMPLETE — "
                f"completed arms: {', '.join(completed) or 'none'}; "
                f"failed arm: {arm.arm_id}; arms not run: "
                f"{', '.join(a.arm_id for a in E14_ARMS if a.arm_id not in completed and a.arm_id != arm.arm_id) or 'none'}. "
                "This sheet never resumes an incomplete batch; a fresh "
                f"{E14_SHEET_SECTION}-style sheet is required for any "
                "further execution.",
                flush=True,
            )
            return 4

        stats = report["llm_execution"]
        total_used += stats["budget_used_calls"]
        completed.append(arm.arm_id)
        print(f"{arm.arm_id} COMPLETED", flush=True)
        print(f"  result: {paths.result_path}", flush=True)
        print(
            f"  frozen_genes: "
            f"{report['configuration'].get('frozen_genes')}",
            flush=True,
        )
        print(
            f"  fitness: best={report['fitness']['best']} "
            f"final_gen_best={report['fitness']['final_generation_best']} "
            f"final_gen_mean={report['fitness']['final_generation_mean']}",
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

    # --- 7. batch summary --------------------------------------------------
    print("e14_ablation BATCH COMPLETED (5/5 arms)", flush=True)
    print(f"  output root: {ROOT / E14_OUTPUT_ROOT}", flush=True)
    print(
        f"  provider calls: {total_used} used of "
        f"{E14_MAX_CALLS_TOTAL} authorized (expected "
        f"{E14_EXPECTED_CALLS_TOTAL})",
        flush=True,
    )
    print(
        "  NOTE: results are descriptive only (single seed 42, no "
        "significance); no gene may be called important/best/worst "
        "until the analysis after execution.",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
