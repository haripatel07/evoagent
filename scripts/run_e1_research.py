#!/usr/bin/env python3
"""Authorized E1 primary RQ-1 controlled research experiment (B1) — FRESH RUN.

Executes only under the exact user-confirmed authorization sheet.
Local Ollama loopback only; no cloud/paid fallback.

This is a fresh E1 research run. The previous partial E1 attempt is not
being resumed or counted as a completed experiment. Its cache files are
preserved separately as incident evidence under
results/final/e1_partial_2026-09-22/ (and left in place under
results/final/e1_research/). None of those caches may be used here.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.benchmarks.loader import load_benchmark, validate_benchmark
from evoagent.experiments.pilot import ensure_loopback_provider
from evoagent.experiments.research import (
    BaselineConfig,
    ResearchExperimentConfig,
    _baseline_cache_path,
    _seed_cache_path,
    build_research_llm_guardrails,
    run_research_experiment,
)
from evoagent.experiments.runner_support import validate_execution_stats

OUTPUT_DIR = ROOT / "results" / "final" / "e1_research_fresh"
RESULT_PATH = OUTPUT_DIR / "result.json"
CACHE_TEMPLATE = "results/final/e1_research_fresh/e1_cache.json"
# Partial-attempt locations (evidence only; never read as cache here).
PARTIAL_DIR = ROOT / "results" / "final" / "e1_research"
PARTIAL_ARCHIVE = ROOT / "results" / "final" / "e1_partial_2026-09-22"

TASK_IDS = [
    "instr_001", "instr_002", "instr_003",
    "reas_001", "reas_002", "reas_003",
    "struct_001", "struct_002", "struct_003",
    "ver_001", "ver_002", "ver_003",
    "plan_001", "plan_002", "plan_003",
    "code_001", "code_002", "code_003",
]

AUTHORIZATION_SHEET = {
    "provider": "local Ollama only",
    "endpoint": "http://localhost:11434/v1",
    "model": "qwen2.5:1.5b",
    "benchmark": "full T18 (benchmarks/research_tasks.yaml, 18 tasks)",
    "tasks": TASK_IDS,
    "population": 4,
    "generations": 3,
    "seeds": [42, 43, 44],
    "mutation_strategy": "independent",
    "mutation_rate": 0.2,
    "crossover": False,
    "diversity_recording": True,
    "diversity_preservation": False,
    "lineage_recording": True,
    "elite_count": 1,
    "maximum_calls": 669,
    "timeout_seconds": 60,
    "maximum_retries": 2,
    "cache": True,
    "cache_policy": (
        "isolated cache per seed plus separate baseline cache: "
        "e1_cache_seed_42.json, e1_cache_seed_43.json, "
        "e1_cache_seed_44.json, e1_cache_baseline.json"
    ),
    "cache_files": [
        "results/final/e1_research_fresh/e1_cache_seed_42.json",
        "results/final/e1_research_fresh/e1_cache_seed_43.json",
        "results/final/e1_research_fresh/e1_cache_seed_44.json",
        "results/final/e1_research_fresh/e1_cache_baseline.json",
    ],
    "output": "results/final/e1_research_fresh/",
    "fresh_run": True,
    "previous_attempt": (
        "PARTIALLY EXECUTED / ABANDONED AS PRIMARY RESEARCH EVIDENCE; "
        "caches preserved at results/final/e1_research/ and "
        "results/final/e1_partial_2026-09-22/; not resumed; not counted "
        "toward this budget"
    ),
    "baseline": "manual BaselineConfig evaluated once globally under the same study",
    "purpose": "primary RQ-1 controlled research experiment",
    "cloud_fallback": "FORBIDDEN",
    "paid_fallback": "FORBIDDEN",
}

CONFIRMATION = (
    "I authorize this exact E1 primary RQ-1 controlled research experiment: "
    "Provider: local Ollama only; Endpoint: http://localhost:11434/v1; "
    "Model: qwen2.5:1.5b; Benchmark: full T18 (18 tasks); "
    "Population: 4; Generations: 3; Seeds: 42, 43, 44; "
    "Mutation strategy: independent; Mutation rate: 0.2; Crossover: false; "
    "Diversity recording: true; Diversity preservation: false; "
    "Lineage recording: true; Elite count: 1; Maximum calls: 669; "
    "Timeout: 60 seconds; Maximum retries: 2; Cache: ON; "
    "Cache policy: isolated cache per seed plus separate baseline cache "
    "(e1_cache_seed_42.json, e1_cache_seed_43.json, e1_cache_seed_44.json, "
    "e1_cache_baseline.json); Output: results/final/e1_research_fresh/; "
    "Baseline: manual BaselineConfig evaluated once globally under the same "
    "study; Purpose: primary RQ-1 controlled research experiment. "
    "No cloud or paid fallback is permitted. "
    "This is a fresh E1 research run. The previous partial E1 attempt is not "
    "being resumed or counted as a completed experiment. Its cache files are "
    "preserved separately as incident evidence. "
    "I authorize this exact configuration for E1 execution."
)

BENCHMARK_PATH = "benchmarks/research_tasks.yaml"

# Hard gate for the fresh E1 / B1 sheet (docs/authorization.md section 10).
# E1 completed via the authorized recovery driver, never through this fresh
# path, so this gate has never been opened. Flipping it is only valid
# together with an explicit in-session confirmation of the exact sheet
# below; result.json already exists, so the driver refuses to overwrite the
# protected artifact regardless.
E1_FRESH_AUTHORIZATION_GRANTED = False

E1_FRESH_USER_CONFIRMATION_RECEIVED = ""


def main() -> int:
    if not E1_FRESH_AUTHORIZATION_GRANTED:
        print(
            "e1_research_fresh: NOT EXECUTED by this invocation — gate "
            "E1_FRESH_AUTHORIZATION_GRANTED is False (E1 is COMPLETED_VIA_"
            "RECOVERY under §10; its result.json would also be refused as "
            "an overwrite). Run only after the exact §10 sheet in "
            "docs/authorization.md is confirmed in this session.",
            flush=True,
        )
        return 1

    if E1_FRESH_USER_CONFIRMATION_RECEIVED.strip() != CONFIRMATION:
        raise SystemExit(
            "e1_research_fresh confirmation mismatch: the exact §10 string "
            "was not received in this session."
        )

    if RESULT_PATH.exists():
        raise RuntimeError(
            f"Refusing to overwrite existing artifact: {RESULT_PATH}"
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    sheet = AUTHORIZATION_SHEET

    # Fresh-run invariants: never seed from partial-attempt caches.
    for stale_dir in (PARTIAL_DIR, PARTIAL_ARCHIVE):
        for name in (
            "e1_cache_seed_42.json",
            "e1_cache_seed_43.json",
            "e1_cache_seed_44.json",
            "e1_cache_baseline.json",
        ):
            target = OUTPUT_DIR / name
            if target.exists():
                raise RuntimeError(
                    f"Fresh cache path already populated: {target}"
                )
            _ = stale_dir / name  # evidence locations must never be copied here
    for expected in sheet["cache_files"]:
        path = ROOT / expected
        if path.exists():
            raise RuntimeError(
                f"Fresh cache file must start absent: {expected}"
            )

    # Application-level validation (no LLM call yet).
    ensure_loopback_provider(sheet["endpoint"])

    if sheet["cloud_fallback"] != "FORBIDDEN" or sheet["paid_fallback"] != "FORBIDDEN":
        raise RuntimeError("Cloud/paid fallback must be FORBIDDEN")
    if sheet["maximum_calls"] != 669:
        raise RuntimeError("Sheet maximum_calls must be exactly 669")
    if sheet["population"] != 4 or sheet["generations"] != 3:
        raise RuntimeError("Sheet population/generations mismatch")
    if sheet["seeds"] != [42, 43, 44]:
        raise RuntimeError("Sheet seeds mismatch")
    if (
        sheet["mutation_strategy"] != "independent"
        or sheet["mutation_rate"] != 0.2
        or sheet["crossover"] is not False
        or sheet["diversity_recording"] is not True
        or sheet["diversity_preservation"] is not False
        or sheet["lineage_recording"] is not True
        or sheet["elite_count"] != 1
        or sheet["timeout_seconds"] != 60
        or sheet["maximum_retries"] != 2
        or sheet["cache"] is not True
    ):
        raise RuntimeError("Sheet mutation/diversity/lineage/guardrail mismatch")

    tasks = load_benchmark(BENCHMARK_PATH)
    validate_benchmark(tasks)
    by_id = {t.id: t for t in tasks}
    if len(tasks) != 18:
        raise RuntimeError(f"Expected T18, got {len(tasks)} tasks")
    missing = [tid for tid in TASK_IDS if tid not in by_id]
    if missing:
        raise RuntimeError(f"Missing T18 task ids: {missing}")

    guardrails = build_research_llm_guardrails(
        tasks_count=18,
        population_size=4,
        generations=3,
        cache_path=CACHE_TEMPLATE,
        runs=3,
        baseline_evaluations=1,
    )
    if guardrails.max_calls != 669:
        raise RuntimeError(
            f"Guardrail mismatch: {guardrails.max_calls} != 669"
        )

    # Sheet cache files must match the runner's derivation rules.
    expected_files = (
        [_seed_cache_path(CACHE_TEMPLATE, seed) for seed in (42, 43, 44)]
        + [_baseline_cache_path(CACHE_TEMPLATE)]
    )
    if expected_files != sheet["cache_files"]:
        raise RuntimeError(
            f"Cache file derivation mismatch: {expected_files}"
        )

    config = ResearchExperimentConfig(
        benchmark_path=BENCHMARK_PATH,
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
        model=sheet["model"],
        baseline=BaselineConfig(),
        llm=guardrails,
    )
    if config.run_seeds != [42, 43, 44]:
        raise RuntimeError(f"run_seeds mismatch: {config.run_seeds}")

    executor = LLMExecutor.from_env(execution=guardrails)
    ensure_loopback_provider(executor.settings.base_url)
    if executor.settings.base_url != sheet["endpoint"]:
        raise RuntimeError(
            f"Endpoint mismatch: {executor.settings.base_url}"
        )

    print("E1 starting:", flush=True)
    print(f"  sheet: gens=3 seeds={config.run_seeds} pop=4 T18", flush=True)
    print(f"  budget: max_calls={guardrails.max_calls}", flush=True)
    print(f"  endpoint: {executor.settings.base_url}", flush=True)
    started = time.perf_counter()

    report = run_research_experiment(
        config=config,
        executor=executor,
        model=sheet["model"],
        environment={},
        result_path=None,
        experiment_id=None,
        now=None,
    )

    wall_seconds = time.perf_counter() - started

    # Final stats include the post-validation baseline evaluations.
    final_stats = executor.execution_stats()
    validate_execution_stats(final_stats, error_type=RuntimeError)
    if final_stats["budget_used_calls"] > 669:
        raise RuntimeError("Budget usage exceeds sheet maximum (669)")

    for expected in sheet["cache_files"]:
        path = ROOT / expected
        if not path.exists():
            raise RuntimeError(f"Missing expected cache file: {expected}")
    if (ROOT / CACHE_TEMPLATE).exists():
        raise RuntimeError("Template cache file must not be written")

    baseline_cache = json.loads(
        (ROOT / sheet["cache_files"][3]).read_text(encoding="utf-8")
    )
    if len(baseline_cache) != 18:
        raise RuntimeError(
            f"Baseline cache should hold 18 entries, got {len(baseline_cache)}"
        )

    pre_baseline_stats = report["metadata"].get("llm_execution")
    report["metadata"]["llm_execution_pre_baseline"] = pre_baseline_stats
    report["metadata"]["llm_execution"] = final_stats
    report["metadata"]["status"] = "COMPLETED"
    report["metadata"]["experiment"] = "E1"
    report["metadata"]["batch"] = "B1"
    report["metadata"]["purpose"] = sheet["purpose"]
    report["metadata"]["authorization"] = {
        "granted": True,
        "session_date": datetime.now(timezone.utc).isoformat(),
        "confirmation_string": CONFIRMATION,
        "sheet": sheet,
        "requirement": (
            "Explicit per-session user confirmation of the exact "
            "authorization sheet (docs/authorization.md)."
        ),
    }
    report["metadata"]["external_classifier"] = {
        "result": "NOT PRESENT",
        "note": "No in-repo or external classifier configured for this run.",
    }
    report["metadata"]["cost_convention"] = {
        "provider_monetary_cost": "not_applicable_local_ollama",
        "local_execution_cost": "not_measured",
        "wall_clock_seconds": wall_seconds,
    }
    report["metadata"]["cache_files"] = sheet["cache_files"]
    report["metadata"]["diversity_preservation"] = False

    with RESULT_PATH.open("w", encoding="utf-8") as file:
        json.dump(report, file, indent=2)

    stats = final_stats
    print("E1 COMPLETED", flush=True)
    print(f"  result: {RESULT_PATH}", flush=True)
    print(
        f"  calls: {stats['successful_calls']} ok / "
        f"{stats['failed_calls']} failed",
        flush=True,
    )
    print(
        f"  budget: {stats['budget_used_calls']}/"
        f"{stats['budget_max_calls']} "
        f"(exhausted={stats['budget_exhausted']})",
        flush=True,
    )
    print(
        f"  cache hits/misses: {stats['cache_hits']}/"
        f"{stats['cache_misses']}",
        flush=True,
    )
    print(f"  retries: {stats['retries']}", flush=True)
    print(f"  baseline mean: {report['baseline']['overall_mean_score']}", flush=True)
    print(
        f"  initial mean: {report['initial_population']['overall_mean_score']}",
        flush=True,
    )
    print(
        f"  evolved mean: {report['evolved_population']['overall_mean_score']}",
        flush=True,
    )
    print(
        f"  repeated evolved best: "
        f"{report['repeated_runs']['evolved_best_fitness']}",
        flush=True,
    )
    print(f"  wall_seconds: {wall_seconds:.2f}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
