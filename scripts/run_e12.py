#!/usr/bin/env python3
"""E12 efficiency analysis driver — offline, analysis-only, ZERO provider calls.

Reads the completed E0–E11, E8 follow-up, E13, and E14 artifacts (plus the
recorded failure/resume evidence for the multi-attempt experiments) and
writes one fresh artifact at results/final/e12_efficiency/result.json.

Guarantees:
  * no authorization gate import or check (analysis-only by pre-registration);
  * no network, no model pulls, no provider/executor imports;
  * historical result artifacts are read-only — never modified;
  * refuses to overwrite an existing E12 artifact (exit 2).

Exit codes: 0 written, 1 analysis/verification failure, 2 overwrite refusal.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.experiments.e12_efficiency import (  # noqa: E402
    E12Error,
    E12_NEW_PROVIDER_CALLS,
    E12_OUTPUT_ROOT,
    e12_analysis,
    e12_verify_sources,
    e12_write_artifact,
)


def main() -> int:
    print("=== E12 efficiency analysis (offline, zero provider calls) ===")
    try:
        verified = e12_verify_sources(ROOT)
    except Exception as exc:  # noqa: BLE001 — fail-closed source check
        print(f"source verification FAILED: {exc}")
        return 1
    print(f"verified source paths: {len(verified)}")

    out_path = ROOT / E12_OUTPUT_ROOT / "result.json"
    if out_path.exists():
        print(f"refusing to overwrite existing analysis artifact: {out_path}")
        return 2

    try:
        analysis = e12_analysis(ROOT)
        written = e12_write_artifact(ROOT, analysis)
    except E12Error as exc:
        print(f"E12 error: {exc}")
        return 2 if "overwrite" in str(exc) else 1
    except Exception as exc:  # noqa: BLE001 — surface analysis failures
        print(f"analysis FAILED: {exc}")
        return 1

    agg = analysis["aggregate_derived"]
    print(f"provider calls made by E12: {E12_NEW_PROVIDER_CALLS}")
    print(f"analyzed artifacts: {agg['record_count']}")
    print(
        "sum of recorded budget_used_calls: "
        f"{agg['sum_provider_calls_over_analyzed_records']}"
    )
    print(f"findings: {len(analysis['findings'])}")
    print(f"written: {written}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
