#!/usr/bin/env python3
"""Authorized E13 robustness driver — EXECUTED / COMPLETED (§19, 2026-09-29).

Executes experiment E13 (batch B5): one fixed target genome
(the reconstructed seed-42 primary evolved elite of E1 — direct /
concise / self_check / temperature 0.24) re-evaluated k=3 times over
T18 with cache OFF, scoring

    R = max(0, 1 - 2 * SD(f_i))

under a 57-call ceiling (54 evaluations + 1 probe + 2 retry headroom;
expected 55).

This script is intentionally not run by engineering-only sessions.
Running it is a real-LLM execution and requires **both**:

1. the E13 gate ``E13_AUTHORIZATION_GRANTED = True`` (closed in this
   session), and
2. ``E13_USER_CONFIRMATION_RECEIVED`` matching the exact §19
   confirmation string in ``docs/authorization.md`` byte-for-byte
   (the same string as ``e13_robustness.E13_CONFIRMATION``).

E13 was executed once on 2026-09-29 after the exact §19 string was
confirmed byte-for-byte in the executing session; the gate below is
closed again and the receipt lives in the result artifact.

A test harness must never reach execution: when ``PYTEST_CURRENT_TEST``
is set, the driver refuses with exit code 3 (after the gate and
confirmation checks, before any file or provider access).

Local Ollama loopback only; no cloud or paid fallback; no model pulls.
Only ``results/final/e13_robustness/`` is ever written — E1, E8 and
every protected artifact stay byte-identical, and no cache file is
created (E13 runs with cache OFF).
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
from evoagent.experiments.e13_robustness import (
    E13_CACHE_PATH,
    E13_CONFIRMATION,
    E13_EXPECTED_CALLS,
    E13_MAX_CALLS,
    E13_OUTPUT_DIR,
    E13Error,
    e13_assert_isolation,
    e13_budget_summary,
    e13_execution_config,
    e13_run_paths,
    e13_sheet,
    e13_target_evidence,
    e13_target_genome,
    load_t18_tasks,
    run_e13,
)
from evoagent.experiments.pilot import ensure_loopback_provider

# Hard gate for E13. Flipping this is only valid together with an
# explicit in-session confirmation of the exact §19 string in
# docs/authorization.md.
#
# EXECUTED / COMPLETED 2026-09-29: §19 was confirmed verbatim in the
# executing session and E13 ran once (55/57 calls, 0 failed,
# results/final/e13_robustness/result.json records the receipt). The
# gate is closed again: re-running would require a fresh §19
# authorization (and result.json already exists, so the driver would
# refuse to overwrite anyway).
E13_AUTHORIZATION_GRANTED = False

# The exact §19 string (2358 chars, sha256 613ccd5d68d494b9…) was
# received and matched byte-for-byte in the 2026-09-29 executing
# session; the receipt (string + session date) is recorded in
# results/final/e13_robustness/result.json -> authorization. The
# variable is cleared again now that the execution session is over.
E13_USER_CONFIRMATION_RECEIVED = ""


def main() -> int:
    if not E13_AUTHORIZATION_GRANTED:
        print(
            "e13_robustness: NOT EXECUTED by this invocation — gate "
            "E13_AUTHORIZATION_GRANTED is False (E13 was executed once "
            "under §19 on 2026-09-29; its result.json would also be "
            "refused as an overwrite). Run only after the exact §19 "
            "sheet in docs/authorization.md is confirmed in this "
            "session.",
            flush=True,
        )
        return 1

    if E13_USER_CONFIRMATION_RECEIVED.strip() != E13_CONFIRMATION:
        raise SystemExit(
            "e13_robustness confirmation mismatch: the exact §19 string "
            "was not received in this session."
        )

    # Test harnesses must never reach execution (see module docstring).
    if os.environ.get("PYTEST_CURRENT_TEST"):
        print(
            "e13_robustness: NOT EXECUTED — PYTEST_CURRENT_TEST is set; "
            "production drivers refuse to execute under a test harness.",
            flush=True,
        )
        return 3

    sheet = e13_sheet()
    paths = e13_run_paths(ROOT)

    if paths.output_dir.exists() or paths.result_path.exists():
        print(
            "e13_robustness: NOT EXECUTED — refusing to overwrite an "
            f"existing artifact/directory: {paths.output_dir}",
            flush=True,
        )
        return 2

    # Application-level validation (no LLM call). Order matters: every
    # check below runs before the executor exists.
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

    guardrails = e13_execution_config()
    budget = e13_budget_summary()
    if sheet["maximum_calls"] != E13_MAX_CALLS:
        raise SystemExit(
            f"Sheet ceiling {sheet['maximum_calls']} != {E13_MAX_CALLS}"
        )
    if sheet["expected_calls"] != E13_EXPECTED_CALLS:
        raise SystemExit(
            f"Sheet expected {sheet['expected_calls']} != {E13_EXPECTED_CALLS}"
        )
    if guardrails.max_calls != E13_MAX_CALLS:
        raise SystemExit(
            f"Computed guardrail {guardrails.max_calls} != {E13_MAX_CALLS}"
        )
    if budget["maximum_calls"] != E13_MAX_CALLS:
        raise SystemExit("Budget summary mismatch")

    tasks = load_t18_tasks()
    if len(tasks) != sheet["task_count"]:
        raise SystemExit("Task set is not exactly T18")

    # Offline target verification against E1's artifact (read-only):
    # fails closed before any provider call if the lineage/tie checks
    # or the PopulationFactory reconstruction no longer hold.
    evidence = e13_target_evidence(ROOT)
    target = e13_target_genome()

    e13_assert_isolation(ROOT)
    if E13_CACHE_PATH and (ROOT / E13_CACHE_PATH).exists():
        raise SystemExit(f"Cache file must not exist (cache OFF): {E13_CACHE_PATH}")

    executor = LLMExecutor.from_env(execution=guardrails)
    ensure_loopback_provider(executor.settings.base_url)
    if executor.settings.base_url != sheet["endpoint"]:
        raise SystemExit(
            f"Executor endpoint mismatch: {executor.settings.base_url}"
        )
    env_model = os.environ.get("EVOAGENT_LLM_MODEL")
    if env_model and env_model != MODEL:
        raise SystemExit(
            f"EVOAGENT_LLM_MODEL={env_model!r} != sheet model {MODEL!r}"
        )

    authorization = {
        "granted": True,
        "session_date": datetime.now(timezone.utc).isoformat(),
        "confirmation_string": E13_CONFIRMATION,
        "user_confirmation_received": E13_USER_CONFIRMATION_RECEIVED,
        "requirement": (
            "Explicit per-session confirmation of the exact E13 "
            "robustness sheet in docs/authorization.md §19."
        ),
        "sheet": "docs/authorization.md §19",
        "batch": "B5",
        "experiment": "E13",
    }

    try:
        report = run_e13(
            paths=paths,
            executor=executor,
            tasks=tasks,
            sheet=sheet,
            authorization=authorization,
            root=ROOT,
            target=target,
            evidence=evidence,
        )
    except E13Error as exc:
        print(f"e13_robustness: FAILED — {exc}", file=sys.stderr, flush=True)
        print(
            f"  incomplete record: {paths.failure_path} "
            "(result.json was not written)",
            flush=True,
        )
        return 4

    stats = report["llm_execution"]
    robustness = report["robustness"]
    print(f"e13_robustness COMPLETED ({report['status']})", flush=True)
    print(f"  result: {paths.result_path}", flush=True)
    print(f"  target: {report['target']['source']}", flush=True)
    print(
        f"  robustness: R={robustness['robustness_R']:.4f} "
        f"mean={robustness['mean']:.4f} stdev={robustness['stdev']:.4f} "
        f"raw={robustness['raw_fitness']}",
        flush=True,
    )
    print(
        f"  per-task consistency: "
        f"{robustness['per_task_consistency']:.4f} (k=3)",
        flush=True,
    )
    print(
        f"  budget: {stats['budget_used_calls']}/"
        f"{stats['budget_max_calls']} "
        f"({stats['successful_calls']} ok / {stats['failed_calls']} failed; "
        f"cache {stats.get('cache_hits', 0)} hits / "
        f"{stats.get('cache_misses', 0)} misses)",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
