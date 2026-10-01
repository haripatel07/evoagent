#!/usr/bin/env python3
"""Authorized E8 follow-up arm runner (batch E8_FOLLOWUP: diversity preservation OFF vs ON, seed 43).

PREPARED / NOT AUTHORIZED / NOT EXECUTED. Nothing here has ever run:
the gate below is closed and the exact confirmation string in
``docs/authorization.md`` has never been typed in a session.

One driver for both E8 follow-up arms; ``--arm`` selects it. Nothing
runs without **both**:

1. the batch gate ``E8_FOLLOWUP_AUTHORIZATION_GRANTED = False`` (closed), and
2. ``E8_FOLLOWUP_USER_CONFIRMATION_RECEIVED`` matching the exact
   confirmation string in ``docs/authorization.md`` byte-for-byte.

and never while ``PYTEST_CURRENT_TEST`` is set (exit code 3): a test
harness must never be able to execute an arm.

Batch structure (see ``e8_followup``):

* ``e8_followup_ctrl_off`` — control, ``diversity_preservation=false``,
  fresh run in ``results/final/e8_preservation_followup/control_off/``;
* ``e8_followup_treat_on`` — treatment, ``diversity_preservation=true``
  (threshold 0.5, immigrant rate 0.25), fresh run in
  ``results/final/e8_preservation_followup/treatment_on/``.

The only intended variable between the arms is diversity preservation;
each arm carries its own ceiling (75, expected 60) and its own isolated
cache. The original E8 results and the blocked B3 arm ``e8_arm_b`` are
never reused as research results.

Local Ollama loopback only; no cloud or paid fallback; no model pulls;
E0/E1/E2/E4/B3/E8 artifacts and caches are never touched.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    B3_PROTECTED_OUTPUT_DIRS,
    CLOUD_FALLBACK,
    ENDPOINT,
    MODEL,
    PAID_FALLBACK,
    arm_experiment_config,
    arm_guardrails,
    arm_sheet,
    load_t6_tasks,
    run_b3_arm,
)
from evoagent.experiments.e8_followup import (
    E8_FOLLOWUP_ARMS,
    E8_FOLLOWUP_BATCH,
    E8_FOLLOWUP_COMBINED_MAX_CALLS,
    E8_FOLLOWUP_CONFIRMATION,
    E8_FOLLOWUP_RESEARCH_QUESTION,
    assert_e8_isolation as assert_e8_followup_isolation,
    e8_followup_assert_no_overwrite,
    get_e8_followup_arm,
)
from evoagent.experiments.pilot import ensure_loopback_provider

# Hard gate for batch E8_FOLLOWUP. Flipping this is only valid together
# with an explicit in-session confirmation of the exact confirmation
# string below.
#
# PREPARED / NOT GRANTED: this gate has never been True. Reopening it
# requires a new in-session confirmation of E8_FOLLOWUP_CONFIRMATION;
# "continue" is not authorization.
E8_FOLLOWUP_AUTHORIZATION_GRANTED = False

# Verbatim confirmation received in the authorizing session; empty until
# the user types the exact confirmation string in the session that
# executes.
E8_FOLLOWUP_USER_CONFIRMATION_RECEIVED = """I authorize this exact E8 follow-up batch (diversity preservation OFF vs ON, both arms fresh runs, seed 43 replication): Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T6 exactly (instr_001, reas_001, struct_001, ver_001, plan_001, code_001) from benchmarks/research_tasks.yaml; Shared defaults for both arms: population 4, generations 3, seed 43, tournament 3, elite count 1, mutation strategy independent at rate 0.2, crossover false, diversity recording true, lineage recording true, timeout 60 seconds, retries 2, cache ON at a fresh isolated per-arm file, temperature range 0.0-1.0, cloud fallback FORBIDDEN, paid fallback FORBIDDEN. Two arms, each with its own isolated output directory and cache, and no historical B3, E5, or E8 artifact used as a substitute: E8 follow-up control diversity preservation OFF -> results/final/e8_preservation_followup/control_off/ (cache results/final/e8_preservation_followup/control_off/e8_followup_control_off_cache.json), maximum 75, expected 60; E8 follow-up treatment diversity preservation ON with diversity_threshold 0.5 and immigrant_rate 0.25 -> results/final/e8_preservation_followup/treatment_on/ (cache results/final/e8_preservation_followup/treatment_on/e8_followup_treatment_on_cache.json), maximum 75, expected 60. Combined enforced maximum for E8 follow-up: 150 provider calls (expected 120); no arm may exceed its own ceiling. Research question RQ-S4: Does preserving population diversity improve evolutionary search? Experiment purpose EXP-D: Diversity — does diversity affect convergence? The only intended variable between the arms is diversity preservation (OFF vs ON); model, benchmark, tasks, seed, population, generations, mutation, crossover, elite count, evaluator, fitness definition, timeout and retries are identical. No cloud or paid fallback is permitted. E0, E1, E2 and E4 results and caches are never reused, modified or overwritten; the original E8 results (results/final/e8_preservation/control_off/ and treatment_on/) are never reused, modified or overwritten; the blocked B3 e8_arm_b arm is never used as a research result."""



def _refuse(arm, reason: str, code: int = 1) -> int:
    print(f"{arm.arm_id}: NOT EXECUTED — {reason}", flush=True)
    sheet = arm_sheet(arm)
    print(
        f"  sheet: experiment={sheet['experiment']} "
        f"status={sheet['status']} "
        f"maximum_calls={sheet['maximum_calls']} "
        f"expected_calls={sheet['expected_calls']}",
        flush=True,
    )
    print(f"  output: {sheet['output']}", flush=True)
    print(f"  cache: {sheet['cache_path']}", flush=True)
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one authorized E8 follow-up arm")
    parser.add_argument(
        "--arm",
        required=True,
        choices=sorted(arm.arm_id for arm in E8_FOLLOWUP_ARMS),
        help="E8 follow-up arm id: e8_followup_ctrl_off (control) or e8_followup_treat_on (treatment)",
    )
    args = parser.parse_args(argv)
    arm = get_e8_followup_arm(args.arm)

    if not E8_FOLLOWUP_AUTHORIZATION_GRANTED:
        return _refuse(
            arm,
            "E8 FOLLOW-UP PREPARED / NOT AUTHORIZED / NOT EXECUTED — batch gate "
            "closed; run only after the exact confirmation string in "
            "docs/authorization.md is confirmed in this session.",
        )

    if E8_FOLLOWUP_USER_CONFIRMATION_RECEIVED.strip() != E8_FOLLOWUP_CONFIRMATION:
        raise SystemExit(
            "E8 follow-up confirmation mismatch: the exact confirmation "
            "string was not received in this session."
        )

    # Test harnesses must never reach execution.
    if os.environ.get("PYTEST_CURRENT_TEST"):
        print(
            f"{arm.arm_id}: NOT EXECUTED — PYTEST_CURRENT_TEST is set; "
            "production drivers refuse to execute under a test harness.",
            flush=True,
        )
        return 3

    sheet = arm_sheet(arm)
    sheet["batch"] = E8_FOLLOWUP_BATCH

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
    if config.diversity_preservation != arm.diversity_preservation:
        raise SystemExit(
            "Config/ArmSpec diversity_preservation mismatch — the only "
            "intended variable must be exact."
        )

    assert_e8_followup_isolation(ROOT)
    e8_followup_assert_no_overwrite(ROOT, arm.arm_id)

    paths = b2.RunPaths.build(ROOT / arm.output_dir, arm.cache_name)
    b2.assert_isolated_paths(
        paths, root=ROOT, protected_dirs=B3_PROTECTED_OUTPUT_DIRS
    )

    if paths.failure_path.exists():
        return _refuse(
            arm,
            "a previous attempt recorded failure.json; E8 follow-up resumes "
            "are not prepared or authorized — a fresh authorization is "
            "required (the original ceiling never resets).",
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
        tasks=load_t6_tasks(),
        sheet=sheet,
        authorization={
            "granted": True,
            "session_date": datetime.now(timezone.utc).isoformat(),
            "confirmation_string": E8_FOLLOWUP_CONFIRMATION,
            "user_confirmation_received": E8_FOLLOWUP_USER_CONFIRMATION_RECEIVED,
            "requirement": (
                "Explicit per-session confirmation of the exact E8 "
                "follow-up sheet in docs/authorization.md."
            ),
            "batch": E8_FOLLOWUP_BATCH,
            "batch_ceiling": E8_FOLLOWUP_COMBINED_MAX_CALLS,
            "research_question": E8_FOLLOWUP_RESEARCH_QUESTION,
        },
        root=ROOT,
        batch=E8_FOLLOWUP_BATCH,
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
    diversity = report.get("diversity") or []
    for entry in diversity:
        print(
            f"  gen {entry['generation']}: diversity="
            f"{entry['diversity']} triggered="
            f"{entry['preservation_triggered']} immigrants="
            f"{entry['immigrant_count']}",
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

