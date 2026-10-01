#!/usr/bin/env python3
"""Build the E1 recovery manifest from preserved cache evidence (offline).

Read-only with respect to all E1 cache files and protected artifacts.
Writes only results/final/e1_research_fresh/e1_recovery_manifest.json.

Does not call any LLM provider, does not reset budget, does not execute
recovery. Recovery execution requires a separate authorization sheet.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.experiments.e1_recovery import (
    EvidenceSource,
    build_recovery_manifest,
    default_recovery_planned_calls,
)

OUTPUT_DIR = ROOT / "results" / "final" / "e1_research_fresh"
MANIFEST_PATH = OUTPUT_DIR / "e1_recovery_manifest.json"

SEEDS = [42, 43, 44]
MAX_BUDGET = 669

# Proven from the failed attempt (validation error message + Ollama journal).
HISTORICAL_FAILED_CALLS = 1
PROVIDER_HTTP_200 = 398
PROVIDER_HTTP_500 = 1
PROVIDER_FAILURE_TIMESTAMP = "2026-09-23T12:27:52+05:30"
PROVIDER_FAILURE_MESSAGE = (
    "Ollama GIN HTTP 500 on POST /v1/chat/completions during seed 43 "
    "(mid-run); validate_execution_stats then rejected the attempt with "
    "1 failed provider call."
)

AUTHORIZATION_SHEET = {
    "provider": "local Ollama only",
    "endpoint": "http://localhost:11434/v1",
    "model": "qwen2.5:1.5b",
    "benchmark": "full T18 (benchmarks/research_tasks.yaml, 18 tasks)",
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
    "maximum_calls": MAX_BUDGET,
    "timeout_seconds": 60,
    "maximum_retries": 2,
    "cache": True,
    "output": "results/final/e1_research_fresh/",
    "cloud_fallback": "FORBIDDEN",
    "paid_fallback": "FORBIDDEN",
}


def main() -> int:
    if not OUTPUT_DIR.is_dir():
        raise SystemExit(f"Missing E1 fresh output dir: {OUTPUT_DIR}")

    for name in (
        "e1_cache_seed_42.json",
        "e1_cache_seed_43.json",
        "e1_cache_seed_44.json",
    ):
        if not (OUTPUT_DIR / name).exists():
            raise SystemExit(f"Missing required cache evidence: {name}")

    if MANIFEST_PATH.exists():
        raise SystemExit(
            f"Refusing to overwrite existing manifest: {MANIFEST_PATH}"
        )

    manifest = build_recovery_manifest(
        cache_dir=OUTPUT_DIR,
        seeds=SEEDS,
        max_budget_calls=MAX_BUDGET,
        historical_failed_calls=HISTORICAL_FAILED_CALLS,
        provider_http_200=PROVIDER_HTTP_200,
        provider_http_500=PROVIDER_HTTP_500,
        provider_failure_timestamp=PROVIDER_FAILURE_TIMESTAMP,
        provider_failure_message=PROVIDER_FAILURE_MESSAGE,
        authorization_sheet=AUTHORIZATION_SHEET,
        prior_retries=None,
    )

    planned = default_recovery_planned_calls(manifest)
    payload = manifest.model_dump(mode="json")
    payload["planned_recovery_calls"] = planned
    payload["recovery_execution"] = {
        "status": "PREPARED_NOT_EXECUTED",
        "requirement": (
            "Fresh explicit recovery authorization sheet required before "
            "any LLM/Ollama execution; budget is never reset."
        ),
        "accounting_rule": (
            "Recovery pre-charges conservative prior usage "
            "(point estimate + accounting reserve) measured against "
            "budget_used_upper_bound, not the favorable point estimate."
        ),
    }

    MANIFEST_PATH.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    prior = manifest.prior_attempt
    print("E1 recovery manifest written (offline, no LLM):")
    print(f"  path: {MANIFEST_PATH}")
    print(
        f"  prior point: successful={prior.successful_calls.value} "
        f"failed={prior.failed_calls.value} "
        f"budget_used={prior.budget_used.value} "
        f"remaining={prior.budget_remaining.value} "
        f"(sources: {prior.successful_calls.source}, "
        f"{prior.failed_calls.source}, {prior.budget_used.source})"
    )
    print(
        f"  prior conservative: failed_upper="
        f"{prior.failed_calls_upper_bound.value} "
        f"budget_used_upper={prior.budget_used_upper_bound.value} "
        f"reserve={prior.accounting_reserve_calls.value} "
        f"remaining_lower={prior.budget_remaining_lower_bound.value} "
        f"(sources: {prior.budget_used_upper_bound.source}, "
        f"{prior.budget_remaining_lower_bound.source})"
    )
    print(f"  retries: {prior.retries.value} ({prior.retries.source})")
    print(f"  pending phases: {manifest.pending_phases}")
    print(f"  planned recovery calls (conservative): {planned}")
    print(
        f"  planned <= conservative remaining "
        f"({manifest.conservative_remaining_budget}): "
        f"{planned <= (manifest.conservative_remaining_budget or 0)}"
    )
    print(f"  recovery status: {manifest.recovery_status}")
    assert prior.retries.source == EvidenceSource.UNKNOWN
    assert prior.budget_used.source != EvidenceSource.PROVEN
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
