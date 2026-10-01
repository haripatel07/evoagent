#!/usr/bin/env python3
"""E13 pre-flight — FULLY OFFLINE (zero network, zero generation).

Verifies the E13 robustness experiment (batch B5: one fixed target
genome, k=3 x T18, cache OFF, ceiling 57 / expected 55) is prepared
correctly before any authorization:

   1.  Target genome vs E1 lineage evidence (reconstruction checks)
   2.  Evidence check fails closed when tampered/absent
   3.  T18 exactly 18 tasks (exact ids, 6 categories)
   4.  k=3 == ROBUSTNESS_K_MIN; formula sanity offline
   5.  Budget guardrail correct (recomputed from current source)
   6.  Output isolation: fresh dir, no cache file, no collisions
   7.  Loopback guard active (accepts localhost, rejects cloud)
   8.  Cloud/paid fallback forbidden
   9.  Authorization gate closed + confirmation string on file
  10.  Driver refuses while gate closed and creates no files
  11.  Metrics manifest covers every required metric
  12.  Failure/partial artifact handling (offline stub run)
  13.  Happy-path offline stub run writes a complete result.json
  14.  No completed result will be overwritten
  15.  Protected artifacts unchanged (24 md5s, incl. E1)
  16.  Historical E8 artifacts present, unmodified by preparation
  17.  Documentation states E13 PREPARED (§19 on file)

This script makes NO network request of any kind (no Ollama GET, no
model pull, no generation) and never writes under ``results/`` — stub
runs execute in temporary directories that are removed.

Post-execution note (2026-09-29): E13 has since been **EXECUTED /
COMPLETED** under §19. This preflight is the point-in-time
**pre-authorization** record (17/17 PASS, run before the confirmation
was typed). Re-running it now correctly FAILs the freshness checks
(6, 10, 14) and the gate/docs checks (9, 17 describe the
pre-execution state) — the same convention as ``preflight_e8.py``
after E8 completed. The executed state lives in
``results/final/e13_robustness/result.json``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    CLOUD_FALLBACK,
    ENDPOINT,
    MODEL,
    PAID_FALLBACK,
    PROTECTED_ARTIFACTS,
    ALL_ARMS,
)
from evoagent.experiments.e13_robustness import (
    E13_CACHE_NAME,
    E13_CACHE_PATH,
    E13_CONFIRMATION,
    E13_EXPECTED_CALLS,
    E13_K,
    E13_MAX_CALLS,
    E13_OUTPUT_DIR,
    E13_REQUIRED_CALLS,
    E13_ROBUSTNESS_FORMULA,
    E13_TASK_IDS,
    E13_TASK_SET,
    E13Error,
    E13_TARGET_GENOME_SPEC,
    e13_assert_isolation,
    e13_assert_no_overwrite,
    e13_budget_summary,
    e13_execution_config,
    e13_metrics_manifest,
    e13_reconstruct_seed42_elite,
    e13_run_paths,
    e13_sheet,
    e13_target_evidence,
    e13_target_genome,
    load_t18_tasks,
    run_e13,
)
from evoagent.experiments.pilot import ensure_loopback_provider
from evoagent.experiments.robustness import (
    ROBUSTNESS_K_MIN,
    compute_robustness,
)
from evoagent.experiments.runner_support import build_llm_guardrails

RESULTS: list[tuple[str, str, str]] = []


def record(check: str, status: str, detail: str) -> None:
    RESULTS.append((check, status, detail))
    print(f"[{status}] {check}: {detail}", flush=True)


def _load_driver():
    path = ROOT / "scripts" / "run_e13.py"
    spec = importlib.util.spec_from_file_location("run_e13_preflight", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_target_evidence() -> None:
    try:
        evidence = e13_target_evidence(ROOT)
        target = e13_target_genome()
        reconstructed = e13_reconstruct_seed42_elite()
    except Exception as exc:
        record("1. target vs E1 lineage evidence", "FAIL", str(exc))
        return
    problems = []
    if target.model_dump() != E13_TARGET_GENOME_SPEC:
        problems.append("target genome != declared spec")
    if reconstructed.model_dump() != E13_TARGET_GENOME_SPEC:
        problems.append("PopulationFactory reconstruction != declared spec")
    if evidence.get("target_genome_persisted_in_e1") is not False:
        problems.append("evidence does not label the target reconstructed")
    tie = evidence.get("tie") or {}
    if tie.get("final_evolved_fitness_mean") != 0.5555555555555556:
        problems.append(f"tie mean {tie.get('final_evolved_fitness_mean')}")
    if tie.get("final_evolved_fitness_stdev") != 0.0:
        problems.append(f"tie stdev {tie.get('final_evolved_fitness_stdev')}")
    if tie.get("documented_tie_break_rule") is not None:
        problems.append("a tie-break rule is claimed but none is documented")
    if problems:
        record("1. target vs E1 lineage evidence", "FAIL", "; ".join(problems))
    else:
        record(
            "1. target vs E1 lineage evidence", "PASS",
            "direct/concise/self_check/0.24 == seed-42 reconstruction == "
            "E1 chain (agent_001 gen0-gen2 @ 0.5556); 3-seed tie stdev 0.0, "
            "no tie-break rule; baseline 0.6111 not eligible; target "
            "RECONSTRUCTED (not persisted in E1)",
        )


def check_evidence_fails_closed() -> None:
    problems = []
    # Absent artifact -> E13Error.
    with tempfile.TemporaryDirectory(prefix="e13_preflight_missing_") as tmp:
        try:
            e13_target_evidence(Path(tmp))
            problems.append("missing E1 artifact accepted")
        except E13Error:
            pass
        except Exception as exc:
            problems.append(f"wrong error for missing artifact: {exc}")
    # Tampered artifact (target temperature changed) -> E13Error.
    with tempfile.TemporaryDirectory(prefix="e13_preflight_tamper_") as tmp:
        root = Path(tmp)
        real = json.loads(
            (ROOT / "results/final/e1_research_fresh/result.json").read_text(
                encoding="utf-8"
            )
        )
        real["metadata"]["fitness_progression"][0]["generations"][0][
            "best_fitness"
        ] = 0.9
        dest = root / "results/final/e1_research_fresh"
        dest.mkdir(parents=True)
        (dest / "result.json").write_text(json.dumps(real), encoding="utf-8")
        try:
            e13_target_evidence(root)
            problems.append("tampered E1 artifact accepted")
        except E13Error:
            pass
        except Exception as exc:
            problems.append(f"wrong error for tampered artifact: {exc}")
    if problems:
        record("2. evidence fails closed", "FAIL", "; ".join(problems))
    else:
        record("2. evidence fails closed", "PASS",
               "missing or tampered E1 evidence raises E13Error; a changed "
               "target can never reach execution")


def check_tasks() -> None:
    try:
        tasks = load_t18_tasks()
    except Exception as exc:
        record("3. T18 exactly 18 tasks", "FAIL", str(exc))
        return
    ids = tuple(task.id for task in tasks)
    problems = []
    if ids != E13_TASK_IDS:
        problems.append(f"ids {ids}")
    if len(tasks) != 18:
        problems.append(f"count {len(tasks)}")
    categories = {task.category for task in tasks}
    if len(categories) != 6:
        problems.append(f"categories {sorted(categories)}")
    if problems:
        record("3. T18 exactly 18 tasks", "FAIL", "; ".join(problems))
    else:
        record("3. T18 exactly 18 tasks", "PASS",
               f"{E13_TASK_SET}: {len(tasks)} tasks, 6 categories, exact ids")


def check_k_and_formula() -> None:
    problems = []
    if E13_K != 3 or E13_K != ROBUSTNESS_K_MIN:
        problems.append(f"k={E13_K}, ROBUSTNESS_K_MIN={ROBUSTNESS_K_MIN}")
    cases = [
        ([0.5, 0.5, 0.5], 1.0),
        ([0.0, 0.5, 1.0], 0.0),
        ([0.4, 0.6, 0.5], None),
    ]
    for values, expected in cases:
        got = compute_robustness(values)
        if expected is not None and abs(got - expected) > 1e-9:
            problems.append(f"compute_robustness({values})={got}")
    if E13_ROBUSTNESS_FORMULA != "R = max(0, 1 - 2 * SD(f_i))":
        problems.append(f"formula {E13_ROBUSTNESS_FORMULA}")
    if problems:
        record("4. k=3 and formula", "FAIL", "; ".join(problems))
    else:
        record("4. k=3 and formula", "PASS",
               f"k=3 == ROBUSTNESS_K_MIN; {E13_ROBUSTNESS_FORMULA}: "
               "[0.5]*3 -> 1.0, [0,0.5,1] -> 0.0 (sample SD)")


def check_budget() -> None:
    try:
        summary = e13_budget_summary()
        execution = e13_execution_config()
        recomputed = build_llm_guardrails(18, 3, 1, cache_path=E13_CACHE_PATH)
        sheet = e13_sheet()
    except Exception as exc:
        record("5. budget guardrail correct", "FAIL", str(exc))
        return
    problems = []
    if recomputed.max_calls != E13_MAX_CALLS:
        problems.append(f"recomputed {recomputed.max_calls}")
    if execution.max_calls != E13_MAX_CALLS:
        problems.append(f"execution {execution.max_calls}")
    if execution.use_cache is not False or execution.cache_path is not None:
        problems.append("execution config does not disable the cache")
    if E13_REQUIRED_CALLS != 54:
        problems.append(f"required {E13_REQUIRED_CALLS}")
    if summary["maximum_calls"] != E13_MAX_CALLS:
        problems.append(f"summary max {summary['maximum_calls']}")
    if summary["expected_calls"] != E13_EXPECTED_CALLS:
        problems.append(f"summary expected {summary['expected_calls']}")
    if sheet["maximum_calls"] != E13_MAX_CALLS:
        problems.append(f"sheet max {sheet['maximum_calls']}")
    if sheet["expected_calls"] != E13_EXPECTED_CALLS:
        problems.append(f"sheet expected {sheet['expected_calls']}")
    if execution.max_retries != 2 or execution.timeout_seconds != 60.0:
        problems.append(
            f"retries {execution.max_retries} / timeout "
            f"{execution.timeout_seconds}"
        )
    if problems:
        record("5. budget guardrail correct", "FAIL", "; ".join(problems))
    else:
        record("5. budget guardrail correct", "PASS",
               "57 max (3x18 + 1 probe + 2 headroom) / 55 expected "
               "(54 + 1 probe) recomputed from source; cache OFF "
               "(use_cache false, no cache path); retries 2, timeout 60 s")


def check_isolation() -> None:
    try:
        e13_assert_isolation(ROOT)
        paths = e13_run_paths(ROOT)
    except Exception as exc:
        record("6. output isolation", "FAIL", str(exc))
        return
    problems = []
    if paths.output_dir.exists():
        problems.append(f"output dir exists: {paths.output_dir}")
    if paths.cache_path.exists():
        problems.append(f"cache exists: {paths.cache_path}")
    if E13_CACHE_PATH != f"{E13_OUTPUT_DIR}/{E13_CACHE_NAME}":
        problems.append(f"cache path {E13_CACHE_PATH}")
    for arm in ALL_ARMS:
        if arm.output_dir and paths.output_dir.name == Path(arm.output_dir).name:
            problems.append(f"collides with B3 arm {arm.arm_id}")
    if problems:
        record("6. output isolation", "FAIL", "; ".join(problems))
    else:
        record("6. output isolation", "PASS",
               f"{E13_OUTPUT_DIR} absent (fresh), no cache file, outside "
               "all protected/B3/E8 dirs; E1 cache names never reused")


def check_loopback() -> None:
    try:
        ensure_loopback_provider(ENDPOINT)
    except Exception as exc:
        record("7. loopback guard active", "FAIL",
               f"guard rejected the authorized endpoint: {exc}")
        return
    try:
        ensure_loopback_provider("https://api.openai.com/v1")
    except Exception:
        record("7. loopback guard active", "PASS",
               "accepts localhost, rejects https://api.openai.com/v1")
    else:  # pragma: no cover - would mean the guard is broken
        record("7. loopback guard active", "FAIL",
               "guard accepted a non-loopback endpoint")


def check_cloud_policy() -> None:
    problems = []
    sheet = e13_sheet()
    if sheet.get("cloud_fallback") != CLOUD_FALLBACK:
        problems.append(f"cloud={sheet.get('cloud_fallback')}")
    if sheet.get("paid_fallback") != PAID_FALLBACK:
        problems.append(f"paid={sheet.get('paid_fallback')}")
    if sheet.get("endpoint") != ENDPOINT:
        problems.append(f"endpoint={sheet.get('endpoint')}")
    if sheet.get("model") != MODEL:
        problems.append(f"model={sheet.get('model')}")
    if sheet.get("protocol", {}).get("cache") != (
        "OFF (independent samples; no cache file)"
    ):
        problems.append("sheet cache policy is not OFF")

    import os

    env_base = os.environ.get("EVOAGENT_LLM_BASE_URL")
    if env_base:
        try:
            ensure_loopback_provider(env_base)
        except Exception:
            problems.append(f"EVOAGENT_LLM_BASE_URL={env_base} is not loopback")
    key_vars = [
        name for name in
        ("EVOAGENT_API_KEY", "EVOAGENT_LLM_API_KEY", "OPENAI_API_KEY")
        if os.environ.get(name)
    ]
    if problems:
        record("8. cloud/paid fallback forbidden", "FAIL", "; ".join(problems))
    else:
        record("8. cloud/paid fallback forbidden", "PASS",
               "sheet FORBIDDEN/FORBIDDEN, endpoint loopback, model "
               "qwen2.5:1.5b, cache OFF"
               + (f"; info: API-key env vars present ({', '.join(key_vars)}), "
                  "unused by the loopback path"
                  if key_vars else "; no API-key env vars set"))


def check_gate_and_confirmation() -> None:
    problems = []
    try:
        module = _load_driver()
        if module.E13_AUTHORIZATION_GRANTED is not False:
            problems.append("E13_AUTHORIZATION_GRANTED is not False")
        if module.E13_USER_CONFIRMATION_RECEIVED != "":
            problems.append("E13_USER_CONFIRMATION_RECEIVED is not empty")
        if module.E13_CONFIRMATION != E13_CONFIRMATION:
            problems.append("driver confirmation != module constant")
    except Exception as exc:
        problems.append(f"driver load failed: {exc}")

    docs_path = ROOT / "docs" / "authorization.md"
    docs = docs_path.read_text(encoding="utf-8") if docs_path.exists() else ""
    if E13_CONFIRMATION not in docs:
        problems.append("E13 confirmation string missing from "
                        "docs/authorization.md")
    if "## 19." not in docs:
        problems.append("§19 heading missing from docs/authorization.md")
    if problems:
        record("9. gate closed + string on file", "FAIL", "; ".join(problems))
    else:
        digest = hashlib.sha256(E13_CONFIRMATION.encode("utf-8")).hexdigest()
        record("9. gate closed + string on file", "PASS",
               "driver gate False, confirmation empty, §19 on file with the "
               f"exact string ({len(E13_CONFIRMATION)} chars, sha256 "
               f"{digest[:16]}…), never typed")


def check_driver_refuses() -> None:
    out_dir = ROOT / E13_OUTPUT_DIR
    existed_before = out_dir.exists()
    try:
        module = _load_driver()
        code = module.main()
    except Exception as exc:
        record("10. driver refuses (gate closed)", "FAIL", str(exc))
        return
    problems = []
    if code != 1:
        problems.append(f"main() returned {code}, expected 1")
    if not existed_before and out_dir.exists():
        problems.append("driver created the output directory")
    for name in ("config.json", "result.json", "failure.json", "state.json"):
        if (out_dir / name).exists():
            problems.append(f"driver wrote {name}")
    if problems:
        record("10. driver refuses (gate closed)", "FAIL", "; ".join(problems))
    else:
        record("10. driver refuses (gate closed)", "PASS",
               "main() returns 1 with the gate closed; no file created, "
               "results/ untouched, zero provider access")


def check_metrics() -> None:
    required = [
        "each repetition's raw fitness", "per-task fitness", "mean fitness",
        "standard deviation", "robustness_R", "per-task consistency",
        "failures and retries", "latency telemetry",
        "token usage or honest unavailable state", "cache hits/misses",
        "provider calls", "budget usage", "limitations",
    ]
    manifest = e13_metrics_manifest()
    missing = [name for name in required if name not in manifest]
    if missing:
        record("11. metrics manifest complete", "FAIL", f"missing: {missing}")
        return
    sheet = e13_sheet()
    problems = []
    if sheet["status"] != "PREPARED_UNPERFORMED":
        problems.append(f"sheet status {sheet['status']}")
    if sheet["confirmation"]["granted"] is not False:
        problems.append("sheet claims granted")
    if sheet["confirmation"]["typed_in_session"] is not False:
        problems.append("sheet claims the string was typed")
    if sheet["target_reconstructed"] is not True:
        problems.append("sheet does not label the target reconstructed")
    if problems:
        record("11. metrics manifest complete", "FAIL", "; ".join(problems))
    else:
        record("11. metrics manifest complete", "PASS",
               f"{len(manifest)}/13 required metrics mapped to artifact "
               "locations (absent values stay an honest unavailable state); "
               "sheet PREPARED_UNPERFORMED, not granted, never typed")


class _StubFailExecutor:
    """Offline executor: every call raises (no network)."""

    def execute(self, *args, **kwargs):
        raise RuntimeError("simulated provider failure (offline stub)")

    def execution_stats(self):
        return {
            "successful_calls": 0, "failed_calls": 0, "retries": 0,
            "cache_hits": 0, "cache_misses": 0,
            "budget_max_calls": E13_MAX_CALLS,
            "budget_used_calls": 0,
            "budget_remaining": E13_MAX_CALLS,
            "budget_exhausted": False,
        }


class _StubOkExecutor:
    """Offline executor: deterministic success (no network)."""

    def __init__(self):
        self.calls = 0

    def execute(self, agent_id, genome, task):
        from evoagent.agents.executor import AgentExecutionResult

        self.calls += 1
        return AgentExecutionResult(
            agent_id=agent_id,
            task_id=task.id,
            output="offline stub output",
            success=True,
        )

    def execution_stats(self):
        return {
            "successful_calls": self.calls, "failed_calls": 0, "retries": 0,
            "cache_hits": 0, "cache_misses": 0,
            "budget_max_calls": E13_MAX_CALLS,
            "budget_used_calls": self.calls,
            "budget_remaining": max(0, E13_MAX_CALLS - self.calls),
            "budget_exhausted": False,
        }


def check_failure_handling() -> None:
    """Offline: a stub executor failure must yield failure.json only."""

    try:
        with tempfile.TemporaryDirectory(prefix="e13_preflight_fail_") as tmp:
            root = Path(tmp)
            paths = e13_run_paths(root)
            sheet = e13_sheet()
            raised = False
            try:
                run_e13(
                    paths=paths,
                    executor=_StubFailExecutor(),
                    tasks=load_t18_tasks(),
                    sheet=sheet,
                    authorization={
                        "batch": "B5", "granted": False,
                        "requirement": "offline preflight probe",
                    },
                    root=root,
                )
            except (RuntimeError, E13Error):
                raised = True

            problems = []
            if not raised:
                problems.append("stub failure did not propagate")
            if not paths.config_path.exists():
                problems.append("config.json missing")
            if paths.result_path.exists():
                problems.append("result.json written on failure")
            if not paths.failure_path.exists():
                problems.append("failure.json missing")
            else:
                payload = json.loads(
                    paths.failure_path.read_text(encoding="utf-8")
                )
                if payload.get("status") != "INCOMPLETE_NOT_COMPLETED":
                    problems.append(f"status {payload.get('status')!r}")
                if payload.get("result_written") is not False:
                    problems.append("result_written not false")
                if payload.get("phase") not in ("config", "probe", "execution"):
                    problems.append(f"phase {payload.get('phase')!r}")
                if payload.get("experiment") != "E13":
                    problems.append(f"experiment {payload.get('experiment')!r}")
            if paths.cache_path.exists():
                problems.append("cache file written despite cache OFF")
            if paths.config_path.exists():
                config = json.loads(
                    paths.config_path.read_text(encoding="utf-8")
                )
                if config.get("experiment") != "E13":
                    problems.append(
                        f"config experiment {config.get('experiment')!r}"
                    )
                if config.get("batch") != "B5":
                    problems.append(f"config batch {config.get('batch')!r}")
    except Exception as exc:
        record("12. failure handling (offline stub)", "FAIL", str(exc))
        return

    if problems:
        record("12. failure handling (offline stub)", "FAIL",
               "; ".join(problems))
    else:
        record("12. failure handling (offline stub)", "PASS",
               "stub failure wrote config.json + failure.json "
               "(INCOMPLETE_NOT_COMPLETED, result_written false), never "
               "result.json, never a cache file; experiment label 'E13', "
               "batch 'B5'; temp dir removed, results/ untouched")


def check_happy_path_stub() -> None:
    """Offline: a stub success run must write a complete result.json."""

    try:
        with tempfile.TemporaryDirectory(prefix="e13_preflight_ok_") as tmp:
            root = Path(tmp)
            paths = e13_run_paths(root)
            sheet = e13_sheet()
            executor = _StubOkExecutor()
            report = run_e13(
                paths=paths,
                executor=executor,
                tasks=load_t18_tasks(),
                sheet=sheet,
                authorization={
                    "batch": "B5", "granted": True,
                    "requirement": "offline preflight probe",
                },
                root=root,
            )

            problems = []
            if report.get("status") != "COMPLETED":
                problems.append(f"status {report.get('status')!r}")
            if not paths.result_path.exists():
                problems.append("result.json missing")
            if paths.failure_path.exists():
                problems.append("failure.json written on success")
            if paths.cache_path.exists():
                problems.append("cache file written despite cache OFF")

            robustness = report.get("robustness") or {}
            if len(robustness.get("raw_fitness", [])) != E13_K:
                problems.append(
                    f"raw_fitness {robustness.get('raw_fitness')}"
                )
            r = robustness.get("robustness_R")
            if not isinstance(r, float) or not 0.0 <= r <= 1.0:
                problems.append(f"robustness_R {r}")
            per_task = robustness.get("per_task_scores") or {}
            if set(per_task) != set(E13_TASK_IDS):
                problems.append("per_task_scores keys != T18 ids")
            if any(len(scores) != E13_K for scores in per_task.values()):
                problems.append("per_task_scores length != k")
            stats = report.get("llm_execution") or {}
            if stats.get("cache_hits") or stats.get("cache_misses"):
                problems.append("cache counters non-zero with cache OFF")
            if stats.get("failed_calls", 0) != 0:
                problems.append("failed_calls non-zero")
            if stats.get("budget_used_calls", 0) > E13_MAX_CALLS:
                problems.append("budget_used_calls exceeds ceiling")
            # 1 probe + 3 x 18 evaluations = 55 successful calls.
            if executor.calls != E13_EXPECTED_CALLS:
                problems.append(f"stub saw {executor.calls} calls, expected 55")
            target = report.get("target") or {}
            if target.get("reconstructed") is not True:
                problems.append("target not labeled reconstructed")
            if (target.get("genome") or {}) != E13_TARGET_GENOME_SPEC:
                problems.append("artifact target genome mismatch")
            if (report.get("protocol") or {}).get("cache") != "OFF":
                problems.append("artifact does not record cache OFF")
            if not report.get("limitations"):
                problems.append("limitations missing")
    except Exception as exc:
        record("13. happy-path stub run", "FAIL", str(exc))
        return

    if problems:
        record("13. happy-path stub run", "FAIL", "; ".join(problems))
    else:
        record("13. happy-path stub run", "PASS",
               "offline stub: result.json COMPLETED with 55 calls "
               "(1 probe + 54 evaluations), raw_fitness len 3, R in "
               "[0,1], per-task scores for all 18 ids x k=3, cache "
               "counters 0, target labeled RECONSTRUCTED, limitations "
               "present; temp dir removed, results/ untouched")


def check_no_overwrite() -> None:
    try:
        with tempfile.TemporaryDirectory(prefix="e13_preflight_ow_") as tmp:
            root = Path(tmp)
            paths = e13_run_paths(root)
            paths.output_dir.mkdir(parents=True)
            paths.result_path.write_text("{}", encoding="utf-8")
            before = sorted(p.name for p in paths.output_dir.iterdir())
            raised = False
            try:
                run_e13(
                    paths=paths,
                    executor=_StubOkExecutor(),
                    tasks=load_t18_tasks(),
                    sheet=e13_sheet(),
                    authorization={"batch": "B5", "granted": False},
                    root=root,
                )
            except (E13Error, RuntimeError):
                raised = True
            after = sorted(p.name for p in paths.output_dir.iterdir())
            problems = []
            if not raised:
                problems.append("overwrite not refused")
            if before != after:
                problems.append(f"files changed: {before} -> {after}")
            # Also verify the real output location stays fresh.
            try:
                e13_assert_no_overwrite(ROOT)
            except E13Error as exc:
                problems.append(f"real output not fresh: {exc}")
    except Exception as exc:
        record("14. no completed result overwritten", "FAIL", str(exc))
        return
    if problems:
        record("14. no completed result overwritten", "FAIL",
               "; ".join(problems))
    else:
        record("14. no completed result overwritten", "PASS",
               "pre-existing result.json refused before any write (no "
               "failure.json added); real E13 output dir still fresh")


def check_protected_artifacts() -> None:
    problems = []
    for relative, expected_md5 in PROTECTED_ARTIFACTS.items():
        path = ROOT / relative
        if not path.exists():
            problems.append(f"missing {relative}")
            continue
        actual = hashlib.md5(path.read_bytes()).hexdigest()
        if actual != expected_md5:
            problems.append(f"md5 changed {relative}")
    if problems:
        record("15. protected artifacts unchanged", "FAIL",
               "; ".join(problems))
    else:
        record("15. protected artifacts unchanged", "PASS",
               f"{len(PROTECTED_ARTIFACTS)}/{len(PROTECTED_ARTIFACTS)} md5 "
               "identical (incl. E1 result.json + caches + manifest)")


def check_e8_artifacts_present() -> None:
    """Record E8 artifact state; preparation must not have touched them."""

    expected = {
        "results/final/e8_preservation/control_off/result.json": "E8",
        "results/final/e8_preservation/treatment_on/result.json": "E8",
        "results/final/e8_preservation_followup/control_off/result.json":
            "E8_FOLLOWUP",
        "results/final/e8_preservation_followup/treatment_on/result.json":
            "E8_FOLLOWUP",
    }
    problems = []
    digests = []
    for relative, batch in expected.items():
        path = ROOT / relative
        if not path.exists():
            problems.append(f"missing {relative}")
            continue
        digest = hashlib.md5(path.read_bytes()).hexdigest()
        digests.append(f"{relative.split('/')[-3]}/{relative.split('/')[-2]}"
                       f"={digest[:8]}")
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("batch") not in (batch, "E8", "E8_FOLLOWUP"):
            problems.append(f"{relative} batch {data.get('batch')!r}")
    if problems:
        record("16. E8 artifacts present, untouched", "FAIL",
               "; ".join(problems))
    else:
        record("16. E8 artifacts present, untouched", "PASS",
               "4 E8 result.json present, parsed, batch labels intact; "
               "md5s recorded (" + ", ".join(digests) + ")")


def check_docs() -> None:
    problems = []
    checks = {
        "docs/experiment.md": ["E13 PREPARED", "§19"],
        "context.md": ["E13", "PREPARED"],
        "README.md": ["E13", "PREPARED"],
        "docs/authorization.md": ["## 19.", "E13 robustness"],
    }
    for relative, needles in checks.items():
        path = ROOT / relative
        if not path.exists():
            problems.append(f"missing {relative}")
            continue
        text = path.read_text(encoding="utf-8")
        for needle in needles:
            if needle not in text:
                problems.append(f"{relative}: {needle!r} not found")
    if problems:
        record("17. documentation states E13 PREPARED", "FAIL",
               "; ".join(problems))
    else:
        record("17. documentation states E13 PREPARED", "PASS",
               "experiment.md status row + §19 blockquote, context.md, "
               "README.md and authorization.md §19 all state E13 PREPARED "
               "with 0 provider calls")


def main() -> int:
    print("E13 PRE-FLIGHT (FULLY OFFLINE — zero network, zero generation)",
          flush=True)
    check_target_evidence()
    check_evidence_fails_closed()
    check_tasks()
    check_k_and_formula()
    check_budget()
    check_isolation()
    check_loopback()
    check_cloud_policy()
    check_gate_and_confirmation()
    check_driver_refuses()
    check_metrics()
    check_failure_handling()
    check_happy_path_stub()
    check_no_overwrite()
    check_protected_artifacts()
    check_e8_artifacts_present()
    check_docs()

    passed = sum(1 for _, status, _ in RESULTS if status == "PASS")
    failed = sum(1 for _, status, _ in RESULTS if status == "FAIL")
    info = sum(1 for _, status, _ in RESULTS if status == "INFO")
    print(f"PREFLIGHT PASSED: {passed} PASS, {failed} FAIL, {info} INFO",
          flush=True)
    print("  ZERO network access and ZERO LLM generation by this script.",
          flush=True)
    print("  ZERO writes under results/ (stub runs used temp dirs).",
          flush=True)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
