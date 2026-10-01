#!/usr/bin/env python3
"""Authorized B3A arm runner (batch B3A: E5, E6, E7, E9, E10, E11).

AUTHORIZED + EXECUTED 2026-09-28: the exact §14 string was confirmed in
the executing session; 8/9 Group A arms COMPLETED, ``e11_pop_6`` is
INCOMPLETE (``failure.json``; a fresh run needs a new authorization
because the original ceiling never resets). The gate is closed again
until a new in-session confirmation. One driver for every B3A arm;
``--arm`` selects it. Nothing here runs without **both**:

1. the batch gate ``B3A_AUTHORIZATION_GRANTED = True`` (closed in this
   session), and
2. ``B3A_USER_CONFIRMATION_RECEIVED`` matching the exact §14 B3A
   confirmation string in ``docs/authorization.md`` byte-for-byte.

and never while ``PYTEST_CURRENT_TEST`` is set (exit code 3): a test
harness must not be able to execute an arm — the 2026-09-28 session
started ``e5_arm_a`` through a driver-invoking test while the gate was
open.

Batch structure (see ``b3_batch.B3A_*``):

* **Group A (9 arms)** — the only arms this driver will execute. Each
  runs under its own guardrail ceiling and its own isolated cache/output
  directory; the sum of those ceilings is the B3A ceiling, so authorized
  work can never exceed it;
* **Group B (5 reuse arms)** — refused with exit code 2: outside B3A
  entirely; their E5 controls are now COMPLETED, so a future sheet can
  authorize them with 0 new calls on an exact control-fingerprint match —
  never converted into a fresh run inside the B3A ceiling;
* **E8 (``e8_arm_a``, ``e8_arm_b``)** — refused with exit code 2: E8 is
  excluded from B3A, and arm B needs diversity preservation, which is not
  implemented.

Local Ollama loopback only; no cloud or paid fallback; E0/E1/E2/E4
artifacts and caches are never touched.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    ALL_ARMS,
    B3A_CONFIRMATION,
    B3A_GROUP_A_ARM_IDS,
    B3A_MAX_CALLS,
    B3_PROTECTED_OUTPUT_DIRS,
    CLOUD_FALLBACK,
    ENDPOINT,
    MODEL,
    PAID_FALLBACK,
    arm_experiment_config,
    arm_guardrails,
    arm_group,
    arm_sheet,
    assert_b3_isolation,
    get_arm,
    load_t6_tasks,
    run_b3_arm,
    validate_reuse_artifact,
)
from evoagent.experiments.pilot import ensure_loopback_provider

# Hard gate for the B3A batch (Group A only). Flipping this is only
# valid together with an explicit in-session confirmation of the exact
# §14 string below.
#
# AUTHORIZED + EXECUTED 2026-09-28 in the session that typed the exact §14
# string (verified byte-identical to B3A_CONFIRMATION, sha256
# 7cc245cccc9fa43af280a4ae2d18696266ca928eda832dca570a05985ecd432e):
# 8/9 Group A arms COMPLETED, e11_pop_6 INCOMPLETE (failure.json,
# 387/685 calls spent). Gate RESTORED to False after that session ended;
# reopening it requires a new in-session confirmation.
B3A_AUTHORIZATION_GRANTED = False

# Verbatim confirmation received in the authorizing session; empty until
# the user types the exact §14 B3A string in the session that executes.
B3A_USER_CONFIRMATION_RECEIVED = ""


def _refuse(arm, reason: str, code: int = 1) -> int:
    print(f"{arm.arm_id}: NOT EXECUTED — {reason}", flush=True)
    sheet = arm_sheet(arm)
    print(
        f"  sheet: experiment={sheet['experiment']} status={sheet['status']} "
        f"b3a_group={sheet['b3a_group']} "
        f"maximum_calls={sheet['maximum_calls']} "
        f"expected_calls={sheet['expected_calls']}",
        flush=True,
    )
    print(f"  output: {sheet['output']}", flush=True)
    print(f"  cache: {sheet['cache_path']}", flush=True)
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one authorized B3 arm")
    parser.add_argument(
        "--arm",
        required=True,
        choices=sorted(arm.arm_id for arm in ALL_ARMS),
        help="B3 arm id, e.g. e5_arm_b",
    )
    args = parser.parse_args(argv)
    arm = get_arm(args.arm)

    if arm.is_blocked:
        return _refuse(
            arm,
            f"BLOCKED and excluded from B3A: {arm.blocked_reason}",
            code=2,
        )

    # --- B3A batch structure: Group A only --------------------------------
    group = arm_group(arm)
    if group == "excluded":
        return _refuse(
            arm,
            "excluded from B3A — E8 is not part of this batch and its "
            "engineering prerequisite (diversity preservation) is "
            "missing; E8 stays unperformed until a dedicated, later "
            "authorization.",
            code=2,
        )

    if group == "B":
        source = arm_sheet(arm).get("reuses")
        print(
            f"{arm.arm_id}: GROUP B — NOT authorized by the B3A sheet",
            flush=True,
        )
        print(f"  control: {source}", flush=True)
        print(
            "  The control artifact is now COMPLETED and classifies "
            "REUSABLE (exact control-fingerprint match verified "
            "read-only), so this arm needs its own later authorization "
            "(docs/authorization.md §16, prepared / not executed): "
            "0 new calls on that sheet, otherwise its own run. It is "
            "never converted into a fresh run inside the B3A ceiling.",
            flush=True,
        )
        return 2

    # Defense in depth: Group A is the whole executable batch.
    if arm.arm_id not in B3A_GROUP_A_ARM_IDS:
        raise SystemExit(
            f"{arm.arm_id} is not a B3A Group A arm — refusing."
        )

    if not B3A_AUTHORIZATION_GRANTED:
        return _refuse(
            arm,
            "B3A PREPARED / NOT AUTHORIZED / NOT EXECUTED — Group A gate "
            "closed; re-run only after the exact §14 B3A sheet in "
            "docs/authorization.md is confirmed in this session.",
        )

    if B3A_USER_CONFIRMATION_RECEIVED.strip() != B3A_CONFIRMATION:
        raise SystemExit(
            "B3A confirmation mismatch: the exact §14 string was not "
            "received in this session."
        )

    # Test harnesses must never reach execution: on 2026-09-28 a driver
    # test invoked this path while the gate was open and started
    # e5_arm_a. Refuse under pytest with a distinct exit code before any
    # file or provider access.
    if os.environ.get("PYTEST_CURRENT_TEST"):
        print(
            f"{arm.arm_id}: NOT EXECUTED — PYTEST_CURRENT_TEST is set; "
            "production drivers refuse to execute under a test harness.",
            flush=True,
        )
        return 3

    sheet = arm_sheet(arm)

    # --- application-level validation (no provider generation) -----------
    ensure_loopback_provider(sheet["endpoint"])
    if sheet["endpoint"] != ENDPOINT:
        raise SystemExit(f"Endpoint mismatch: {sheet['endpoint']} != {ENDPOINT}")
    if sheet["model"] != MODEL:
        raise SystemExit(f"Model mismatch: {sheet['model']} != {MODEL}")
    if sheet["cloud_fallback"] != CLOUD_FALLBACK or sheet["paid_fallback"] != PAID_FALLBACK:
        raise SystemExit("Cloud/paid fallback must be FORBIDDEN")

    guardrails = arm_guardrails(arm, arm.cache_path or "unused.json")
    if sheet["maximum_calls"] != guardrails.max_calls:
        raise SystemExit(
            f"Guardrail mismatch: sheet {sheet['maximum_calls']} != "
            f"computed {guardrails.max_calls}"
        )

    config = arm_experiment_config(arm)
    if config.llm.max_calls != guardrails.max_calls:
        raise SystemExit("ExperimentConfig guardrail mismatch")

    tasks = load_t6_tasks()
    if len(tasks) != sheet["task_count"]:
        raise SystemExit("Task set is not exactly T6")

    assert_b3_isolation(ROOT)

    paths = b2.RunPaths.build(ROOT / arm.output_dir, arm.cache_name or "x")
    b2.assert_isolated_paths(
        paths, root=ROOT, protected_dirs=B3_PROTECTED_OUTPUT_DIRS
    )

    if paths.failure_path.exists():
        return _refuse(
            arm,
            "a previous attempt recorded failure.json; B3 resumes are not "
            "prepared or authorized — fresh authorization required "
            "(original ceiling never reset).",
            code=2,
        )
    b2.refuse_if_result_exists(paths)

    executor = LLMExecutor.from_env(execution=guardrails)
    ensure_loopback_provider(executor.settings.base_url)
    if executor.settings.base_url != sheet["endpoint"]:
        raise SystemExit(
            f"Executor endpoint mismatch: {executor.settings.base_url}"
        )

    report = run_b3_arm(
        paths=paths,
        arm=arm,
        executor=executor,
        tasks=tasks,
        sheet=sheet,
        authorization={
            "granted": True,
            "session_date": datetime.now(timezone.utc).isoformat(),
            "confirmation_string": B3A_CONFIRMATION,
            "user_confirmation_received": B3A_USER_CONFIRMATION_RECEIVED,
            "requirement": (
                "Explicit per-session confirmation of the exact B3A "
                "(Group A) sheet in docs/authorization.md §14."
            ),
            "batch": "B3A",
            "group": "A",
            "batch_ceiling": B3A_MAX_CALLS,
        },
        root=ROOT,
    )

    stats = report["llm_execution"]
    print(f"{arm.arm_id} COMPLETED", flush=True)
    print(f"  result: {paths.result_path}", flush=True)
    print(
        f"  fitness: best={report['fitness']['best']} "
        f"final_gen_best={report['fitness']['final_generation_best']} "
        f"final_gen_mean={report['fitness']['final_generation_mean']}",
        flush=True,
    )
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
    guided = report.get("llm_guided_mutation")
    if guided:
        print(
            "  guided mutation: "
            f"calls={guided['llm_guided_mutation_calls']} "
            f"fallbacks={guided['llm_guided_mutation_fallbacks']} "
            f"provider_calls={guided['mutation_provider_calls']} "
            f"evaluation_calls={guided['evaluation_provider_calls']}",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
