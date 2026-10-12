#!/usr/bin/env python3
"""E16 cross-model driver — EXECUTED 2026-10-06, BATCH INCOMPLETE (§25).

Executes experiment E16 (batch B6): the identical experiment on two
local models, two fresh arms run one at a time, sequentially:

    qwen1_5b    qwen2.5:1.5b    (primary; the model of E0–E15)
    llama3_2    llama3.2:latest (the design's documented alternative)

Both arms share the identical E16 configuration (T6, population 4,
generations 4, seed 42, independent mutation at rate 0.2, crossover OFF,
elitism 1) and differ only in the model plus each arm's own isolated
output directory and cache path. Budgets recomputed from source: 99
maximum / 78 expected per arm; 198 / 156 batch (2 fresh arms).

Status: §24 SPENT / BATCH INCOMPLETE. The exact §24 string was
confirmed in-session and this script executed the batch on 2026-10-06:
``qwen1_5b`` COMPLETED, ``llama3_2`` INCOMPLETE (3 non-retryable 60 s
``TimeoutError`` calls), exit code 4. The gate below is closed again and
this sheet never resumes an incomplete batch — any further execution
requires the fresh §25 recovery sheet
(``scripts/run_e16_llama3_recovery.py``).

This script now requires **both**:

1. the E16 gate ``E16_AUTHORIZATION_GRANTED = False`` (closed), and
2. ``E16_USER_CONFIRMATION_RECEIVED`` matching the exact §24
   confirmation string in ``docs/authorization.md`` byte-for-byte
   (the same string as ``e16_crossmodel.E16_CONFIRMATION``, 2597 chars,
   sha256 ``8c6ecc3ef53a3367…``).

A test harness must never reach execution: when ``PYTEST_CURRENT_TEST``
is set, the driver refuses with exit code 3 (after the gate and
confirmation checks, before any file or provider access).

Exit codes: 1 = gate closed (NOT EXECUTED), 2 = would overwrite an
existing artifact (fresh sheet required), 3 = test harness, 4 = an arm
failed mid-batch (incomplete batch; failure.json recorded, no
result.json for that arm).

Local Ollama loopback only; no cloud or paid fallback; no model pulls.
Only ``results/final/e16_crossmodel/`` is ever written — E0, E1, E2, E4,
E8, E12, E13, E14, E15 and every protected artifact stay byte-identical.

``EVOAGENT_LLM_MODEL`` must be unset for this two-model batch; if it is
set it must equal the model of the arm about to run, otherwise the
driver refuses (never silently substitutes a model).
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
    PAID_FALLBACK,
)
from evoagent.experiments.e16_crossmodel import (
    E16_ARMS,
    E16_AUTHORIZATION_BATCH,
    E16_BATCH,
    E16_CONFIRMATION,
    E16_EXPECTED_CALLS_TOTAL,
    E16_MAX_CALLS_TOTAL,
    E16_MODELS,
    E16_OUTPUT_ROOT,
    E16_SHEET_SECTION,
    E16Error,
    e16_assert_isolation,
    e16_assert_no_overwrite,
    e16_assert_only_model_divergence,
    e16_budget_summary,
    e16_executor_guardrails,
    e16_run_paths,
    e16_sheet,
    load_e16_tasks,
    run_e16_arm,
)
from evoagent.experiments.pilot import ensure_loopback_provider

# Hard gate for the E16 batch. Flipping this is only valid together with
# an explicit in-session confirmation of the exact §24 string in
# docs/authorization.md (2597 chars, sha256 8c6ecc3ef53a3367…).
#
# §24 IS SPENT: that exact string was confirmed in-session and the batch
# was executed on 2026-10-06. Arm qwen1_5b COMPLETED; arm llama3_2 was
# INCOMPLETE (3 non-retryable 60 s timeouts) and the run exited 4. This
# sheet never resumes an incomplete batch: the gate is closed again and
# stays False. Any further execution needs a fresh sheet (§25) confirmed
# verbatim in the session that executes it — see
# scripts/run_e16_llama3_recovery.py.
E16_AUTHORIZATION_GRANTED = False

# Verbatim §24 confirmation received in the executing session; cleared
# when that session ended. The closed gate plus this empty slot are the
# two independent refusals.
E16_USER_CONFIRMATION_RECEIVED = ""


def _refuse(message: str, code: int = 1) -> int:
    print(f"e16_crossmodel: NOT EXECUTED by this invocation — {message}",
          flush=True)
    return code


def main() -> int:
    # --- 1. authorization gate (nothing else runs without it) -----------
    if not E16_AUTHORIZATION_GRANTED:
        return _refuse(
            "gate E16_AUTHORIZATION_GRANTED is False (the "
            f"{E16_SHEET_SECTION} sheet was typed in-session and SPENT "
            "on 2026-10-06; that sheet never resumes the incomplete "
            "llama3_2 arm, so only the fresh §25 recovery sheet plus a "
            "new in-session confirmation can authorize further work)"
        )

    if E16_USER_CONFIRMATION_RECEIVED.strip() != E16_CONFIRMATION:
        raise SystemExit(
            "e16_crossmodel confirmation mismatch: the exact §24 string "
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
        e16_assert_no_overwrite(ROOT)
    except E16Error as exc:
        return _refuse(
            f"refusing to overwrite an existing artifact: {exc}. An "
            "incomplete or completed batch is never resumed under the "
            "same sheet — a fresh sheet is required.",
            code=2,
        )

    # --- 4. the exact §24 string must be on file --------------------------
    docs_path = ROOT / "docs" / "authorization.md"
    if not docs_path.exists():
        raise SystemExit("docs/authorization.md missing")
    docs = docs_path.read_text(encoding="utf-8")
    if E16_CONFIRMATION not in docs or "## 24." not in docs:
        raise SystemExit(
            f"{E16_SHEET_SECTION} with the exact confirmation string is "
            "missing from docs/authorization.md — refusing."
        )

    # --- 5. application-level validation (no provider generation) ---------
    batch_sheet = e16_sheet()
    ensure_loopback_provider(batch_sheet["endpoint"])
    if batch_sheet["endpoint"] != ENDPOINT:
        raise SystemExit(
            f"Endpoint mismatch: {batch_sheet['endpoint']} != {ENDPOINT}"
        )
    if batch_sheet["models"] != list(E16_MODELS):
        raise SystemExit(
            f"Models mismatch: {batch_sheet['models']} != {list(E16_MODELS)}"
        )
    if batch_sheet["cloud_fallback"] != CLOUD_FALLBACK or (
        batch_sheet["paid_fallback"] != PAID_FALLBACK
    ):
        raise SystemExit("Cloud/paid fallback must be FORBIDDEN")

    budget = e16_budget_summary()
    if batch_sheet["maximum_calls"] != E16_MAX_CALLS_TOTAL:
        raise SystemExit(
            f"Batch ceiling {batch_sheet['maximum_calls']} != "
            f"{E16_MAX_CALLS_TOTAL}"
        )
    if batch_sheet["expected_calls"] != E16_EXPECTED_CALLS_TOTAL:
        raise SystemExit(
            f"Batch expected {batch_sheet['expected_calls']} != "
            f"{E16_EXPECTED_CALLS_TOTAL}"
        )
    if budget["batch_maximum_calls"] != E16_MAX_CALLS_TOTAL:
        raise SystemExit("Budget summary mismatch")
    if budget["batch_expected_calls"] != E16_EXPECTED_CALLS_TOTAL:
        raise SystemExit("Budget summary mismatch (expected)")

    tasks = load_e16_tasks()
    if len(tasks) != batch_sheet["task_count"]:
        raise SystemExit("Task set is not exactly T6")

    # Offline design verification (fail closed before any provider call).
    e16_assert_isolation(ROOT)
    e16_assert_only_model_divergence()

    base_authorization = {
        "granted": True,
        "session_date": datetime.now(timezone.utc).isoformat(),
        "confirmation_string": E16_CONFIRMATION,
        "user_confirmation_received": E16_USER_CONFIRMATION_RECEIVED,
        "requirement": (
            "Explicit per-session confirmation of the exact E16 "
            f"cross-model sheet in {E16_SHEET_SECTION}."
        ),
        "sheet": E16_SHEET_SECTION,
        "batch": E16_AUTHORIZATION_BATCH,
        "experiment": E16_BATCH,
        "batch_ceiling": E16_MAX_CALLS_TOTAL,
        "batch_expected": E16_EXPECTED_CALLS_TOTAL,
    }

    completed: list[str] = []
    total_used = 0

    # --- 6. sequential execution: primary model first, then the second ---
    for arm in E16_ARMS:
        paths = e16_run_paths(ROOT, arm)
        # Absolute, arm-isolated cache path (never CWD-dependent).
        guardrails = e16_executor_guardrails(arm, paths)

        executor = LLMExecutor.from_env(execution=guardrails)
        ensure_loopback_provider(executor.settings.base_url)
        if executor.settings.base_url != ENDPOINT:
            raise SystemExit(
                f"Executor endpoint mismatch: {executor.settings.base_url}"
            )
        env_model = os.environ.get("EVOAGENT_LLM_MODEL")
        if env_model and env_model != arm.model:
            raise SystemExit(
                f"EVOAGENT_LLM_MODEL={env_model!r} != {arm.arm_id} model "
                f"{arm.model!r}; never silently substitute a model"
            )

        authorization = dict(base_authorization)
        authorization["arm_id"] = arm.arm_id
        authorization["model"] = arm.model

        try:
            report = run_e16_arm(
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
                "e16_crossmodel: BATCH INCOMPLETE — "
                f"completed arms: {', '.join(completed) or 'none'}; "
                f"failed arm: {arm.arm_id}; arms not run: "
                f"{', '.join(a.arm_id for a in E16_ARMS if a.arm_id not in completed and a.arm_id != arm.arm_id) or 'none'}. "
                "This sheet never resumes an incomplete batch; a fresh "
                f"{E16_SHEET_SECTION}-style sheet is required for any "
                "further execution.",
                flush=True,
            )
            return 4

        stats = report["llm_execution"]
        total_used += stats["budget_used_calls"]
        completed.append(arm.arm_id)
        print(f"{arm.arm_id} COMPLETED", flush=True)
        print(f"  result: {paths.result_path}", flush=True)
        print(f"  model: {report['configuration'].get('model')}", flush=True)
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
    print("e16_crossmodel BATCH COMPLETED (2/2 arms)", flush=True)
    print(f"  output root: {ROOT / E16_OUTPUT_ROOT}", flush=True)
    print(
        f"  provider calls: {total_used} used of "
        f"{E16_MAX_CALLS_TOTAL} authorized (expected "
        f"{E16_EXPECTED_CALLS_TOTAL})",
        flush=True,
    )
    print(
        "  NOTE: results are descriptive only (single seed 42, two "
        "local models, no significance); no model may be called better, "
        "worse or more general until the analysis after execution.",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
