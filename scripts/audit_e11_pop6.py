#!/usr/bin/env python3
"""Offline e11_pop_6 audit — read-only, ZERO provider calls.

Pre-recovery state: loads the attempt-1 evidence (config.json,
failure.json, preserved cache), replays the evolution deterministically
against the cache, and prints the recovery-audit answers with
provenance labels (PROVEN / RECONSTRUCTED / UNKNOWN).

Post-recovery state (result.json exists): reports the attempt-1 facts
from the preserved failure.json together with the §15 recovery outcome
from result.json. Never writes, never executes anything, never contacts
the provider — safe to run in any session.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.experiments.e11_pop6_recovery import (  # noqa: E402
    E11_POP6_ARM_ID,
    RecoveryRefused,
    audit_answers,
    check_recovery_safety,
    load_e11_pop6_evidence,
    offline_replay_audit,
)
from evoagent.experiments.b3_batch import get_arm  # noqa: E402
from evoagent.llm.config import LLMSettings  # noqa: E402


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def print_recovered_state(paths) -> int:
    failure = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    result = json.loads(paths.result_path.read_text(encoding="utf-8"))
    stats = failure["llm_execution"]
    event = stats["failure_events"][0]
    combined = result["llm_execution_combined"]

    print("=== e11_pop_6 audit (offline, zero provider calls) ===")
    print("state: RECOVERED — result.json exists (§15 executed)")
    print("--- attempt-1 evidence (preserved failure.json, PROVEN) ---")
    print(
        f"attempt-1: {stats['successful_calls']} ok / "
        f"{stats['failed_calls']} failed / "
        f"{stats['budget_used_calls']} of {stats['budget_max_calls']} used"
    )
    print(
        f"historical failure: {event['error_class']} "
        f"'{event['message']}' attempt {event['attempt']} "
        f"@ {event['timestamp']} (retries {stats['retries']})"
    )
    print(
        "missing evaluation (reconstructed pre-recovery): generation 2 "
        "(final), agent_002, struct_001, key 222e492bd3292bbe..."
    )
    print("--- §15 recovery outcome (result.json) ---")
    print(f"status: {result['status']}")
    print(
        f"recovery run: {combined['recovery_run_successful_calls']} new ok / "
        f"{combined['this_run_failed_calls']} failed; "
        f"this-run cache {result['llm_execution']['cache_hits']} hits / "
        f"{result['llm_execution']['cache_misses']} misses"
    )
    print(
        f"combined: {combined['successful_calls']} ok / "
        f"{combined['failed_calls']} failed "
        f"(historical {combined['historical_failed_calls']}) — "
        f"{combined['budget_used_calls']}/{combined['budget_max_calls']} "
        f"used, {combined['budget_remaining']} remaining"
    )
    print(
        "fitness progression: "
        + " | ".join(
            f"gen{e['generation']} best={e['best_fitness']:.4f} "
            f"mean={e['average_fitness']:.4f}"
            for e in result["fitness_progression"]
        )
    )
    print("--- preservation ---")
    print(f"failure.json md5: {_md5(paths.failure_path)} (attempt-1 baseline)")
    print(f"config.json md5:  {_md5(paths.config_path)} (attempt-1 baseline)")
    cache = json.loads(paths.cache_path.read_text(encoding="utf-8"))
    print(
        f"cache: {len(cache)} entries "
        f"(attempt-1 baseline 71 + 1 recovered), md5 {_md5(paths.cache_path)}"
    )
    print("---")
    print(
        "READ-ONLY AUDIT: nothing was executed (this script never "
        "executes anything, provider calls: 0)."
    )
    return 0


def main() -> int:
    arm = get_arm(E11_POP6_ARM_ID)
    paths_dir = ROOT / arm.output_dir
    result_path = paths_dir / "result.json"
    if result_path.exists():
        from evoagent.experiments import b2_baselines as b2

        paths = b2.RunPaths.build(paths_dir, arm.cache_name or "x")
        return print_recovered_state(paths)

    try:
        evidence = load_e11_pop6_evidence(ROOT)
    except RecoveryRefused as exc:
        print(f"e11_pop_6 audit refused: {exc}")
        return 1
    audit = offline_replay_audit(
        evidence, settings=LLMSettings.from_env()
    )
    plan = check_recovery_safety(evidence, audit)
    answers = audit_answers(evidence, audit, plan)

    print("=== e11_pop_6 recovery audit (offline, zero provider calls) ===")
    print(
        f"attempt-1: {plan.prior_successful_calls} ok / "
        f"{plan.prior_failed_calls} failed / "
        f"{plan.prior_budget_used} of {plan.budget_max_calls} used, "
        f"remaining {plan.budget_remaining_before}"
    )
    print(
        f"replay: {audit.engine_lookups} engine lookups, "
        f"{audit.engine_hits} hits, {len(audit.misses)} misses, "
        f"progression bit-exact: {audit.progression_exact_match}, "
        f"probe cached: {audit.probe_cached}"
    )
    print(
        f"missing: generation {plan.missing.generation} "
        f"{plan.missing.agent_id} / {plan.missing.task_id} "
        f"key={plan.missing.cache_key[:16]}..."
    )
    print(
        f"planned new calls: {plan.planned_new_calls} "
        f"(expected budget after success: "
        f"{plan.expected_budget_used_after}/{plan.budget_max_calls})"
    )
    print("---")
    for question, answer in answers.items():
        value = answer["value"]
        if isinstance(value, dict):
            value = json.dumps(value, sort_keys=True)
        print(f"{question}: {value}")
        print(f"  provenance: {answer['provenance']}")
        print(f"  evidence: {answer['evidence']}")
    print("---")
    print("RECOVERY NOT EXECUTED (this script never executes anything).")
    print("Execution requires a fresh §15 confirmation in the session")
    print("that runs scripts/run_e11_pop6_recovery.py.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
