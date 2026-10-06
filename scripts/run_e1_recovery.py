#!/usr/bin/env python3
"""E1 recovery driver — PREPARED, NOT EXECUTED without fresh authorization.

Reconstructs the AUTHORIZED_RUN_FAILED E1 study from preserved caches
under the original 669-call budget (never reset). Only the pending baseline
(+ small allowances for any non-cached historical key) may consume new
provider calls.

This script is intentionally not run by engineering-only sessions. Running
it is a real-LLM execution and requires a fresh explicit recovery
authorization sheet in the current session (docs/authorization.md).
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.benchmarks.loader import load_benchmark, validate_benchmark
from evoagent.experiments.e1_recovery import (
    E1RecoveryManifest,
    assert_recovery_within_budget,
    build_recovery_manifest,
    combined_execution_stats,
    default_recovery_planned_calls,
    seed_executor_from_manifest,
)
from evoagent.experiments.pilot import ensure_loopback_provider
from evoagent.experiments.research import (
    BaselineConfig,
    ResearchExperimentConfig,
    build_research_llm_guardrails,
    run_research_experiment,
)
from evoagent.experiments.runner_support import validate_execution_stats

OUTPUT_DIR = ROOT / "results" / "final" / "e1_research_fresh"
RESULT_PATH = OUTPUT_DIR / "result.json"
MANIFEST_PATH = OUTPUT_DIR / "e1_recovery_manifest.json"
CACHE_TEMPLATE = "results/final/e1_research_fresh/e1_cache.json"

TASK_IDS = [
    "instr_001", "instr_002", "instr_003",
    "reas_001", "reas_002", "reas_003",
    "struct_001", "struct_002", "struct_003",
    "ver_001", "ver_002", "ver_003",
    "plan_001", "plan_002", "plan_003",
    "code_001", "code_002", "code_003",
]

MAX_BUDGET = 669
SEEDS = [42, 43, 44]

# Hard gate for the §10 E1 recovery sheet. The recovery executed once on
# 2026-09-27 (COMPLETED_VIA_RECOVERY, results/final/e1_research_fresh/
# result.json); the gate is closed again and ships closed. Flipping it is
# only valid together with typing RECOVERY_CONFIRMATION into
# RECOVERY_SESSION_CONFIRMATION_RECEIVED in that same session.
RECOVERY_AUTHORIZATION_GRANTED = False

# Cleared while no authorization session is open. The historical typed
# receipt lives in the result.json authorization block, never here, so
# closing the gate never destroys evidence.
RECOVERY_SESSION_CONFIRMATION_RECEIVED = ""

RECOVERY_CONFIRMATION = (
    "I authorize this exact E1 recovery execution described in "
    "results/final/e1_research_fresh/e1_recovery_manifest.json. This is "
    "recovery of the previously authorized E1 experiment, not a new "
    "research design and not a full rerun. Provider: local Ollama only; "
    "Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: "
    "full T18 (18 tasks); Population: 4; Generations: 3; Seeds: 42, 43, 44. "
    "Preserved seed caches reused exactly as they currently exist "
    "(e1_cache_seed_42.json, e1_cache_seed_43.json, e1_cache_seed_44.json) "
    "and not modified, overwritten, merged, or replaced. Recovered "
    "accounting: successful calls 396 proven; historical failed calls 1 "
    "proven; conservative pre-charged budget usage 399; original maximum "
    "total budget 669; conservative remaining budget 270. Historical retry "
    "count UNKNOWN - not fabricated. Historical HTTP 500 preserved as "
    "historical execution evidence. The historical partial E1 attempt is "
    "NOT a completed research result. Recovery may: replay/reconstruct the "
    "completed seed 42/43/44 evolution from preserved caches, execute the "
    "missing manual BaselineConfig evaluation, generate the final validated "
    "E1 result, record recovery statistics, preserve historical failure "
    "metadata. Baseline: manual BaselineConfig, once globally; expected new "
    "baseline work 18 task evaluations. Mutation independent; rate 0.2; "
    "crossover false; diversity recording true; diversity preservation "
    "false; lineage recording true; elite count 1; timeout 60 seconds; "
    "maximum retries 2; cache ON; per-seed cache isolation preserved; "
    "baseline cache e1_cache_baseline.json. Output: "
    "results/final/e1_research_fresh/. Total E1 accounting MUST remain "
    "<= 669 calls. Cloud fallback FORBIDDEN; paid API fallback FORBIDDEN. "
    "No budget reset; no retry of the historical HTTP 500; no modification "
    "of preserved seed caches; no invented retry/latency/token telemetry; "
    "validate_execution_stats not weakened; recovered budget not exceeded. "
    "I authorize this exact E1 recovery execution."
)

SEED_CACHE_NAMES = (
    "e1_cache_seed_42.json",
    "e1_cache_seed_43.json",
    "e1_cache_seed_44.json",
)


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def _protect_seed_caches() -> tuple[dict[str, str], dict[str, int]]:
    """Snapshot seed-cache content and make them read-only for the run."""
    snapshot: dict[str, str] = {}
    modes: dict[str, int] = {}
    for name in SEED_CACHE_NAMES:
        path = OUTPUT_DIR / name
        if not path.exists():
            raise SystemExit(f"Missing preserved seed cache: {name}")
        snapshot[name] = _md5(path)
        modes[name] = path.stat().st_mode & 0o777
        os.chmod(path, 0o444)
    return snapshot, modes


def _assert_seed_caches_unchanged(snapshot: dict[str, str]) -> dict[str, str]:
    """Fail closed if any preserved seed cache was touched; return digests."""
    after: dict[str, str] = {}
    changed: list[str] = []
    for name, expected in snapshot.items():
        path = OUTPUT_DIR / name
        if not path.exists():
            changed.append(name)
            continue
        after[name] = _md5(path)
        if after[name] != expected:
            changed.append(name)
    if changed:
        raise SystemExit(
            f"Preserved seed caches were modified during recovery: {changed}"
        )
    return after


def _restore_seed_cache_modes(modes: dict[str, int]) -> None:
    for name, mode in modes.items():
        path = OUTPUT_DIR / name
        if path.exists():
            os.chmod(path, mode)


def _load_manifest() -> E1RecoveryManifest:
    if not MANIFEST_PATH.exists():
        raise SystemExit(
            f"Missing recovery manifest: {MANIFEST_PATH}. "
            "Run scripts/prepare_e1_recovery.py first (offline)."
        )
    raw = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    raw.pop("planned_recovery_calls", None)
    raw.pop("recovery_execution", None)
    return E1RecoveryManifest.model_validate(raw)


def main() -> int:
    if not RECOVERY_AUTHORIZATION_GRANTED:
        raise SystemExit(
            "E1 recovery is PREPARED / NOT EXECUTED. "
            "Set RECOVERY_AUTHORIZATION_GRANTED only after a fresh "
            "explicit recovery authorization in this session."
        )

    if RECOVERY_SESSION_CONFIRMATION_RECEIVED.strip() != RECOVERY_CONFIRMATION:
        raise SystemExit(
            "E1 recovery confirmation mismatch: the exact §10 string was "
            "not received in this session."
        )

    if RESULT_PATH.exists():
        raise SystemExit(f"Refusing to overwrite existing artifact: {RESULT_PATH}")

    manifest = _load_manifest()
    if manifest.classification != "AUTHORIZED_RUN_FAILED":
        raise SystemExit(
            f"Unexpected classification: {manifest.classification}"
        )
    if manifest.conservative_remaining_budget is None:
        raise SystemExit(
            "Conservative remaining budget is UNKNOWN; refusing recovery"
        )
    if manifest.conservative_remaining_budget <= 0:
        raise SystemExit("No remaining budget under the original ceiling")

    planned = default_recovery_planned_calls(manifest)
    assert_recovery_within_budget(manifest, planned_new_calls=planned)

    ensure_loopback_provider("http://localhost:11434/v1")

    tasks = load_benchmark("benchmarks/research_tasks.yaml")
    validate_benchmark(tasks)
    if len(tasks) != 18:
        raise SystemExit(f"Expected T18, got {len(tasks)}")

    guardrails = build_research_llm_guardrails(
        tasks_count=18,
        population_size=4,
        generations=3,
        cache_path=CACHE_TEMPLATE,
        runs=3,
        baseline_evaluations=1,
    )
    if guardrails.max_calls != MAX_BUDGET:
        raise SystemExit(
            f"Guardrail mismatch: {guardrails.max_calls} != {MAX_BUDGET}"
        )

    config = ResearchExperimentConfig(
        benchmark_path="benchmarks/research_tasks.yaml",
        seed=42,
        runs=3,
        population_size=4,
        generations=3,
        mutation_rate=0.2,
        tournament_size=3,
        elite_count=1,
        temperature_min=0.0,
        temperature_max=1.0,
        mutation_strategy="independent",
        record_diversity=True,
        record_lineage=True,
        crossover_enabled=False,
        model="qwen2.5:1.5b",
        baseline=BaselineConfig(),
        llm=guardrails,
    )

    executor = LLMExecutor.from_env(execution=guardrails)
    ensure_loopback_provider(executor.settings.base_url)

    historical_block = seed_executor_from_manifest(executor, manifest)

    print("E1 recovery starting:", flush=True)
    print(
        f"  prior budget charged (conservative): "
        f"{manifest.prior_budget_used_conservative}/"
        f"{manifest.max_budget_calls}",
        flush=True,
    )
    print(
        f"  prior point estimate: {manifest.prior_budget_used} "
        f"(reserve {manifest.prior_accounting_reserve})",
        flush=True,
    )
    print(f"  planned new calls (max): {planned}", flush=True)
    print(f"  pending: {manifest.pending_phases}", flush=True)

    # Preserved seed caches are evidence: freeze them for the whole run.
    snapshot, modes = _protect_seed_caches()
    try:
        started = time.perf_counter()
        report = run_research_experiment(
            config=config,
            executor=executor,
            model="qwen2.5:1.5b",
            environment={},
            result_path=None,
        )
        wall_seconds = time.perf_counter() - started

        recovery_stats = executor.execution_stats()
        validate_execution_stats(recovery_stats, error_type=RuntimeError)

        final_stats = combined_execution_stats(recovery_stats, manifest)
        if final_stats["budget_used_calls"] > MAX_BUDGET:
            raise SystemExit("Budget exceeds sheet maximum (669)")

        # Replay integrity: every evolution/probe call must have been a
        # cache hit. Only the pending baseline (18 tasks) may miss.
        if recovery_stats["cache_misses"] != 18:
            raise SystemExit(
                "Replay was not cache-only: expected 18 cache misses "
                f"(baseline), got {recovery_stats['cache_misses']}"
            )
        if recovery_stats["cache_hits"] < 396:
            raise SystemExit(
                "Replay did not reuse the preserved caches: expected >=396 "
                f"cache hits, got {recovery_stats['cache_hits']}"
            )

        baseline_cache = OUTPUT_DIR / "e1_cache_baseline.json"
        if not baseline_cache.exists():
            raise SystemExit("Baseline cache missing after recovery")
        baseline_entries = json.loads(
            baseline_cache.read_text(encoding="utf-8")
        )
        if len(baseline_entries) != 18:
            raise SystemExit(
                "Baseline cache should hold 18 entries, "
                f"got {len(baseline_entries)}"
            )

        after_snapshot = _assert_seed_caches_unchanged(snapshot)
    finally:
        _restore_seed_cache_modes(modes)

    report["metadata"]["llm_execution_pre_baseline"] = report[
        "metadata"
    ].get("llm_execution")
    report["metadata"]["llm_execution"] = final_stats

    # Recovery-run view (this-run counters only): this is the stats object
    # validate_execution_stats is entitled to judge. The combined view
    # keeps the historical failed call and must never be re-validated as
    # if it were a fresh run.
    recovery_run_view = {
        key: value
        for key, value in final_stats.items()
        if key
        not in (
            "historical_failed_calls_conservative",
            "prior_budget_used_conservative",
            "prior_accounting_reserve_calls",
            "accounting_note",
            "recovery_run_successful_calls",
        )
    }
    recovery_run_view["failed_calls"] = 0
    recovery_run_view["recovery_run_successful_calls"] = int(
        recovery_stats["recovery_run_successful_calls"]
    )
    validate_execution_stats(recovery_run_view, error_type=RuntimeError)
    report["metadata"]["llm_execution_recovery_run"] = recovery_run_view
    report["metadata"]["llm_execution_validation"] = {
        "validated_recovery_run_stats": True,
        "recovery_run_failed_calls": 0,
        "historical_failed_calls_preserved_in_combined_view": (
            manifest.prior_failed_calls
        ),
        "note": (
            "validate_execution_stats is applied to the recovery-run stats "
            "(failed_calls=0). The combined llm_execution view deliberately "
            "keeps the historical failed call and must not be re-validated "
            "as if it were a fresh run."
        ),
    }

    report["metadata"]["status"] = "COMPLETED_VIA_RECOVERY"
    report["metadata"]["experiment"] = "E1"
    report["metadata"]["batch"] = "B1"
    report["metadata"]["recovery"] = historical_block
    report["metadata"]["recovery"]["manifest_status_at_execution_start"] = (
        historical_block["recovery_status"]
    )
    report["metadata"]["recovery"]["recovery_status"] = "EXECUTED"
    report["metadata"]["recovery"]["executed_at"] = report["timestamp"]
    report["metadata"]["recovery_manifest"] = str(
        MANIFEST_PATH.relative_to(ROOT)
    )
    report["metadata"]["recovery_integrity"] = {
        "seed_cache_md5_before": snapshot,
        "seed_cache_md5_after": after_snapshot,
        "seed_caches_unmodified": True,
        "cache_hits": recovery_stats["cache_hits"],
        "cache_misses": recovery_stats["cache_misses"],
        "cache_misses_expected": 18,
        "cache_miss_phase": "baseline_only",
        "planned_recovery_calls": planned,
        "conservative_remaining_before": (
            manifest.conservative_remaining_budget
        ),
        "historical_retry_count": "UNKNOWN_NOT_FABRICATED",
        "historical_http_500": manifest.historical_attempt_failures[
            0
        ].model_dump()
        if manifest.historical_attempt_failures
        else None,
        "historical_partial_attempt_is_completed_result": False,
    }
    report["metadata"]["authorization"] = {
        "granted": True,
        "session_date": datetime.now(timezone.utc).isoformat(),
        "confirmation_string": RECOVERY_CONFIRMATION,
        "requirement": (
            "Fresh explicit recovery authorization; original sheet budget "
            "669 never reset."
        ),
    }
    report["metadata"]["cost_convention"] = {
        "provider_monetary_cost": "not_applicable_local_ollama",
        "local_execution_cost": "not_measured",
        "wall_clock_seconds": wall_seconds,
    }

    with RESULT_PATH.open("w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)

    print("E1 RECOVERY COMPLETED", flush=True)
    print(f"  result: {RESULT_PATH}", flush=True)
    print(
        f"  combined calls: {final_stats['successful_calls']} ok / "
        f"{final_stats['failed_calls']} failed "
        f"(historical {final_stats['historical_failed_calls']}, "
        f"recovery {final_stats['recovery_run_failed_calls']})",
        flush=True,
    )
    print(
        f"  budget: {final_stats['budget_used_calls']}/"
        f"{final_stats['budget_max_calls']}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
