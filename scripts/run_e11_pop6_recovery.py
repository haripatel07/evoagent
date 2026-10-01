#!/usr/bin/env python3
"""Authorized e11_pop_6 recovery driver — PREPARED / NOT EXECUTED.

Recovers the incomplete B3A (§14) ``e11_pop_6`` arm: replay every
preserved cache entry, execute only the single missing evaluation
(proven by the offline replay audit), and write the final result with
status ``COMPLETED_VIA_RECOVERY`` under the never-reset 111-call
ceiling.

This script is intentionally not run by engineering-only sessions.
Running it is a real-LLM execution and requires **both**:

1. the recovery gate ``E11_RECOVERY_AUTHORIZATION_GRANTED = True``
   (closed in this session), and
2. ``E11_RECOVERY_USER_CONFIRMATION_RECEIVED`` matching the exact §15
   confirmation string in ``docs/authorization.md`` byte-for-byte
   (the same string as
   ``e11_pop6_recovery.E11_POP6_RECOVERY_CONFIRMATION``).

A test harness must never reach execution: when ``PYTEST_CURRENT_TEST``
is set, the driver refuses with exit code 3 (after the gate and
confirmation checks, before any file or provider access).

Local Ollama loopback only; no cloud or paid fallback; failure.json,
config.json and the 71 original cache entries are never modified; a
failed recovery writes recovery_failure.json only.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    CLOUD_FALLBACK,
    ENDPOINT,
    MODEL,
    PAID_FALLBACK,
    B3_PROTECTED_OUTPUT_DIRS,
    arm_guardrails,
    arm_sheet,
    assert_b3_isolation,
    get_arm,
    load_t6_tasks,
)
from evoagent.experiments.e11_pop6_recovery import (
    E11_POP6_ARM_ID,
    E11_POP6_RECOVERY_CONFIRMATION,
    RECOVERY_FAILURE_NAME,
    run_e11_pop6_recovery,
)
from evoagent.experiments.pilot import ensure_loopback_provider

# Hard gate for the e11_pop_6 recovery. Flipping this is only valid
# together with an explicit in-session confirmation of the exact §15
# string in docs/authorization.md.
#
# PREPARED / NOT AUTHORIZED / NOT EXECUTED: this session performed the
# recovery AUDIT only (offline, zero provider calls). Recovery execution
# needs a fresh explicit §15 authorization.
E11_RECOVERY_AUTHORIZATION_GRANTED = False

# Verbatim confirmation received in the authorizing session; empty until
# the user types the exact §15 string in the session that executes.
# The 2026-09-28 authorized execution received this exact string (the
# result.json authorization block records it); the variable is cleared
# again now that the recovery session is over.
E11_RECOVERY_USER_CONFIRMATION_RECEIVED = ""


def main() -> int:
    arm = get_arm(E11_POP6_ARM_ID)
    sheet = arm_sheet(arm)

    if not E11_RECOVERY_AUTHORIZATION_GRANTED:
        print(
            f"{arm.arm_id}: NOT EXECUTED — e11_pop_6 recovery is PREPARED / "
            "NOT AUTHORIZED / NOT EXECUTED; re-run only after the exact §15 "
            "recovery sheet in docs/authorization.md is confirmed in this "
            "session.",
            flush=True,
        )
        return 1

    if (
        E11_RECOVERY_USER_CONFIRMATION_RECEIVED.strip()
        != E11_POP6_RECOVERY_CONFIRMATION
    ):
        raise SystemExit(
            "e11_pop_6 recovery confirmation mismatch: the exact §15 "
            "string was not received in this session."
        )

    # Test harnesses must never reach execution (see module docstring).
    if os.environ.get("PYTEST_CURRENT_TEST"):
        print(
            f"{arm.arm_id}: NOT EXECUTED — PYTEST_CURRENT_TEST is set; "
            "production drivers refuse to execute under a test harness.",
            flush=True,
        )
        return 3

    paths = b2.RunPaths.build(ROOT / arm.output_dir, arm.cache_name or "x")

    if paths.result_path.exists():
        print(
            f"{arm.arm_id}: NOT EXECUTED — refusing to overwrite existing "
            f"artifact: {paths.result_path}",
            flush=True,
        )
        return 2
    if not paths.failure_path.exists():
        raise SystemExit(
            f"Missing {paths.failure_path}: there is no incomplete "
            "attempt to recover."
        )
    if (paths.output_dir / RECOVERY_FAILURE_NAME).exists():
        print(
            f"{arm.arm_id}: WARNING — a previous recovery attempt failed; "
            f"inspect {RECOVERY_FAILURE_NAME} before proceeding.",
            flush=True,
        )

    ensure_loopback_provider(sheet["endpoint"])
    if sheet["endpoint"] != ENDPOINT:
        raise SystemExit(f"Endpoint mismatch: {sheet['endpoint']} != {ENDPOINT}")
    if sheet["model"] != MODEL:
        raise SystemExit(f"Model mismatch: {sheet['model']} != {MODEL}")
    if sheet["cloud_fallback"] != CLOUD_FALLBACK or sheet["paid_fallback"] != PAID_FALLBACK:
        raise SystemExit("Cloud/paid fallback must be FORBIDDEN")

    guardrails = arm_guardrails(arm, str(paths.cache_path))
    if sheet["maximum_calls"] != guardrails.max_calls:
        raise SystemExit(
            f"Guardrail mismatch: sheet {sheet['maximum_calls']} != "
            f"computed {guardrails.max_calls}"
        )

    tasks = load_t6_tasks()
    if len(tasks) != sheet["task_count"]:
        raise SystemExit("Task set is not exactly T6")

    assert_b3_isolation(ROOT)
    b2.assert_isolated_paths(
        paths, root=ROOT, protected_dirs=B3_PROTECTED_OUTPUT_DIRS
    )

    executor = LLMExecutor.from_env(execution=guardrails)
    ensure_loopback_provider(executor.settings.base_url)
    if executor.settings.base_url != sheet["endpoint"]:
        raise SystemExit(
            f"Executor endpoint mismatch: {executor.settings.base_url}"
        )

    authorization = {
        "granted": True,
        "session_date": datetime.now(timezone.utc).isoformat(),
        "confirmation_string": E11_POP6_RECOVERY_CONFIRMATION,
        "user_confirmation_received": E11_RECOVERY_USER_CONFIRMATION_RECEIVED,
        "requirement": (
            "Explicit per-session confirmation of the exact e11_pop_6 "
            "recovery sheet in docs/authorization.md §15."
        ),
        "sheet": "docs/authorization.md §15",
        "batch": "B3A",
        "original_attempt": "§14 B3A e11_pop_6 (INCOMPLETE)",
        "original_arm_ceiling": guardrails.max_calls,
    }

    report = run_e11_pop6_recovery(
        root=ROOT,
        executor=executor,
        authorization=authorization,
    )

    stats = report["llm_execution"]
    combined = report["llm_execution_combined"]
    attempt1_used = report["recovery"]["historical_block"]["prior_budget_used"]
    failure_md5 = report["recovery"]["attempt_1"]["failure_md5_after"]
    print(f"{arm.arm_id} RECOVERED ({report['status']})", flush=True)
    print(f"  result: {paths.result_path}", flush=True)
    print(
        f"  fitness: best={report['fitness']['best']} "
        f"final_gen_best={report['fitness']['final_generation_best']} "
        f"final_gen_mean={report['fitness']['final_generation_mean']}",
        flush=True,
    )
    print(
        f"  recovery run: {stats['recovery_run_successful_calls']} new ok / "
        f"{stats['failed_calls']} failed; "
        f"cache {stats['cache_hits']} hits / {stats['cache_misses']} misses",
        flush=True,
    )
    print(
        f"  budget: {stats['budget_used_calls']}/{stats['budget_max_calls']} "
        f"(attempt 1 used {attempt1_used})",
        flush=True,
    )
    print(
        f"  combined: {combined['successful_calls']} ok / "
        f"{combined['failed_calls']} failed "
        f"(historical {combined['historical_failed_calls']}, "
        f"recovery {combined['this_run_failed_calls']})",
        flush=True,
    )
    print(
        f"  preserved: failure.json md5 {failure_md5[:12]}..., "
        "config.json unchanged, 71 original cache entries unchanged",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
