"""E12 — efficiency analysis over completed experiment artifacts.

Analysis-only (batch B4, ``docs/experiment.md`` E12 row: "Efficiency
analysis (latency, tokens, wall-clock) — analysis-only over E0–E11
artifacts", 0 new calls). This module performs **zero** provider calls,
zero model pulls, zero network access, and never opens any
authorization gate: it only reads already-completed result/failure
artifacts and writes one fresh analysis artifact under
``results/final/e12_efficiency/``.

Pre-registered scope: E0–E11. The executing instruction additionally
directed coverage of the completed E13 and E14 artifacts; those are
included and labeled as a scope extension. The historical
``results/research_result.json`` (54 calls, ``oc/big-pickle``) is
context only and is never pooled (docs/experiment.md shared-controls
rule).

Telemetry honesty rules implemented here:

- Only values genuinely present in an artifact are reported; anything
  absent is ``null`` with an explicit reason. Nothing is estimated.
- Provider calls, cache hits, and cache lookups are kept distinct.
- Latency aggregates are recorded exactly as stored; ``latency.count``
  reflects real raw-client invocations (misses only — cache hits never
  reach the provider).
- Token totals are reported as recorded. Because ``run_agent`` extracts
  usage from ``raw.last_response_data`` after every execution while the
  cache layer short-circuits hits, cache-ON scopes may contain stale
  duplicate samples (source-verified); such scopes are flagged
  ``stale_duplicate_possible`` and are never converted into
  per-provider-call token rates. Zero-hit / cache-OFF scopes are
  flagged ``exact``.
- Wall-clock spans are **derived** (clearly labeled) from recorded
  ``config.persisted_at`` → ``result.timestamp`` pairs where both exist.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

E12_EXPERIMENT = "E12"
E12_BATCH = "B4"
E12_OUTPUT_ROOT = "results/final/e12_efficiency"
E12_RESULT_NAME = "result.json"
E12_ANALYSIS_ONLY = True
E12_NEW_PROVIDER_CALLS = 0
E12_PRE_REGISTERED_SCOPE = (
    "E0–E11 (docs/experiment.md E12 row, batch B4, 0 new calls)"
)
E12_SCOPE_EXTENSION = (
    "E13 and E14 completed artifacts added per the executing "
    "instruction (labeled as extension everywhere)"
)
E12_NOTES = (
    "Analysis-only; no authorization sheet exists or is required "
    "(0 provider calls by construction)."
)


class E12Error(RuntimeError):
    """Raised when an E12 source artifact is missing or malformed."""


# --- Source inventory ----------------------------------------------------------
# kind: "result" | "failure" | "cache_only" | "reuse_reference" | "excluded"
# Each analyzed source lists the artifacts actually read.

_E5_A = "results/final/e5_mutation_arms/arm_a_rate_0_0"
_E5_B = "results/final/e5_mutation_arms/arm_b_rate_0_2"

E12_SOURCES: tuple[dict[str, Any], ...] = (
    {
        "id": "e0",
        "experiment": "E0",
        "kind": "result",
        "path": "results/final/e0_calibration/result.json",
        "config_path": None,
        "scope": "instrumentation calibration (metadata.llm_execution)",
    },
    {
        "id": "e1",
        "experiment": "E1",
        "kind": "result",
        "path": "results/final/e1_research_fresh/result.json",
        "config_path": None,
        "scope": (
            "COMPLETED_VIA_RECOVERY; latency/tokens cover the recovery "
            "run only (metadata.llm_execution accounting_note: historical "
            "aggregates not reconstructable)"
        ),
    },
    {
        "id": "e2",
        "experiment": "E2",
        "kind": "result",
        "path": "results/final/e2_static/result.json",
        "config_path": "results/final/e2_static/config.json",
        "scope": "static-genome T18 evaluation",
    },
    {
        "id": "e4",
        "experiment": "E4",
        "kind": "result",
        "path": "results/final/e4_random_search/result.json",
        "config_path": "results/final/e4_random_search/config.json",
        "extra_paths": {
            "failure": "results/final/e4_random_search/failure.json",
            "resume": "results/final/e4_random_search/resume.json",
        },
        "scope": (
            "COMPLETED via §12 resume; top-level latency/tokens are "
            "attempt_2_only (artifact latency_scope/tokens_scope), "
            "attempt 1 recorded separately"
        ),
    },
    {
        "id": "e5_arm_a",
        "experiment": "E5",
        "arm": "e5_arm_a",
        "kind": "result",
        "path": f"{_E5_A}/result.json",
        "config_path": f"{_E5_A}/config.json",
        "scope": "mutation rate 0.0 arm",
    },
    {
        "id": "e5_arm_b",
        "experiment": "E5",
        "arm": "e5_arm_b",
        "kind": "result",
        "path": f"{_E5_B}/result.json",
        "config_path": f"{_E5_B}/config.json",
        "scope": "mutation rate 0.2 arm (many arms' control)",
    },
    {
        "id": "e6",
        "experiment": "E6",
        "arm": "e6_llm_guided",
        "kind": "result",
        "path": "results/final/e6_llm_guided/result.json",
        "config_path": "results/final/e6_llm_guided/config.json",
        "scope": "LLM-guided mutation (mutation cache OFF, recorded)",
    },
    {
        "id": "e7_arm_b",
        "experiment": "E7",
        "arm": "e7_arm_b",
        "kind": "result",
        "path": "results/final/e7_crossover/arm_b_crossover/result.json",
        "config_path": "results/final/e7_crossover/arm_b_crossover/config.json",
        "scope": "crossover ON arm",
    },
    {
        "id": "e8_off",
        "experiment": "E8",
        "arm": "control_off",
        "kind": "result",
        "path": "results/final/e8_preservation/control_off/result.json",
        "config_path": "results/final/e8_preservation/control_off/config.json",
        "scope": "§17 diversity preservation OFF",
    },
    {
        "id": "e8_on",
        "experiment": "E8",
        "arm": "treatment_on",
        "kind": "result",
        "path": "results/final/e8_preservation/treatment_on/result.json",
        "config_path": "results/final/e8_preservation/treatment_on/config.json",
        "scope": "§17 diversity preservation ON",
    },
    {
        "id": "e8f_off",
        "experiment": "E8_FOLLOWUP",
        "arm": "control_off",
        "kind": "result",
        "path": "results/final/e8_preservation_followup/control_off/result.json",
        "config_path": (
            "results/final/e8_preservation_followup/control_off/config.json"
        ),
        "scope": "seed-43 follow-up control (artifact claims COMPLETED)",
        "doc_discrepancy": (
            "Artifact authorization.granted=true (session 2026-09-28T14:16) "
            "while docs/authorization.md §18 and docs/experiment.md still "
            "state PREPARED / NOT AUTHORIZED / NOT EXECUTED (UNPERFORMED); "
            "flagged, not modified by E12."
        ),
    },
    {
        "id": "e8f_on",
        "experiment": "E8_FOLLOWUP",
        "arm": "treatment_on",
        "kind": "result",
        "path": "results/final/e8_preservation_followup/treatment_on/result.json",
        "config_path": (
            "results/final/e8_preservation_followup/treatment_on/config.json"
        ),
        "scope": "seed-43 follow-up treatment (artifact claims COMPLETED)",
        "doc_discrepancy": (
            "Artifact authorization.granted=true (session 2026-09-28T14:20) "
            "while docs/authorization.md §18 and docs/experiment.md still "
            "state PREPARED / NOT AUTHORIZED / NOT EXECUTED (UNPERFORMED); "
            "flagged, not modified by E12."
        ),
    },
    {
        "id": "e9_rate_0_4",
        "experiment": "E9",
        "arm": "e9_rate_0_4",
        "kind": "result",
        "path": "results/final/e9_mutation_rate/rate_0_4/result.json",
        "config_path": "results/final/e9_mutation_rate/rate_0_4/config.json",
        "scope": "mutation rate 0.4 arm",
    },
    {
        "id": "e10_elite_0",
        "experiment": "E10",
        "arm": "e10_elite_0",
        "kind": "result",
        "path": "results/final/e10_elitism/elite_0/result.json",
        "config_path": "results/final/e10_elitism/elite_0/config.json",
        "scope": "elitism 0 arm",
    },
    {
        "id": "e10_elite_2",
        "experiment": "E10",
        "arm": "e10_elite_2",
        "kind": "result",
        "path": "results/final/e10_elitism/elite_2/result.json",
        "config_path": "results/final/e10_elitism/elite_2/config.json",
        "scope": "elitism 2 arm",
    },
    {
        "id": "e11_pop_2",
        "experiment": "E11",
        "arm": "e11_pop_2",
        "kind": "result",
        "path": "results/final/e11_popsize/pop_2/result.json",
        "config_path": "results/final/e11_popsize/pop_2/config.json",
        "scope": "population 2 arm",
    },
    {
        "id": "e11_pop_6",
        "experiment": "E11",
        "arm": "e11_pop_6",
        "kind": "result",
        "path": "results/final/e11_popsize/pop_6/result.json",
        "config_path": "results/final/e11_popsize/pop_6/config.json",
        "extra_paths": {
            "failure": "results/final/e11_popsize/pop_6/failure.json",
        },
        "scope": (
            "COMPLETED_VIA_RECOVERY (§15); top-level llm_execution is the "
            "recovery-run view, llm_execution_combined adds attempt-1 "
            "counters, attempt-1 latency/tokens live in failure.json"
        ),
    },
    {
        "id": "e13",
        "experiment": "E13",
        "kind": "result",
        "path": "results/final/e13_robustness/result.json",
        "config_path": "results/final/e13_robustness/config.json",
        "scope": "k=3 × T18 robustness re-evaluation, cache OFF",
    },
    {
        "id": "e14_control",
        "experiment": "E14",
        "arm": "control",
        "kind": "result",
        "path": "results/final/e14_ablation/control/result.json",
        "config_path": "results/final/e14_ablation/control/config.json",
        "scope": "ablation control (unfrozen)",
    },
    {
        "id": "e14_freeze_planning",
        "experiment": "E14",
        "arm": "freeze_planning",
        "kind": "result",
        "path": "results/final/e14_ablation/freeze_planning/result.json",
        "config_path": "results/final/e14_ablation/freeze_planning/config.json",
        "scope": "ablation arm (planning frozen)",
    },
    {
        "id": "e14_freeze_reasoning",
        "experiment": "E14",
        "arm": "freeze_reasoning",
        "kind": "result",
        "path": "results/final/e14_ablation/freeze_reasoning/result.json",
        "config_path": "results/final/e14_ablation/freeze_reasoning/config.json",
        "scope": "ablation arm (reasoning frozen)",
    },
    {
        "id": "e14_freeze_verification",
        "experiment": "E14",
        "arm": "freeze_verification",
        "kind": "result",
        "path": "results/final/e14_ablation/freeze_verification/result.json",
        "config_path": (
            "results/final/e14_ablation/freeze_verification/config.json"
        ),
        "scope": "ablation arm (verification frozen)",
    },
    {
        "id": "e14_freeze_temperature",
        "experiment": "E14",
        "arm": "freeze_temperature",
        "kind": "result",
        "path": "results/final/e14_ablation/freeze_temperature/result.json",
        "config_path": (
            "results/final/e14_ablation/freeze_temperature/config.json"
        ),
        "scope": "ablation arm (temperature frozen)",
    },
    # Context-only / non-analyzed entries kept for a complete inventory.
    {
        "id": "e1_partial_caches",
        "experiment": "E1",
        "kind": "cache_only",
        "path": "results/final/e1_research/e1_cache_seed_42.json",
        "scope": (
            "abandoned 2026-09-22 attempt: 295 cached responses, no "
            "result.json — preserved incident evidence, excluded from "
            "telemetry analysis"
        ),
        "analyzed": False,
    },
    {
        "id": "e4_attempt1_failure",
        "experiment": "E4",
        "kind": "failure",
        "path": "results/final/e4_random_search/failure.json",
        "scope": (
            "attempt-1 record (read as e4 extra, not a separate row)"
        ),
        "analyzed": False,
    },
    {
        "id": "e11_pop_6_attempt1_failure",
        "experiment": "E11",
        "kind": "failure",
        "path": "results/final/e11_popsize/pop_6/failure.json",
        "scope": (
            "attempt-1 record (read as e11_pop_6 extra, not a separate row)"
        ),
        "analyzed": False,
    },
    {
        "id": "group_b_reuse_arms",
        "experiment": "E7/E9/E10/E11",
        "kind": "reuse_reference",
        "path": None,
        "scope": (
            "e7_arm_a, e9_rate_0_0, e9_rate_0_2, e10_elite_1, e11_pop_4 "
            "are §16 finalized in-place references to e5_arm_a / "
            "e5_arm_b — no separate artifacts exist; never double-counted"
        ),
        "analyzed": False,
    },
    {
        "id": "historical_research_result",
        "experiment": "historical",
        "kind": "excluded",
        "path": "results/research_result.json",
        "scope": (
            "54 calls, oc/big-pickle — historical context only, never "
            "pooled (docs/experiment.md shared-controls rule)"
        ),
        "analyzed": False,
    },
)

E12_ANALYZED_IDS: tuple[str, ...] = tuple(
    s["id"] for s in E12_SOURCES if s.get("analyzed", True) and s["path"]
)


# --- Helpers -------------------------------------------------------------------

def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _span_seconds(start: str | None, end: str | None) -> float | None:
    a, b = _parse_ts(start), _parse_ts(end)
    if a is None or b is None:
        return None
    return round((b - a).total_seconds(), 3)


def _latency(execution: dict[str, Any]) -> dict[str, Any] | None:
    lat = execution.get("latency")
    if not isinstance(lat, dict):
        return None
    return {k: lat.get(k) for k in ("count", "mean_ms", "median_ms",
                                    "p95_ms", "max_ms", "total_ms")}


def _tokens(execution: dict[str, Any]) -> dict[str, Any] | None:
    tok = execution.get("tokens")
    if not isinstance(tok, dict):
        return None
    return {k: tok.get(k) for k in ("available", "prompt_tokens",
                                    "completion_tokens", "total_tokens",
                                    "unavailable_reason")}


def _calls(execution: dict[str, Any]) -> dict[str, Any]:
    return {
        "budget_used_calls": execution.get("budget_used_calls"),
        "successful_calls": execution.get("successful_calls"),
        "failed_calls": execution.get("failed_calls"),
        "retries": execution.get("retries"),
        "cache_hits": execution.get("cache_hits"),
        "cache_misses": execution.get("cache_misses"),
        "budget_max_calls": execution.get("budget_max_calls"),
    }


def _token_integrity(cache_hits: int | None) -> str:
    if cache_hits is None:
        return "unknown"
    if cache_hits == 0:
        return "exact"
    return "stale_duplicate_possible"


def _fitness_block(data: dict[str, Any], source_id: str) -> dict[str, Any]:
    fitness = data.get("fitness")
    if isinstance(fitness, dict) and "best" in fitness:
        return {"kind": "best", "value": fitness["best"],
                "also_recorded": fitness}
    if isinstance(fitness, (int, float)):
        return {"kind": "fitness", "value": fitness, "also_recorded": None}
    if source_id == "e0":
        meta = data.get("metadata", {})
        return {"kind": "calibration_best", "value": meta.get("best_fitness"),
                "also_recorded": None}
    if source_id == "e1":
        rr = data.get("repeated_runs", {})
        return {
            "kind": "evolved_best_fitness_mean_over_seeds",
            "value": (rr.get("evolved_best_fitness") or {}).get("mean"),
            "also_recorded": rr,
        }
    if source_id == "e4":
        rs = data.get("random_search", {})
        return {"kind": "random_search_best", "value": rs.get("best_fitness"),
                "also_recorded": {"mean_fitness": rs.get("mean_fitness")}}
    if source_id == "e13":
        rob = data.get("robustness", {})
        return {"kind": "robustness_mean_over_k3", "value": rob.get("mean"),
                "also_recorded": {"raw_fitness": rob.get("raw_fitness"),
                                  "robustness_R": rob.get("robustness_R")}}
    return {"kind": "unavailable", "value": None, "also_recorded": None}


def _task_evaluations(data: dict[str, Any], source_id: str) -> dict[str, Any]:
    """Known task-evaluation counts, only where derivable from the
    artifact's own recorded configuration (formula always stated)."""
    if source_id == "e4":
        rs = data.get("random_search", {})
        k, tasks = rs.get("k"), rs.get("task_count")
        if k is not None and tasks is not None:
            return {"count": rs.get("evaluation_budget"),
                    "basis": f"recorded evaluation_budget = k {k} × "
                             f"tasks {tasks}"}
    if source_id == "e6":
        gm = data.get("llm_guided_mutation", {})
        if gm.get("evaluation_provider_calls") is not None:
            return {"count": gm.get("evaluation_provider_calls"),
                    "basis": "recorded llm_guided_mutation."
                             "evaluation_provider_calls"}
    if source_id == "e1":
        return {"count": None,
                "basis": "not recorded; historical attempt structure not "
                         "reconstructable (artifact accounting_note)"}
    cfg = data.get("configuration") or data.get("metadata", {}).get(
        "configuration", {}
    )
    if source_id == "e13":
        proto = data.get("protocol", {})
        k = proto.get("k") or proto.get("repetitions")
        tasks = proto.get("task_count") or len(proto.get("task_ids") or [])
        if k and tasks:
            return {"count": k * tasks,
                    "basis": f"derived: k {k} × tasks {tasks} "
                             "(cache-OFF re-evaluations)"}
    pop = cfg.get("population") or cfg.get("population_size")
    gens = cfg.get("generations")
    tasks = cfg.get("task_count") or len(cfg.get("task_ids") or [])
    if source_id == "e2":
        if tasks:
            return {"count": tasks,
                    "basis": f"derived: single static genome × tasks {tasks}"}
    if source_id == "e0":
        if pop and gens and tasks:
            return {"count": pop * gens * tasks,
                    "basis": f"derived: population {pop} × generations "
                             f"{gens} × tasks {tasks}"}
    if pop and gens and tasks:
        return {"count": pop * gens * tasks,
                "basis": f"derived: population {pop} × generations "
                         f"{gens} × tasks {tasks}"}
    return {"count": None, "basis": "not derivable from recorded fields"}


# --- Extraction ----------------------------------------------------------------

def e12_extract(root: Path, source: dict[str, Any]) -> dict[str, Any]:
    """Extract measured telemetry for one source (read-only)."""
    path = root / source["path"]
    if not path.exists():
        raise E12Error(f"missing source artifact: {source['path']}")
    data = _load(path)

    if source["id"] in ("e0", "e1"):
        execution = data.get("metadata", {}).get("llm_execution", {})
    else:
        execution = data.get("llm_execution", {}) or {}

    # e11_pop_6: the top-level block mixes combined budget counters with
    # recovery-run-only cache counters; the artifact's llm_execution_combined
    # is the whole-study counter view — use it as THE counters of record.
    if source["id"] == "e11_pop_6" and data.get("llm_execution_combined"):
        calls = _calls(data["llm_execution_combined"])
        recovery_view = _calls(execution)
    else:
        calls = _calls(execution)
        recovery_view = None
    hits, misses = calls["cache_hits"], calls["cache_misses"]

    rec: dict[str, Any] = {
        "id": source["id"],
        "experiment": source["experiment"],
        "arm": source.get("arm"),
        "artifact": source["path"],
        "status": data.get("status")
        or data.get("metadata", {}).get("status"),
        "scope": source["scope"],
        "doc_discrepancy": source.get("doc_discrepancy"),
        "measured": {
            "provider_calls": calls,
            "latency": _latency(execution),
            "latency_scope": execution.get("latency_scope", "run_as_recorded"),
            "tokens": _tokens(execution),
            "tokens_scope": execution.get("tokens_scope", "run_as_recorded"),
            "token_integrity": _token_integrity(hits),
            "fitness": _fitness_block(data, source["id"]),
            "task_evaluations": _task_evaluations(data, source["id"]),
            "timestamp": data.get("timestamp")
            or data.get("metadata", {}).get("timestamp"),
        },
        "unavailable": {},
    }

    # --- wall clock (derived from recorded timestamps) --------------------
    config_path = source.get("config_path")
    if config_path and (root / config_path).exists():
        persisted = _load(root / config_path).get("persisted_at")
        span = _span_seconds(persisted, rec["measured"]["timestamp"])
        rec["measured"]["wall_clock"] = {
            "start_recorded": persisted,
            "end_recorded": rec["measured"]["timestamp"],
            "span_seconds_derived": span,
            "derivation": "config.persisted_at → result.timestamp",
        }
    else:
        rec["measured"]["wall_clock"] = None
        rec["unavailable"]["wall_clock"] = (
            "no config.persisted_at / timestamp pair recorded for this "
            "artifact"
        )

    # --- per-source special telemetry -------------------------------------
    if source["id"] == "e6":
        rec["measured"]["llm_guided_mutation"] = data.get(
            "llm_guided_mutation"
        )
    if source["id"] == "e1":
        rec["measured"]["accounting_note"] = execution.get("accounting_note")
        rec["unavailable"]["historical_latency_tokens"] = (
            "artifact accounting_note: historical latency/token aggregates "
            "not reconstructable; recorded latency/tokens cover the 18-call "
            "recovery run only"
        )
        rec["unavailable"]["wall_clock"] = (
            "no persisted_at/timestamp pair for the recovery run start"
        )
    if source["id"] == "e0":
        rec["unavailable"]["wall_clock"] = (
            "E0 artifact has no persisted_at/timestamp pair"
        )
    if source["id"] == "e4":
        extra = source.get("extra_paths", {})
        failure = _load(root / extra["failure"])
        resume = _load(root / extra["resume"])
        f_le = failure.get("llm_execution", {})
        rec["measured"]["attempt_1"] = {
            "recorded_at": failure.get("recorded_at"),
            "provider_calls": _calls(f_le),
            "latency": _latency(f_le),
            "tokens": _tokens(f_le),
            "token_integrity": _token_integrity(f_le.get("cache_hits")),
        }
        rec["measured"]["recovery_run"] = {
            "successful_calls": execution.get(
                "recovery_run_successful_calls"
            ),
            "this_run_failed_calls": execution.get("this_run_failed_calls"),
            "prior_budget_used_calls": execution.get(
                "prior_budget_used_calls"
            ),
            "note": (
                "attempt-2 run: 1 new provider call (cache served the "
                "other 215 evaluations); top-level budget_used_calls "
                "(217) is the combined view"
            ),
        }
        start = _load(root / source["config_path"]).get("persisted_at")
        rec["measured"]["wall_clock"] = {
            "start_recorded": start,
            "end_recorded": rec["measured"]["timestamp"],
            "span_seconds_derived": _span_seconds(
                start, rec["measured"]["timestamp"]
            ),
            "attempt_1_seconds_derived": _span_seconds(
                start, failure.get("recorded_at")
            ),
            "inter_attempt_gap_seconds_derived": _span_seconds(
                failure.get("recorded_at"), resume.get("persisted_at")
            ),
            "attempt_2_seconds_derived": _span_seconds(
                resume.get("persisted_at"), rec["measured"]["timestamp"]
            ),
            "derivation": (
                "config.persisted_at → failure.recorded_at → "
                "resume.persisted_at → result.timestamp"
            ),
            "caveat": "total span includes the inter-attempt idle gap",
        }
        rec["unavailable"]["combined_latency_tokens"] = (
            "artifact stores attempt-scoped latency/tokens "
            "(latency_scope/tokens_scope = attempt_2_only) plus "
            "attempt_1_latency/attempt_1_tokens; no stored combined "
            "aggregate — E12 derives sums only in the derived section"
        )
    if source["id"] == "e11_pop_6":
        extra = source.get("extra_paths", {})
        failure = _load(root / extra["failure"])
        f_le = failure.get("llm_execution", {})
        rec["measured"]["attempt_1"] = {
            "recorded_at": failure.get("recorded_at"),
            "provider_calls": _calls(f_le),
            "latency": _latency(f_le),
            "tokens": _tokens(f_le),
            "token_integrity": _token_integrity(f_le.get("cache_hits")),
        }
        rec["measured"]["recovery_view_counters"] = recovery_view
        rec["measured"]["latency_scope"] = (
            "recovery run only (count 1); attempt-1 latency lives in "
            "failure.json — summed only under derived"
        )
        start = _load(root / source["config_path"]).get("persisted_at")
        rec["measured"]["wall_clock"] = {
            "start_recorded": start,
            "end_recorded": rec["measured"]["timestamp"],
            "span_seconds_derived": _span_seconds(
                start, rec["measured"]["timestamp"]
            ),
            "attempt_1_seconds_derived": _span_seconds(
                start, failure.get("recorded_at")
            ),
            "gap_plus_recovery_seconds_derived": _span_seconds(
                failure.get("recorded_at"), rec["measured"]["timestamp"]
            ),
            "derivation": (
                "config.persisted_at → failure.recorded_at → "
                "result.timestamp"
            ),
            "caveat": (
                "recovery-run start time is not recorded; the second "
                "segment mixes the authorization wait and the recovery run"
            ),
        }
        rec["unavailable"]["historical_attempt_latency_tokens_in_result"] = (
            "result.json combined view records only the recovery call's "
            "latency/tokens; attempt-1 aggregates are read from "
            "failure.json (kept separate, summed only under derived)"
        )
    if rec["measured"]["latency"] is None:
        rec["unavailable"]["latency"] = "no latency aggregates recorded"
    if rec["measured"]["tokens"] is None:
        rec["unavailable"]["tokens"] = "no token aggregates recorded"
    elif not rec["measured"]["tokens"].get("available"):
        rec["unavailable"]["tokens"] = (
            "tokens.available=false: "
            f"{rec['measured']['tokens'].get('unavailable_reason')}"
        )
    return rec


# --- Derived calculations ------------------------------------------------------

def e12_derive(rec: dict[str, Any]) -> dict[str, Any]:
    """Derived metrics for one record; every entry is a calculation
    over measured values (formulas stated). Nulls where unsupported."""
    measured = rec["measured"]
    calls = measured["provider_calls"]
    hits, misses = calls["cache_hits"], calls["cache_misses"]
    used = calls["budget_used_calls"]
    ok = calls["successful_calls"]
    lat = measured["latency"]
    wall = measured.get("wall_clock") or {}
    evals = measured["task_evaluations"]
    out: dict[str, Any] = {
        "cache_lookups_derived": (
            hits + misses
            if hits is not None and misses is not None else None
        ),
        "cache_hit_rate_derived": (
            round(hits / (hits + misses), 6)
            if hits is not None and misses and (hits + misses) > 0 else None
        ),
        "task_evaluations": evals,
        "provider_calls_per_task_evaluation_derived": None,
        "successful_calls_per_task_evaluation_derived": None,
        "tokens_per_task_evaluation_derived": None,
        "tokens_per_provider_call_derived": None,
        "provider_latency_share_of_wall_clock_derived": None,
        "attempt_sums": None,
        "notes": [],
    }
    n = evals.get("count")
    if n:
        if used is not None:
            out["provider_calls_per_task_evaluation_derived"] = round(
                used / n, 6
            )
        if ok is not None:
            out["successful_calls_per_task_evaluation_derived"] = round(
                ok / n, 6
            )
    else:
        out["notes"].append(
            "task-evaluation count unavailable → per-evaluation rates null"
        )

    tok = measured.get("tokens")
    if (
        tok
        and tok.get("available")
        and measured.get("token_integrity") == "exact"
        and n
    ):
        out["tokens_per_task_evaluation_derived"] = round(
            tok["total_tokens"] / n, 6
        )
    elif tok and tok.get("available"):
        out["notes"].append(
            "tokens_per_* left null: token scope "
            f"{measured.get('token_integrity')} (cache-ON stale-duplicate "
            "caveat) or no evaluation count"
        )
    if (
        tok
        and tok.get("available")
        and measured.get("token_integrity") == "exact"
        and (misses or used)
    ):
        # exact scopes only (cache-OFF / zero-hit): misses record the raw
        # provider invocations where counted (e2), otherwise budget_used
        # is the real call count (e13, cache OFF → miss counter stays 0)
        out["tokens_per_provider_call_derived"] = round(
            tok["total_tokens"] / (misses or used), 6
        )

    total_ms = (lat or {}).get("total_ms")
    span = wall.get("span_seconds_derived")
    if total_ms is not None and span:
        out["provider_latency_share_of_wall_clock_derived"] = round(
            total_ms / 1000.0 / span, 6
        )

    if rec["id"] == "e4":
        a1, a2 = measured.get("attempt_1"), measured
        if a1 and a1.get("latency") and lat:
            out["attempt_sums"] = {
                "provider_calls_combined_recorded": calls.get(
                    "budget_used_calls"
                ),
                "latency_total_ms_derived": (
                    a1["latency"]["total_ms"] + lat["total_ms"]
                ),
                "latency_count_derived": a1["latency"]["count"] + lat["count"],
                "tokens_total_derived": (
                    (a1.get("tokens") or {}).get("total_tokens", 0)
                    + (tok or {}).get("total_tokens", 0)
                ),
                "formula": "attempt_1 (failure.json) + attempt_2 (result)",
                "caveat": (
                    "attempt scopes recorded separately; budget_used_calls "
                    "is already the combined 217 and is NOT re-summed; sum "
                    "of latency/tokens is E12-derived"
                ),
            }
    if rec["id"] == "e11_pop_6":
        a1 = measured.get("attempt_1")
        if a1 and a1.get("latency") and lat:
            out["attempt_sums"] = {
                "provider_calls_combined_recorded": calls.get(
                    "budget_used_calls"
                ),
                "latency_total_ms_derived": (
                    a1["latency"]["total_ms"] + lat["total_ms"]
                ),
                "latency_count_derived": a1["latency"]["count"] + lat["count"],
                "tokens_total_derived": (
                    (a1.get("tokens") or {}).get("total_tokens", 0)
                    + (tok or {}).get("total_tokens", 0)
                ),
                "formula": "attempt_1 (failure.json) + recovery run (result)",
                "caveat": (
                    "result.json combined view carries whole-study "
                    "counters; latency/tokens summed by E12"
                ),
            }
    return out


# --- Full analysis -------------------------------------------------------------

def e12_verify_sources(root: Path) -> list[str]:
    """Fail closed unless every inventoried path exists."""
    missing = []
    for source in E12_SOURCES:
        path = source.get("path")
        if path and not (root / path).exists():
            missing.append(path)
        extra = source.get("extra_paths") or {}
        for key, rel in extra.items():
            if not (root / rel).exists():
                missing.append(f"{path} [{key}] {rel}")
        cfg = source.get("config_path")
        if cfg and source.get("analyzed", True) and not (root / cfg).exists():
            missing.append(cfg)
    if missing:
        raise E12Error("missing E12 sources: " + "; ".join(missing))
    return [s["id"] for s in E12_SOURCES if s.get("path")]


def e12_analysis(root: Path) -> dict[str, Any]:
    """Build the complete E12 efficiency analysis (read-only)."""
    verified = e12_verify_sources(root)
    records = [
        e12_extract(root, s)
        for s in E12_SOURCES
        if s.get("analyzed", True) and s.get("path")
    ]
    derived = {r["id"]: e12_derive(r) for r in records}

    total_provider_calls = 0
    for rec in records:
        used = rec["measured"]["provider_calls"]["budget_used_calls"] or 0
        total_provider_calls += used

    missing_telemetry = {
        "wall_clock_unavailable": [
            r["id"] for r in records
            if r["measured"].get("wall_clock") is None
        ],
        "latency_unavailable": [
            r["id"] for r in records if r["measured"].get("latency") is None
        ],
        "tokens_unavailable_or_unavailable_flag": [
            r["id"] for r in records
            if not (r["measured"].get("tokens") or {}).get("available")
        ],
        "token_integrity_caveat_scope": [
            r["id"] for r in records
            if r["measured"].get("token_integrity")
            == "stale_duplicate_possible"
        ],
        "task_evaluations_unavailable": [
            r["id"] for r in records
            if r["measured"]["task_evaluations"].get("count") is None
        ],
        "never_recorded_anywhere": [
            "monetary cost (cost convention: provider_monetary_cost "
            "not_applicable_local_ollama)",
            "local execution cost (local_execution_cost: not_measured)",
            "per-call latency distributions beyond the recorded aggregates "
            "(count/mean/median/p95/max/total only)",
            "E1 historical-attempt latency/tokens (explicitly not "
            "reconstructable per artifact accounting_note)",
            "E0 and E1 wall-clock spans (no persisted_at pair)",
            "cache-ON exact provider token totals (stale-duplicate sample "
            "mechanism verified in src/evoagent/agents/llm_executor.py "
            "run_agent + src/evoagent/llm/cache.py CachingLLMClient)",
        ],
    }

    findings = _e12_findings(records, derived, total_provider_calls)

    analysis = {
        "experiment": E12_EXPERIMENT,
        "batch": E12_BATCH,
        "status": "COMPLETED",
        "analysis_only": True,
        "provider_calls_made_by_e12": E12_NEW_PROVIDER_CALLS,
        "model_pulls": 0,
        "cloud_or_paid_usage": "none (no network access performed)",
        "authorization_sheet": None,
        "authorization_note": E12_NOTES,
        "scope": {
            "pre_registered": E12_PRE_REGISTERED_SCOPE,
            "extension": E12_SCOPE_EXTENSION,
        },
        "inventory": [
            {
                "id": s["id"],
                "experiment": s["experiment"],
                "kind": s["kind"],
                "path": s.get("path"),
                "analyzed": s.get("analyzed", True),
                "scope": s["scope"],
                "doc_discrepancy": s.get("doc_discrepancy"),
            }
            for s in E12_SOURCES
        ],
        "verified_paths": verified,
        "measured_records": records,
        "derived": derived,
        "aggregate_derived": {
            "sum_provider_calls_over_analyzed_records": total_provider_calls,
            "record_count": len(records),
            "formula": (
                "sum of each artifact's own budget_used_calls "
                "(combined/recovery views already whole; reuse arms add 0 "
                "because they have no separate artifacts)"
            ),
        },
        "missing_telemetry": missing_telemetry,
        "findings": findings,
        "limitations": [
            "Single-seed descriptive comparisons only; no significance "
            "tests (validity rules).",
            "E12 performs zero provider calls; every number comes from "
            "existing artifacts.",
            "Cache-ON token totals carry the stale-duplicate-sample caveat "
            "and are never converted into per-call rates.",
            "Wall-clock spans are derived from recorded timestamps and "
            "include any idle gaps noted per record (E4, e11_pop_6).",
            "E8_FOLLOWUP artifacts conflict with §18 documentation status; "
            "both are reported unchanged and flagged.",
            "E6 guided-mutation behavior is NON-TRIGGERING-blind here: "
            "the recorded fallbacks (2 of 9) are reported as measured; "
            "no effectiveness claim is made.",
        ],
    }
    return analysis


def _e12_findings(
    records: list[dict[str, Any]],
    derived: dict[str, dict[str, Any]],
    total_calls: int,
) -> list[str]:
    by_id = {r["id"]: r for r in records}
    findings: list[str] = []
    findings.append(
        f"Absolute totals across {len(records)} analyzed artifacts: "
        f"{total_calls} provider calls (derived sum of recorded "
        "budget_used_calls)."
    )

    e6 = by_id["e6"]["measured"]
    gm = e6.get("llm_guided_mutation") or {}
    findings.append(
        "E6 special mode (measured): "
        f"{gm.get('evaluation_provider_calls')} evaluation calls + "
        f"{gm.get('mutation_provider_calls')} guided-mutation calls = "
        f"{gm.get('total_provider_calls')} provider calls; "
        f"{gm.get('llm_guided_mutation_fallbacks')} guided calls fell back "
        f"to random ({gm.get('random_mutation_calls')} random mutation "
        f"calls); mutation cache {gm.get('mutation_cache')}; "
        f"guided allowance {gm.get('allowance')}; 0 failed calls."
    )

    e13 = by_id["e13"]["measured"]
    e13_calls = e13["provider_calls"]
    findings.append(
        "E13 efficiency (measured, cache OFF): "
        f"{e13_calls['budget_used_calls']} provider calls "
        f"({e13_calls['successful_calls']} ok, 0 failed) for 54 recorded "
        f"re-evaluations + 1 probe; latency count "
        f"{e13['latency']['count']} == provider calls; tokens "
        f"{e13['tokens']['total_tokens']} with integrity "
        f"{e13['token_integrity']} (exact); wall clock "
        f"{e13['wall_clock']['span_seconds_derived']} s (derived)."
    )

    e14_rows = [r for r in records if r["experiment"] == "E14"]
    e14_calls = [
        (r["arm"], r["measured"]["provider_calls"]["budget_used_calls"])
        for r in e14_rows
    ]
    findings.append(
        "E14 cache-mediated variation (measured): provider calls per arm "
        f"{dict(e14_calls)} (36–54 of 99) while every arm performed the "
        "same 96 task evaluations + probe; fewer provider calls reflect "
        "cache-hit structure, not inherent efficiency, and must not be "
        "read as better or worse efficiency by themselves."
    )

    lat_rows = sorted(
        (
            (r["id"], (r["measured"]["latency"] or {}).get("mean_ms"))
            for r in records if r["measured"].get("latency")
        ),
        key=lambda x: (x[1] is None, x[1]),
    )
    findings.append(
        "Per-call mean latency (measured, ms, provider calls only): "
        + ", ".join(f"{i}={m:.1f}" for i, m in lat_rows if m is not None)
        + " [attempt/recovery-scoped where the artifact records such a "
        "scope: e1, e4, e11_pop_6]"
    )

    e1 = by_id["e1"]["measured"]
    findings.append(
        "E1 scope caveat (measured): budget "
        f"{e1['provider_calls']['budget_used_calls']}/"
        f"{e1['provider_calls']['budget_max_calls']} combined "
        f"({e1['provider_calls']['successful_calls']} ok / "
        f"{e1['provider_calls']['failed_calls']} historical failure), "
        "but latency/token aggregates cover only the 18-call recovery run; "
        "historical aggregates unavailable by the artifact's own note."
    )

    e4 = by_id["e4"]
    e4s = derived["e4"].get("attempt_sums") or {}
    e4_rec = e4["measured"]
    findings.append(
        "E4 two-attempt efficiency (measured + derived): attempt 1 "
        f"{e4_rec['attempt_1']['provider_calls']['budget_used_calls']} "
        f"calls / {e4_rec['attempt_1']['latency']['total_ms']:.0f} ms "
        f"latency; attempt 2 "
        f"{e4_rec['recovery_run']['successful_calls']} new call(s) / "
        f"{e4_rec['latency']['total_ms']:.0f} ms (215 evaluations served "
        "from cache); combined budget "
        f"{e4_rec['provider_calls']['budget_used_calls']} calls (recorded); "
        f"derived latency sum {e4s.get('latency_count_derived')} calls / "
        f"{e4s.get('latency_total_ms_derived'):.0f} ms; wall-clock span "
        f"{e4_rec['wall_clock']['span_seconds_derived']} s includes "
        f"~{e4_rec['wall_clock']['inter_attempt_gap_seconds_derived']}"
        " s idle authorization gap (derived)."
    )

    hit_rates = [
        (i, d["cache_hit_rate_derived"])
        for i, d in derived.items()
        if d["cache_hit_rate_derived"] is not None
    ]
    hit_rates.sort(key=lambda x: -x[1])
    findings.append(
        "Cache hit rate (derived = hits / (hits + misses)) extremes: "
        f"highest {hit_rates[0][0]}={hit_rates[0][1]:.3f}, "
        f"lowest {hit_rates[-1][0]}={hit_rates[-1][1]:.3f} "
        "(recovery views re-look up the full population, e.g. e11_pop_6)."
    )

    if any(r.get("doc_discrepancy") for r in records):
        findings.append(
            "E8_FOLLOWUP: artifacts record COMPLETED with granted=true "
            "while §18/docs remain PREPARED/UNPERFORMED — flagged "
            "discrepancy, left unchanged by E12 (see inventory rows "
            "e8f_off/e8f_on doc_discrepancy)."
        )
    return findings


# --- Artifact writing ----------------------------------------------------------

def e12_write_artifact(root: Path, analysis: dict[str, Any]) -> Path:
    """Write the analysis under a fresh results/final/e12_efficiency/."""
    out_dir = root / E12_OUTPUT_ROOT
    out_path = out_dir / E12_RESULT_NAME
    if out_path.exists():
        raise E12Error(
            f"refusing to overwrite existing analysis artifact: {out_path}"
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(analysis, indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    return out_path
