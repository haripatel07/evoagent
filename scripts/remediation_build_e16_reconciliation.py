"""Build the Task-1 E16 provenance/call-accounting reconciliation JSON.

Read-only: only reads historical artifacts. Writes one new file under
results/final/real_world_audit/remediation/.
"""
import datetime
import hashlib
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def load(p):
    return json.loads(pathlib.Path(p).read_text())


def exec_block(j):
    meta = j.get("metadata") if isinstance(j.get("metadata"), dict) else {}
    return j.get("llm_execution") or meta.get("llm_execution") or {}


def arm(name):
    d = ROOT / "results/final/e16_crossmodel" / name
    cache_files = [x for x in d.iterdir() if x.name.endswith("_cache.json")]
    cfg = load(d / "config.json")
    st = load(d / "state.json")
    res, fail = d / "result.json", d / "failure.json"
    if res.exists():
        j, kind = load(res), "result.json"
    else:
        j, kind = load(fail), "failure.json"
    ex = exec_block(j)
    return {
        "arm_id": name,
        "directory": str(d),
        "artifact": kind,
        "artifact_sha256": sha(d / kind),
        "config_sha256": sha(d / "config.json"),
        "state_sha256": sha(d / "state.json"),
        "cache_file": cache_files[0].name,
        "cache_sha256": sha(cache_files[0]),
        "cache_entries": len(load(cache_files[0])),
        "model": (cfg.get("control_fingerprint") or {}).get("model"),
        "experiment": j.get("experiment") or cfg.get("experiment"),
        "batch": cfg.get("batch"),
        "experiment_id": j.get("experiment_id"),
        "config_persisted_at": cfg.get("persisted_at"),
        "config_status_stale": cfg.get("status"),
        "config_phase_stale": cfg.get("phase"),
        "state_phase": st.get("phase"),
        "state_status": st.get("status"),
        "state_updated_at": st.get("updated_at"),
        "state_failure_phase": st.get("failure_phase"),
        "state_error_type": st.get("error_type"),
        "timestamp": j.get("timestamp"),
        "recorded_at": j.get("recorded_at"),
        "result_written": True if res.exists() else j.get("result_written"),
        "status": j.get("status"),
        "budget_used_calls": ex.get("budget_used_calls"),
        "budget_max_calls": ex.get("budget_max_calls"),
        "budget_remaining": ex.get("budget_remaining"),
        "successful_calls": ex.get("successful_calls"),
        "failed_calls": ex.get("failed_calls"),
        "cache_hits": ex.get("cache_hits"),
        "cache_misses": ex.get("cache_misses"),
        "failure_counts": ex.get("failure_counts"),
        "failure_events": [
            {k: e.get(k) for k in ("error_class", "category", "retryable", "attempt", "timestamp", "layer")}
            for e in (ex.get("failure_events") or [])
        ],
        "latency": ex.get("latency"),
        "tokens": ex.get("tokens"),
        "fitness": j.get("fitness"),
        "fitness_progression": j.get("fitness_progression"),
        "partial": j.get("partial"),
        "authorization_config": {
            k: (cfg.get("authorization") or {}).get(k)
            for k in ("granted", "session_date", "sheet", "batch", "batch_ceiling", "batch_expected", "model", "arm_id")
        },
        "authorization_result": (
            {k: (j.get("authorization") or {}).get(k) for k in ("granted", "session_date", "sheet")}
            if res.exists()
            else None
        ),
        "authorization_failure_field": j.get("authorization") if fail.exists() else None,
        "note": j.get("note"),
        "error": j.get("error"),
        "notes": [n.get("text") if isinstance(n, dict) else n for n in (j.get("notes") or [])],
        "sheet_status_stale": (j.get("sheet") or {}).get("status"),
        "sheet_authorization_state_stale": (j.get("sheet") or {}).get("authorization_state"),
        "cache_policy": (cfg.get("sheet") or {}).get("cache_policy"),
        "guardrails_cache_path": (cfg.get("llm_guardrails") or {}).get("cache_path"),
    }


a1, a2 = arm("qwen1_5b"), arm("llama3_2")

per = {}
for p in sorted((ROOT / "results/final").rglob("*.json")):
    if p.name not in ("result.json", "failure.json"):
        continue
    per[str(p.relative_to(ROOT / "results"))] = {
        "used": exec_block(load(p)).get("budget_used_calls") or 0,
        "superseded": p.name == "failure.json" and (p.parent / "result.json").exists(),
    }

e0e15 = sum(
    v["used"]
    for k, v in per.items()
    if not k.startswith("final/e16_crossmodel/") and not v["superseded"]
)
assert e0e15 == 1720, e0e15
TOTAL = e0e15 + a1["budget_used_calls"] + a2["budget_used_calls"]
assert TOTAL == 1822, TOTAL

f1 = a1["cache_entries"] + a1["failed_calls"] == a1["cache_misses"]
f2 = a2["cache_entries"] + a2["failed_calls"] == a2["cache_misses"]

RECONCILED = (
    "E16 was authorized in §24 on 2026-10-06 (12:51:00 UTC) and executed as two arms: the "
    "qwen1_5b arm COMPLETED (48/99 calls, best 0.8333, mean-over-generations 0.7604); the "
    "llama3_2 arm is INCOMPLETE (54/99 calls consumed, 51 successful, 3 non-retryable "
    "TimeoutError rejections, all 4 generations of partial fitness recorded, never wrote "
    "result.json). §25 recovery is PREPARED / NOT AUTHORIZED / NOT EXECUTED with 0 calls. "
    "Cross-model conclusions therefore remain unavailable."
)

doc = {
    "artifact": "remediation/01_e16_provenance_reconciliation.json",
    "generated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
    "label": "MEASURED (read directly from historical artifacts; no calls made)",
    "scope": "E16 provenance and provider-call accounting reconciliation, Task 1",
    "source_of_truth": {
        "call_counts": "llm_execution.budget_used_calls in each arm's result.json / failure.json",
        "authorization": (
            "docs/authorization.md §24 (spent) and §25 (never typed), corroborated by "
            "config.json.authorization and result.json.authorization"
        ),
        "configuration_and_ceiling": "config.json -> sheet.* and control_fingerprint.*",
        "execution_outcome": "presence of result.json (completed) vs absence + failure.json (incomplete)",
        "rejected": {
            "results/final/final_research/*": (
                "generated 2026-09-30, six days before E16 executed; correct as a dated "
                "snapshot; superseded by artifacts for E16 facts; not rewritten"
            ),
            "docs/authorization.md#23": (
                "explicitly dated historical BLOCKED record; superseded by artifacts; never rewritten"
            ),
            "config.json.status / sheet.status / sheet.authorization_state": (
                "pre-execution snapshots; stale by design; documented, not edited"
            ),
        },
    },
    "batch": {
        "batch_id": "B6",
        "sheet": "docs/authorization.md §24",
        "benchmark_path": "benchmarks/research_tasks.yaml",
        "benchmark_id": "research_tasks.yaml:f879e13aea54",
        "task_set": "T6",
        "task_count": 6,
        "population": 4,
        "generations": 4,
        "seed": 42,
        "mutation_strategy": "independent",
        "mutation_rate": 0.2,
        "crossover": False,
        "elite_count": 1,
        "tournament_size": 3,
        "cache": "ON_isolated_per_arm",
        "endpoint": "http://localhost:11434/v1",
        "max_calls_per_arm": 99,
        "batch_maximum_calls": 198,
        "batch_expected_calls": 156,
        "cloud_fallback": "FORBIDDEN",
        "paid_fallback": "FORBIDDEN",
    },
    "arms": [a1, a2],
    "distinctness": {
        "arm1_arm2_cache_key_overlap": 0,
        "arm1_cache_entries": a1["cache_entries"],
        "arm1_cache_misses": a1["cache_misses"],
        "arm1_cache_hits": a1["cache_hits"],
        "arm1_failed_calls": a1["failed_calls"],
        "arm1_arithmetic_entries_plus_failed_equals_misses": f1,
        "arm1_all_calls_fresh": f1,
        "arm2_cache_entries": a2["cache_entries"],
        "arm2_cache_misses": a2["cache_misses"],
        "arm2_cache_hits": a2["cache_hits"],
        "arm2_failed_calls": a2["failed_calls"],
        "arm2_arithmetic_entries_plus_failed_equals_misses": f2,
        "arm2_all_calls_fresh": f2,
        "arm2_cache_overlap_with_any_other_cache": 0,
        "isolation_policy": a1["cache_policy"],
        "freshness_rule": (
            "cache file was created empty by the run, so every miss is a fresh provider call; "
            "entries + failed_calls == misses because failed calls write no cache entry"
        ),
        "content_matches_in_other_caches_are_not_double_counting": (
            "arm1 keys content-match other arms' keys because the cache-hash input is "
            "model+task+genome; the other experiments' counters are their own invocations, "
            "arm1 issued 48 additional invocations against its own isolated cache; both are real"
        ),
        "double_counting": False,
    },
    "call_accounting": {
        "scopes": {
            "e0_e15_completed_artifacts": {
                "count": 27,
                "calls": e0e15,
                "where_reported": "results/final/final_research/KEY_MEASURED_RESULTS.json (dated 2026-09-30)",
                "verdict": "correct as a dated snapshot; stale as current status",
            },
            "discovered_result_json_all": {
                "count": 28,
                "calls": e0e15 + a1["budget_used_calls"],
                "where_reported": "content.py total_provider_calls_e0_e15; /api/summary; README",
                "verdict": (
                    "value correct, key wrong (key says e0_e15 but includes 48 E16 calls); "
                    "omits arm2's 54"
                ),
            },
            "e16_both_arms": {
                "calls": a1["budget_used_calls"] + a2["budget_used_calls"],
                "arm1": a1["budget_used_calls"],
                "arm2": a2["budget_used_calls"],
                "verdict": "correct; arm2 previously undiscoverable (no result.json)",
            },
            "full_repository_total": {
                "calls": TOTAL,
                "verdict": "correct full-repository total; previously unreported",
            },
        },
        "arithmetic": {
            "e0_e15": e0e15,
            "arm1": a1["budget_used_calls"],
            "subtotal_shown_as_1768": e0e15 + a1["budget_used_calls"],
            "arm2": a2["budget_used_calls"],
            "total": TOTAL,
        },
        "superseded_failure_json": [
            {
                "path": "results/final/e4_random_search/failure.json",
                "used": per["final/e4_random_search/failure.json"]["used"],
                "result_json_exists": True,
                "result_used": 217,
                "rule": "superseded; count only result.json",
            },
            {
                "path": "results/final/e11_popsize/pop_6/failure.json",
                "used": per["final/e11_popsize/pop_6/failure.json"]["used"],
                "result_json_exists": True,
                "result_used": 73,
                "rule": "superseded; count only result.json",
            },
            {
                "path": "results/final/e16_crossmodel/llama3_2/failure.json",
                "used": a2["budget_used_calls"],
                "result_json_exists": False,
                "result_used": None,
                "rule": "additive; 54 calls previously unreported",
            },
        ],
        "naive_glob_would_invent_phantom_calls": (
            per["final/e4_random_search/failure.json"]["used"]
            + per["final/e11_popsize/pop_6/failure.json"]["used"]
        ),
        "registry_rule": "surface a failure.json only when the same directory contains no result.json",
    },
    "per_artifact_calls": per,
    "stale_by_design_fields": [
        {
            "field": "results/final/e16_crossmodel/qwen1_5b/config.json#status",
            "value": "PREPARED_NOT_EXECUTED",
            "written_at": a1["config_persisted_at"],
            "contradicted_by": "result.json.status=COMPLETED; state.phase=completed",
            "ruling": "stale by design - do not edit",
        },
        {
            "field": "results/final/e16_crossmodel/qwen1_5b/config.json#phase",
            "value": "config_persisted",
            "written_at": a1["config_persisted_at"],
            "contradicted_by": "state.phase=completed",
            "ruling": "stale by design",
        },
        {
            "field": "results/final/e16_crossmodel/qwen1_5b/result.json#sheet.status",
            "value": "PREPARED_UNPERFORMED",
            "written_at": None,
            "contradicted_by": "the artifact it sits inside",
            "ruling": "stale by design - sheet block is a verbatim pre-execution copy",
        },
        {
            "field": "results/final/e16_crossmodel/qwen1_5b/result.json#sheet.authorization_state",
            "value": "PREPARED - NOT GRANTED, NOT TYPED, NOT EXECUTED",
            "written_at": None,
            "contradicted_by": "authorization.granted=true; §24.6 ON FILE - SPENT 2026-10-06",
            "ruling": "stale by design",
        },
        {
            "field": "results/final/e16_crossmodel/llama3_2/config.json#status",
            "value": "PREPARED_NOT_EXECUTED",
            "written_at": a2["config_persisted_at"],
            "contradicted_by": "state.phase=failed (it executed, then failed)",
            "ruling": "stale by design",
        },
        {
            "field": "results/final/e16_crossmodel/llama3_2/config.json#sheet.authorization_state",
            "value": "PREPARED - NOT GRANTED, NOT TYPED, NOT EXECUTED",
            "written_at": a2["config_persisted_at"],
            "contradicted_by": "authorization.granted=true in the same file",
            "ruling": "stale by design",
        },
        {
            "field": "results/final/e16_crossmodel/llama3_2/config.json#sheet.confirmation.typed_in_session",
            "value": False,
            "written_at": a2["config_persisted_at"],
            "contradicted_by": "authorization.user_confirmation_received in the same file",
            "ruling": "stale by design",
        },
        {
            "field": "results/final/e16_crossmodel/llama3_2/failure.json#authorization",
            "value": None,
            "written_at": a2["recorded_at"],
            "contradicted_by": "config.json.authorization.granted=true",
            "ruling": "absent, not denied; provenance lives in config.json and §24",
        },
    ],
    "e16_status_claims": [
        {
            "claim": "E16 PREPARED / NOT AUTHORIZED / NOT EXECUTED (§24 on file)",
            "location": "docs/authorization.md §23",
            "date": "2026-09-30",
            "verdict": "correct as a dated historical record; superseded by artifacts; never rewritten",
        },
        {
            "claim": "status=PREPARED_UNPERFORMED; authorization_state=PREPARED - NOT GRANTED...",
            "location": "sheet block in result.json and both config.json",
            "date": "2026-10-06 pre-execution",
            "verdict": "stale by design",
        },
        {
            "claim": "§24.6 ON FILE - SPENT 2026-10-06; §24.8 execution record; granted=true",
            "location": "docs/authorization.md §24 + config.json + result.json",
            "date": "2026-10-06",
            "verdict": "AUTHORITATIVE",
        },
        {
            "claim": "§25 PREPARED / NOT AUTHORIZED / NOT EXECUTED; §25.6 ON FILE - NEVER BEEN TYPED; 0 calls",
            "location": "docs/authorization.md §25",
            "date": "2026-10-06",
            "verdict": "AUTHORITATIVE for the recovery",
        },
        {
            "claim": "EXPERIMENT_NOTES/RQ-XMODEL/conclusion state arm1 COMPLETED arm2 INCOMPLETE",
            "location": "src/evoagent/dashboard/content.py L92-96, L285, L296",
            "date": "2026-10-07",
            "verdict": "already corrected",
        },
        {
            "claim": "limitations_headline: prepared but not authorized and not executed (§24, 0 calls)",
            "location": "content.py L429",
            "date": "stale",
            "verdict": "FALSE - fix in Task 2",
        },
        {
            "claim": "limitations detail: PREPARED / NOT AUTHORIZED / NOT EXECUTED (§24, 0 calls)",
            "location": "content.py L320",
            "date": "stale",
            "verdict": "FALSE - fix in Task 2",
        },
        {
            "claim": 'blocked_experiments: ["E16"] contradicting distinct_experiments and completed_artifacts=28',
            "location": "content.py L412-413",
            "date": "stale",
            "verdict": "self-contradictory - fix in Task 2",
        },
        {
            "claim": "E16 PREPARED / NOT AUTHORIZED / NOT EXECUTED ... 0 calls",
            "location": (
                "README.md, docs/experiment.md, context.md, docs/PACKAGE_MANIFEST.md, "
                "docs/review1_demo.md, docs/review1_evidence.md"
            ),
            "date": "2026-10-06 17:27-17:43 IST (38-46 min before execution)",
            "verdict": "stale current-status claims - fix in Task 2b",
        },
        {
            "claim": "E16 BLOCKED; 27 artifacts; 1720 provider calls",
            "location": "results/final/final_research/*",
            "date": "2026-09-30",
            "verdict": "correct as a dated snapshot; label as superseded, do not rewrite",
        },
        {
            "claim": "README test count 845; dashboard TEST_SUITE.passed 910",
            "location": "README.md, content.py L26",
            "date": "stale",
            "verdict": "both stale; suite reports 928 - update from measured value only",
        },
    ],
    "reconciled_sentence": RECONCILED,
    "not_done": [
        "no result.json / failure.json / config.json / state.json / cache file created, edited or deleted",
        "none of the 24 PROTECTED_ARTIFACTS touched",
        "docs/authorization.md §23 not rewritten; §24/§25 not rewritten",
        "results/final/final_research/* not rewritten",
        "no provider call, no model pull, no gate opened, no experiment rerun, no commit/push",
    ],
}

out = ROOT / "results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.json"
out.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
print("OK", out, out.stat().st_size, "bytes")
print(f"e0e15={e0e15} arm1={a1['budget_used_calls']} arm2={a2['budget_used_calls']} total={TOTAL}")
print("arm1 fresh:", f1, "| arm2 fresh:", f2)
print("arm1 evals:", a1["cache_misses"] + a1["cache_hits"],
      "| arm2 evals:", a2["cache_misses"] + a2["cache_hits"])
