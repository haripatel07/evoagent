#!/usr/bin/env python3
"""Authorized E0 instrumentation-calibration run (B0).

Executes only under the exact user-confirmed authorization sheet.
Local Ollama loopback only; no cloud/paid fallback.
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
from evoagent.benchmarks.loader import load_benchmark
from evoagent.evolution.factory import PopulationFactory
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.pilot import ensure_loopback_provider, write_json
from evoagent.experiments.runner import ExperimentRunner
from evoagent.experiments.runner_support import (
    probe_provider,
    validate_execution_stats,
)
from evoagent.llm.config import LLMExecutionConfig

OUTPUT_DIR = ROOT / "results" / "final" / "e0_calibration"
RESULT_PATH = OUTPUT_DIR / "result.json"
CONFIG_PATH = OUTPUT_DIR / "config.json"
CACHE_PATH = "results/final/e0_calibration/e0_cache.json"

AUTHORIZATION_SHEET = {
    "provider": "local Ollama only",
    "endpoint": "http://localhost:11434/v1",
    "model": "qwen2.5:1.5b",
    "tasks": [
        "instr_001",
        "reas_001",
        "struct_001",
        "ver_001",
        "plan_001",
        "code_001",
    ],
    "population": 2,
    "generations": 1,
    "seed": 42,
    "mutation_strategy": "independent",
    "mutation_rate": 0.2,
    "crossover": False,
    "diversity_recording": True,
    "diversity_preservation": False,
    "lineage_recording": True,
    "elite_count": 1,
    "maximum_calls": 20,
    "timeout_seconds": 60,
    "maximum_retries": 2,
    "cache": True,
    "cache_path": CACHE_PATH,
    "output": "results/final/e0_calibration/",
    "cloud_fallback": "FORBIDDEN",
    "paid_fallback": "FORBIDDEN",
    "purpose": "instrumentation calibration, not a research conclusion",
}

# Hard gate for the E0 / B0 sheet (docs/authorization.md section 9).
# E0 ran once on 2026-09-22 under an in-session confirmation of the exact
# sheet below; the receipt (string + session date) is recorded in
# results/final/e0_calibration/result.json -> metadata.authorization.
# The gate ships closed: re-running would require a fresh §9 confirmation
# in the executing session, and result.json already exists, so the driver
# refuses to overwrite the protected artifact anyway.
E0_AUTHORIZATION_GRANTED = False

# Cleared again now that the execution session is over; the typed string
# itself is preserved in the artifact, never re-typed from here.
E0_USER_CONFIRMATION_RECEIVED = ""

CONFIRMATION = (
    "I authorize this exact E0 local Ollama calibration run: "
    "Provider: local Ollama only; Endpoint: http://localhost:11434/v1; "
    "Model: qwen2.5:1.5b; Tasks: instr_001, reas_001, struct_001, ver_001, "
    "plan_001, code_001; Population: 2; Generations: 1; Seed: 42; "
    "Mutation strategy: independent; Mutation rate: 0.2; Crossover: false; "
    "Diversity recording: true; Diversity preservation: false; "
    "Lineage recording: true; Elite count: 1; Maximum calls: 20; "
    "Timeout: 60 seconds; Maximum retries: 2; Cache: ON; "
    "Cache path: results/final/e0_calibration/e0_cache.json; "
    "Output: results/final/e0_calibration/; Cloud fallback: FORBIDDEN; "
    "Paid API fallback: FORBIDDEN; Purpose: instrumentation calibration, "
    "not a research conclusion. No cloud or paid fallback is permitted."
)

BENCHMARK_PATH = "benchmarks/research_tasks.yaml"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_config() -> None:
    write_json(
        {
            "experiment": "E0",
            "batch": "B0",
            "status": "prepared_authorized",
            "authorization": {
                "granted": True,
                "session_date": datetime.now(timezone.utc).isoformat(),
                "confirmation_string": CONFIRMATION,
                "requirement": (
                    "Explicit per-session user confirmation of the exact "
                    "authorization sheet (docs/authorization.md)."
                ),
            },
            "sheet": AUTHORIZATION_SHEET,
            "external_classifier": "NOT PRESENT",
            "cloud_or_paid_fallback": "forbidden",
        },
        CONFIG_PATH,
    )


def main() -> int:
    if not E0_AUTHORIZATION_GRANTED:
        print(
            "e0_calibration: NOT EXECUTED by this invocation — gate "
            "E0_AUTHORIZATION_GRANTED is False (E0 was executed once under "
            "§9 on 2026-09-22; its result.json would also be refused as an "
            "overwrite). Run only after the exact §9 sheet in "
            "docs/authorization.md is confirmed in this session.",
            flush=True,
        )
        return 1

    if E0_USER_CONFIRMATION_RECEIVED.strip() != CONFIRMATION:
        raise SystemExit(
            "e0_calibration confirmation mismatch: the exact §9 string was "
            "not received in this session."
        )

    # Refuse before anything on disk is touched: result.json and config.json
    # under results/final/e0_calibration/ are protected evidence.
    if RESULT_PATH.exists():
        print(
            "e0_calibration: NOT EXECUTED — refusing to overwrite the "
            f"existing protected artifact: {RESULT_PATH}",
            flush=True,
        )
        return 2

    # Test harnesses must never reach execution (see module docstring).
    if os.environ.get("PYTEST_CURRENT_TEST"):
        print(
            "e0_calibration: NOT EXECUTED — PYTEST_CURRENT_TEST is set; "
            "production drivers refuse to execute under a test harness.",
            flush=True,
        )
        return 3

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    write_config()

    sheet = AUTHORIZATION_SHEET

    # Application-level validation (no LLM call yet).
    settings_base_url = sheet["endpoint"]
    ensure_loopback_provider(settings_base_url)

    if sheet["cloud_fallback"] != "FORBIDDEN" or sheet["paid_fallback"] != "FORBIDDEN":
        raise RuntimeError("Cloud/paid fallback must be FORBIDDEN")
    if sheet["maximum_calls"] < 15:
        raise RuntimeError("Budget insufficient (need >=15)")
    if sheet["population"] != 2 or sheet["generations"] != 1 or sheet["seed"] != 42:
        raise RuntimeError("Sheet population/generations/seed mismatch")

    tasks = load_benchmark(BENCHMARK_PATH)
    by_id = {t.id: t for t in tasks}
    missing = [tid for tid in sheet["tasks"] if tid not in by_id]
    if missing:
        raise RuntimeError(f"Missing T6 task ids: {missing}")

    llm = LLMExecutionConfig(
        max_calls=sheet["maximum_calls"],
        max_retries=sheet["maximum_retries"],
        retry_delay_seconds=1.0,
        use_cache=True,
        cache_path=sheet["cache_path"],
        timeout_seconds=float(sheet["timeout_seconds"]),
    )

    config = ExperimentConfig(
        population_size=sheet["population"],
        generations=sheet["generations"],
        mutation_rate=sheet["mutation_rate"],
        tournament_size=3,
        elite_count=sheet["elite_count"],
        seed=sheet["seed"],
        model=sheet["model"],
        temperature_min=0.0,
        temperature_max=1.0,
        benchmark_path=BENCHMARK_PATH,
        task_ids=list(sheet["tasks"]),
        executor_name="llm",
        record_best_genomes=True,
        record_diversity=sheet["diversity_recording"],
        record_lineage=sheet["lineage_recording"],
        crossover_enabled=sheet["crossover"],
        mutation_strategy=sheet["mutation_strategy"],
        llm=llm,
    )

    executor = LLMExecutor.from_env(execution=llm)
    ensure_loopback_provider(executor.settings.base_url)

    # Preflight probe (charged against budget; same executor as the run).
    probe_pop = PopulationFactory(
        seed=config.seed,
        model=config.model,
        temperature_min=config.temperature_min,
        temperature_max=config.temperature_max,
    ).create(size=1)
    probe_tasks = [by_id[sheet["tasks"][0]]]
    started = time.perf_counter()
    probe_provider(executor, probe_pop, probe_tasks, error_type=RuntimeError)

    runner = ExperimentRunner(config, executor=executor)
    result = runner.run()
    wall_seconds = time.perf_counter() - started

    stats = executor.execution_stats()
    validate_execution_stats(stats, error_type=RuntimeError)

    if not result.generations:
        raise RuntimeError("Empty generations rejected")

    gen0 = result.generations[0]
    if gen0.diversity is None or gen0.diversity_population_size is None:
        raise RuntimeError("Diversity recording missing")
    if gen0.lineage is None or not gen0.lineage:
        raise RuntimeError("Lineage recording missing")

    metadata = {
        "experiment": "E0",
        "batch": "B0",
        "executor": type(executor).__name__,
        "executor_name": config.executor_name,
        "purpose": sheet["purpose"],
        "provider": {
            "base_url": executor.settings.base_url,
            "api_key_configured": bool(executor.settings.api_key),
            "timeout_seconds": executor.settings.timeout_seconds,
            "default_max_tokens": executor.settings.default_max_tokens,
            "model": config.model,
            "policy": "local_ollama_only_loopback",
        },
        "configuration": {
            "population_size": config.population_size,
            "generations": config.generations,
            "task_ids": list(sheet["tasks"]),
            "task_count": len(sheet["tasks"]),
            "benchmark_path": config.benchmark_path,
            "benchmark_sha256": sha256_file(ROOT / config.benchmark_path),
            "mutation_rate": config.mutation_rate,
            "mutation_strategy": config.mutation_strategy,
            "tournament_size": config.tournament_size,
            "elite_count": config.elite_count,
            "seed": config.seed,
            "model": config.model,
            "crossover_enabled": config.crossover_enabled,
            "record_diversity": config.record_diversity,
            "record_lineage": config.record_lineage,
            "diversity_preservation": sheet["diversity_preservation"],
            "temperature_min": config.temperature_min,
            "temperature_max": config.temperature_max,
            "frozen_genes": config.frozen_genes,
            "record_best_genomes": config.record_best_genomes,
        },
        "llm_guardrails": llm.model_dump(),
        "llm_execution": stats,
        "authorization": {
            "granted": True,
            "session_date": datetime.now(timezone.utc).isoformat(),
            "confirmation_string": CONFIRMATION,
            "sheet": sheet,
            "requirement": (
                "Explicit per-session user confirmation of the exact "
                "authorization sheet (docs/authorization.md)."
            ),
        },
        "external_classifier": {
            "result": "NOT PRESENT",
            "note": "No in-repo or external classifier configured for this run.",
        },
        "instrumentation_calibration": {
            "diversity_recorded": gen0.diversity is not None,
            "diversity": gen0.diversity,
            "diversity_population_size": gen0.diversity_population_size,
            "lineage_recorded": bool(gen0.lineage),
            "lineage_count": len(gen0.lineage or []),
            "lineage_origins": sorted({rec.origin for rec in (gen0.lineage or [])}),
            "latency_aggregates_present": "latency" in stats,
            "latency": stats.get("latency"),
            "tokens": stats.get("tokens"),
            "failure_events": stats.get("failure_events"),
            "failure_counts": stats.get("failure_counts"),
            "wall_clock_seconds": wall_seconds,
        },
        "fitness_progression": [
            {
                "generation": g.generation,
                "best_fitness": g.best_fitness,
                "average_fitness": g.average_fitness,
                "best_agent_id": g.best_agent_id,
                "diversity": g.diversity,
                "diversity_population_size": g.diversity_population_size,
                "lineage_count": len(g.lineage or []),
            }
            for g in result.generations
        ],
        "best_fitness": result.best_fitness,
        "final_fitness": result.final_fitness,
        "best_genomes": [
            {
                "generation": g.generation,
                "best_agent_id": g.best_agent_id,
                "best_genome": g.best_genome,
            }
            for g in result.generations
            if g.best_genome is not None
        ],
        "status": "COMPLETED",
        "cost_convention": {
            "provider_monetary_cost": "not_applicable_local_ollama",
            "local_execution_cost": "not_measured",
            "wall_clock_seconds": wall_seconds,
        },
        "limitations_note": (
            "E0 instrumentation calibration only: T6, pop 2, gens 1, seed 42. "
            "Not a research conclusion; no improvement claim."
        ),
        "reproducibility_note": (
            "Fixed seed controls evolutionary randomness only; LLM provider "
            "outputs are non-deterministic."
        ),
    }

    saved = result.model_copy(update={"metadata": metadata})
    ExperimentRunner.save_result(saved, RESULT_PATH)

    print("E0 COMPLETED")
    print(f"  result: {RESULT_PATH}")
    print(f"  cache: {sheet['cache_path']}")
    print(f"  calls: {stats['successful_calls']} ok / {stats['failed_calls']} failed")
    print(
        f"  budget: {stats['budget_used_calls']}/{stats['budget_max_calls']} "
        f"(exhausted={stats['budget_exhausted']})"
    )
    print(f"  cache hits/misses: {stats['cache_hits']}/{stats['cache_hits'] and stats['cache_misses']}")
    print(f"  diversity: {gen0.diversity} (n={gen0.diversity_population_size})")
    print(f"  lineage: {len(gen0.lineage or [])} records")
    print(f"  latency: {stats.get('latency')}")
    print(f"  tokens available: {stats.get('tokens', {}).get('available')}")
    print(f"  fitness: best={result.best_fitness} final={result.final_fitness}")
    print(f"  wall_seconds: {wall_seconds:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
