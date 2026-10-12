#!/usr/bin/env python3
"""E16 llama3_2 arm recovery driver — PREPARED / NOT AUTHORIZED / NOT EXECUTED.

Recovers the incomplete E16 (§24 batch B6) ``llama3_2`` arm: replay
every preserved cache entry offline, execute only the three missing
provider evaluations proven by the offline replay audit, require the
post-execution selection-invariance audit to hold, and write the final
result with status ``COMPLETED_VIA_RECOVERY`` under the never-reset
99-call ceiling (§25 recovery, two-phase fail-closed).

This script is intentionally not run by engineering-only sessions.
Running it is a real-LLM execution and requires **both**:

1. the recovery gate ``E16_RECOVERY_AUTHORIZATION_GRANTED = True``
   (closed in this session), and
2. ``E16_RECOVERY_USER_CONFIRMATION_RECEIVED`` matching the exact §25
   confirmation string in ``docs/authorization.md`` byte-for-byte
   (the same string as
   ``e16_llama3_recovery.E16_RECOVERY_CONFIRMATION``).

A test harness must never reach execution: when ``PYTEST_CURRENT_TEST``
is set, the driver refuses with exit code 3 (after the gate and
confirmation checks, before any file or provider access).

Local Ollama loopback only; no cloud or paid fallback; no model pulls;
``failure.json``, ``config.json`` and the 51 original cache entries are
never modified (only the three recovered responses may be added to the
cache); a failed recovery writes ``recovery_failure.json`` only and is
terminal.

Exit codes: 1 = gate closed (NOT EXECUTED), 2 = artifact state refuses
the recovery (an existing ``result.json`` or a terminal prior
``recovery_failure.json``), 3 = test harness, 0 = recovered.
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
    PAID_FALLBACK,
)
from evoagent.experiments.e16_crossmodel import (
    E16_AUTHORIZATION_BATCH,
    E16_BATCH,
    E16_PROTECTED_OUTPUT_DIRS,
    E16_SHEET_SECTION,
    E16_SECONDARY_MODEL,
    e16_arm,
    e16_execution_config,
    e16_executor_guardrails,
    e16_run_paths,
    e16_sheet,
    load_e16_tasks,
)
from evoagent.experiments.e16_llama3_recovery import (
    E16_RECOVERY_ARM_ID,
    E16_RECOVERY_CONFIRMATION,
    RECOVERY_FAILURE_NAME,
    RECOVERY_SHEET,
    check_recovery_safety,
    load_e16_recovery_evidence,
    offline_replay_audit,
    recovery_confirmation_facts,
    run_e16_recovery,
)
from evoagent.experiments.pilot import ensure_loopback_provider

# Hard gate for the E16 llama3_2 recovery. Flipping this is only valid
# together with an explicit in-session confirmation of the exact §25
# string in docs/authorization.md.
#
# PREPARED / NOT AUTHORIZED / NOT EXECUTED: this session performed the
# recovery AUDIT only (offline, zero provider calls) and wrote the §25
# sheet. Recovery execution needs a fresh explicit §25 authorization
# confirmed verbatim in the session that runs this script.
E16_RECOVERY_AUTHORIZATION_GRANTED = False

# Verbatim §25 confirmation received in the authorizing session; empty
# until the user types the exact string in the session that executes.
E16_RECOVERY_USER_CONFIRMATION_RECEIVED = ""

# The settings attempt 1 used (``LLMSettings.from_env`` defaults): cache
# keys include ``default_max_tokens``, so a different value would refuse
# every replay match instead of silently re-keying the preserved cache.
ATTEMPT1_DEFAULT_MAX_TOKENS = 512


def _refuse(message: str, code: int = 1) -> int:
    print(
        f"{E16_RECOVERY_ARM_ID} recovery: NOT EXECUTED by this invocation "
        f"— {message}",
        flush=True,
    )
    return code


def main() -> int:
    arm = e16_arm(E16_RECOVERY_ARM_ID)
    sheet = e16_sheet(arm)
    paths = e16_run_paths(ROOT, arm)

    # --- 1. authorization gate (nothing else runs without it) -----------
    if not E16_RECOVERY_AUTHORIZATION_GRANTED:
        return _refuse(
            "gate E16_RECOVERY_AUTHORIZATION_GRANTED is False (the "
            f"{RECOVERY_SHEET} sheet is on file but has never been "
            "typed; a fresh in-session confirmation of that exact string "
            "is required before any recovery call)"
        )

    if (
        E16_RECOVERY_USER_CONFIRMATION_RECEIVED.strip()
        != E16_RECOVERY_CONFIRMATION
    ):
        raise SystemExit(
            "e16 llama3_2 recovery confirmation mismatch: the exact §25 "
            "string was not received in this session."
        )

    # --- 2. test harnesses must never reach execution --------------------
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return _refuse(
            "PYTEST_CURRENT_TEST is set; production drivers refuse to "
            "execute under a test harness.",
            code=3,
        )

    # --- 3. freshness: refuse before touching anything --------------------
    if paths.result_path.exists():
        return _refuse(
            f"refusing to overwrite an existing completed result: "
            f"{paths.result_path}. An E16 arm result is never "
            "recovered or replaced.",
            code=2,
        )
    if (paths.output_dir / RECOVERY_FAILURE_NAME).exists():
        return _refuse(
            f"{RECOVERY_FAILURE_NAME} already exists: a previous recovery "
            "attempt failed, mutated the cache and is terminal. A failed "
            "recovery is never retried under the same preserved cache.",
            code=2,
        )
    if not paths.failure_path.exists():
        raise SystemExit(
            f"Missing {paths.failure_path}: there is no incomplete "
            "attempt to recover."
        )
    if not paths.config_path.exists():
        raise SystemExit(
            f"Missing {paths.config_path}: the original attempt-1 config "
            "is required and is never rewritten."
        )
    if not paths.cache_path.exists():
        raise SystemExit(
            f"Missing {paths.cache_path}: the preserved attempt-1 cache "
            "is required."
        )

    # --- 4. the exact §25 string must be on file --------------------------
    docs_path = ROOT / "docs" / "authorization.md"
    if not docs_path.exists():
        raise SystemExit("docs/authorization.md missing")
    docs = docs_path.read_text(encoding="utf-8")
    if E16_RECOVERY_CONFIRMATION not in docs or "## 25." not in docs:
        raise SystemExit(
            f"{RECOVERY_SHEET} with the exact confirmation string is "
            "missing from docs/authorization.md — refusing."
        )
    facts = recovery_confirmation_facts()
    digest = facts["sha256"]
    if digest[:16] not in docs and digest not in docs:
        # The sheet must also record the string's exact length and hash.
        raise SystemExit(
            f"docs/authorization.md does not record the §25 string "
            f"sha256 ({digest[:16]}…) — refusing."
        )

    # --- 5. application-level validation (no provider generation) ---------
    if sheet["endpoint"] != ENDPOINT:
        raise SystemExit(
            f"Endpoint mismatch: {sheet['endpoint']} != {ENDPOINT}"
        )
    if sheet["model"] != arm.model:
        raise SystemExit(
            f"Model mismatch: {sheet['model']!r} != {arm.model!r}"
        )
    if sheet["model"] != E16_SECONDARY_MODEL:
        raise SystemExit(
            f"Recovery model {sheet['model']!r} is not the arm's "
            f"installed model {E16_SECONDARY_MODEL!r}"
        )
    if sheet["cloud_fallback"] != CLOUD_FALLBACK or (
        sheet["paid_fallback"] != PAID_FALLBACK
    ):
        raise SystemExit("Cloud/paid fallback must be FORBIDDEN")

    guardrails = e16_executor_guardrails(arm, paths)
    if sheet["maximum_calls"] != guardrails.max_calls:
        raise SystemExit(
            f"Guardrail mismatch: sheet {sheet['maximum_calls']} != "
            f"computed {guardrails.max_calls}"
        )
    if sheet["cache_path"] != arm.cache_path:
        raise SystemExit("Sheet cache_path does not match the arm design")
    if guardrails.max_calls != e16_execution_config(arm).max_calls:
        raise SystemExit("Executor ceiling differs from the arm ceiling")

    tasks = load_e16_tasks()
    if [task.id for task in tasks] != list(sheet["tasks"]):
        raise SystemExit("Task set is not exactly T6")

    # The cache key includes default_max_tokens: attempt 1 ran with the
    # from_env default, so any other value would make every preserved key
    # unrecognisable and the recovery would refuse (never silently
    # re-key the preserved cache).
    env_max_tokens = os.environ.get("EVOAGENT_LLM_MAX_TOKENS")
    if env_max_tokens and int(env_max_tokens) != ATTEMPT1_DEFAULT_MAX_TOKENS:
        raise SystemExit(
            f"EVOAGENT_LLM_MAX_TOKENS={env_max_tokens} != attempt-1 "
            f"value {ATTEMPT1_DEFAULT_MAX_TOKENS}; cache keys include "
            "default_max_tokens, so the recovery would refuse every "
            "preserved entry."
        )

    # Isolation: the recovery writes only inside the arm's own E16
    # directory and never inside a protected historical directory.
    try:
        b2.assert_isolated_paths(
            paths, root=ROOT, protected_dirs=E16_PROTECTED_OUTPUT_DIRS
        )
    except RuntimeError as exc:
        raise SystemExit(f"Output isolation check failed: {exc}") from exc

    # Offline design verification (zero provider calls, fail closed).
    # The offline audit needs the attempt's LLM settings to shape cache
    # keys; they are rebuilt below from the executor the real run will
    # use (from_env defaults, identical to attempt 1).
    evidence = load_e16_recovery_evidence(ROOT)
    executor = LLMExecutor.from_env(execution=guardrails)
    ensure_loopback_provider(executor.settings.base_url)
    if executor.settings.base_url != ENDPOINT:
        raise SystemExit(
            f"Executor endpoint mismatch: {executor.settings.base_url}"
        )
    if executor.settings.default_max_tokens != ATTEMPT1_DEFAULT_MAX_TOKENS:
        raise SystemExit(
            f"LLM settings default_max_tokens "
            f"{executor.settings.default_max_tokens} != attempt-1 value "
            f"{ATTEMPT1_DEFAULT_MAX_TOKENS}; cache keys would not match "
            "the preserved cache."
        )
    env_model = os.environ.get("EVOAGENT_LLM_MODEL")
    if env_model and env_model != arm.model:
        raise SystemExit(
            f"EVOAGENT_LLM_MODEL={env_model!r} != {arm.arm_id} model "
            f"{arm.model!r}; never silently substitute a model"
        )

    audit = offline_replay_audit(evidence, settings=executor.settings)
    plan = check_recovery_safety(evidence, audit)
    print(
        f"{arm.arm_id} recovery audit: {plan.missing_evaluations} missing "
        f"evaluations (generations {plan.generations_with_misses}); "
        f"{plan.planned_new_calls} planned new calls, planned maximum "
        f"{plan.planned_maximum_calls} of {plan.budget_remaining_before} "
        "remaining under the never-reset ceiling",
        flush=True,
    )

    authorization = {
        "granted": True,
        "session_date": datetime.now(timezone.utc).isoformat(),
        "confirmation_string": E16_RECOVERY_CONFIRMATION,
        "user_confirmation_received": E16_RECOVERY_USER_CONFIRMATION_RECEIVED,
        "requirement": (
            "Explicit per-session confirmation of the exact E16 "
            f"llama3_2 recovery sheet in {RECOVERY_SHEET}."
        ),
        "sheet": RECOVERY_SHEET,
        "batch": E16_AUTHORIZATION_BATCH,
        "experiment": E16_BATCH,
        "parent_sheet_section": E16_SHEET_SECTION,
        "arm_id": arm.arm_id,
        "model": arm.model,
        "original_attempt": "§24 B6 E16 llama3_2 (INCOMPLETE)",
        "arm_ceiling": guardrails.max_calls,
    }

    report = run_e16_recovery(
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
        f"  selection invariance: "
        f"{report['recovery']['selection_invariance']['evidence'][:80]}…",
        flush=True,
    )
    print(
        f"  preserved: failure.json md5 {failure_md5[:12]}..., "
        "config.json unchanged, 51 original cache entries unchanged",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
