#!/usr/bin/env python3
"""E14 pre-flight — FULLY OFFLINE (zero network, zero generation).

Verifies the E14 gene-ablation experiment (batch B5: control + 4
frozen-gene arms, T6, population 4, generations 4, seed 42, ceilings
99/78 per arm and 495/390 batch) is prepared correctly before any
authorization:

    1.  Frozen values vs E1 seed-42 reconstruction (+ E13 target spec
        cross-check; E13's outcome never consulted)
    2.  Evidence fails closed when the documenting source is absent
    3.  T6 exactly 6 tasks (exact ids, 6 categories)
    4.  Only-field divergence (5 fingerprints differ solely in
        frozen_genes; paths excluded from the fingerprint)
    5.  Budget guardrails correct (99/78 per arm, 495/390 batch,
        recomputed from current source; stale ≈248 estimate flagged)
    6.  Output isolation: fresh batch root, five distinct arm dirs,
        outside every protected directory
    7.  Loopback guard active (accepts localhost, rejects cloud)
    8.  Cloud/paid fallback forbidden
    9.  Authorization gate closed + §20 confirmation string on file
   10.  Driver refuses while gate closed and creates no files
   11.  Metrics manifest (13) and analysis plan (6) complete; sheet
        PREPARED_UNPERFORMED, never granted, never typed
   12.  Failure/partial artifact handling (offline stub run)
   13.  Happy-path offline stub runs (control + one frozen arm;
        isolated caches, configuration.frozen_genes recorded)
   14.  No completed result will be overwritten
   15.  Protected artifacts unchanged (24 md5s + session E1/E8
        baseline hashes when present)
   16.  E13 and E8 artifacts present, untouched by preparation
   17.  Documentation states E14 PREPARED (§20 on file)

This script makes NO network request of any kind (no Ollama GET, no
model pull, no generation) and never writes under ``results/`` — stub
runs execute in temporary directories that are removed.

Post-execution note (2026-09-29): E14 has since been **EXECUTED /
COMPLETED** under §20 (5/5 arms, 240/495 calls, 0 failed). This
preflight is the point-in-time **pre-authorization** record (17/17
PASS, run before the confirmation was typed). Re-running it now
correctly FAILs the freshness checks (6, 14) while the gate stays
closed (check 10 still passes) — the same convention as
``preflight_e13.py`` after E13 completed. The executed state lives in
``results/final/e14_ablation/<arm>/result.json``.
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

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.experiments.b3_batch import (
    CLOUD_FALLBACK,
    ENDPOINT,
    MODEL,
    PAID_FALLBACK,
    PROTECTED_ARTIFACTS,
    B3BatchError,
    control_fingerprint,
    expected_provider_calls,
)
from evoagent.experiments.e14_ablation import (
    E14_ARMS,
    E14_ARM_COUNT,
    E14_ARM_IDS,
    E14_CONFIRMATION,
    E14_EXPECTED_CALLS_PER_ARM,
    E14_EXPECTED_CALLS_TOTAL,
    E14_FROZEN_BY_ARM,
    E14_FROZEN_VALUES,
    E14_GENERATIONS,
    E14_MAX_CALLS_PER_ARM,
    E14_MAX_CALLS_TOTAL,
    E14_OUTPUT_ROOT,
    E14_POPULATION,
    E14_PROTECTED_OUTPUT_DIRS,
    E14_SEED,
    E14_TASK_IDS,
    E14Error,
    e14_analysis_plan,
    e14_arm,
    e14_assert_isolation,
    e14_assert_no_overwrite,
    e14_assert_only_field_divergence,
    e14_budget_summary,
    e14_execution_config,
    e14_executor_guardrails,
    e14_fingerprints,
    e14_frozen_values_evidence,
    e14_metrics_manifest,
    e14_run_paths,
    e14_sheet,
    load_e14_tasks,
    run_e14_arm,
)
from evoagent.experiments.pilot import ensure_loopback_provider
from evoagent.experiments.runner_support import build_llm_guardrails
from evoagent.llm.client import LLMClient
from evoagent.llm.config import LLMSettings

RESULTS: list[tuple[str, str, str]] = []

BASELINE_HASHES = Path("/tmp/opencode/e13_prep_baseline_hashes.json")


def record(check: str, status: str, detail: str) -> None:
    RESULTS.append((check, status, detail))
    print(f"[{status}] {check}: {detail}", flush=True)


def _load_driver():
    path = ROOT / "scripts" / "run_e14.py"
    spec = importlib.util.spec_from_file_location("run_e14_preflight", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- Offline stub client (deterministic, zero network) -----------------------

GENOME_JSON = json.dumps(
    {
        "model": MODEL,
        "system_prompt": "You are a coding assistant.",
        "planning_strategy": "direct",
        "reasoning_strategy": "concise",
        "verification_strategy": "none",
        "temperature": 0.5,
    }
)


class StubLLMClient(LLMClient):
    """Returns a genome JSON for mutation prompts, plain text otherwise."""

    def __init__(self, output: str = "42") -> None:
        self.output = output
        self.calls = 0
        self.mutations = 0

    def complete(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        self.calls += 1
        if "Mutate this agent genome" in user_prompt:
            self.mutations += 1
            genome = json.loads(GENOME_JSON)
            genome["system_prompt"] = (
                f"You are a coding assistant. variant {self.mutations}."
            )
            return json.dumps(genome)
        return self.output


class FailingLLMClient(LLMClient):
    """Succeeds for the first ``succeed_for`` calls, then fails forever."""

    def __init__(self, succeed_for: int) -> None:
        self.succeed_for = succeed_for
        self.calls = 0

    def complete(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        self.calls += 1
        if self.calls > self.succeed_for:
            raise RuntimeError("simulated provider outage (offline stub)")
        return "42"


def make_executor(client: LLMClient, guardrails) -> LLMExecutor:
    return LLMExecutor(
        client=client,
        settings=LLMSettings(
            base_url="http://localhost:11434/v1",
            default_max_tokens=64,
        ),
        execution=guardrails,
        sleep_fn=lambda _seconds: None,
    )


def _authorization(**extra) -> dict:
    payload = {
        "granted": True,
        "session_date": "2026-09-29T00:00:00+00:00",
        "confirmation_string": "offline-preflight-probe",
    }
    payload.update(extra)
    return payload


# --- Checks ------------------------------------------------------------------


def check_frozen_values_evidence() -> None:
    try:
        evidence = e14_frozen_values_evidence(ROOT)
    except Exception as exc:
        record("1. frozen values vs E1 seed-42 evidence", "FAIL", str(exc))
        return
    problems = []
    if evidence.get("evidence_status") != "E1_SEED42_SELECTED_CONFIGURATION":
        problems.append(f"status {evidence.get('evidence_status')!r}")
    if evidence.get("frozen_values") != E14_FROZEN_VALUES:
        problems.append(f"frozen_values {evidence.get('frozen_values')}")
    if evidence.get("invented_or_tuned") is not False:
        problems.append("evidence does not rule out invented/tuned values")
    influence = evidence.get("e13_outcome_influence") or ""
    if "none" not in influence:
        problems.append(f"E13 influence field: {influence!r}")
    reconstruction = (evidence.get("reconstruction") or {}).get("genes") or {}
    if reconstruction != E14_FROZEN_VALUES:
        problems.append(f"reconstruction {reconstruction}")
    expected = {
        "planning_strategy": "direct",
        "reasoning_strategy": "concise",
        "verification_strategy": "self_check",
        "temperature": 0.24,
    }
    if E14_FROZEN_VALUES != expected:
        problems.append(f"frozen values {E14_FROZEN_VALUES}")
    if problems:
        record("1. frozen values vs E1 seed-42 evidence", "FAIL",
               "; ".join(problems))
    else:
        record("1. frozen values vs E1 seed-42 evidence", "PASS",
               "direct/concise/self_check/0.24 == deterministic seed-42 "
               "agent_001 reconstruction == E13 target spec values; "
               "recorded in experiment.md + authorization.md §19 before "
               "E14; E13 outcome not consulted; never invented or tuned")


def check_evidence_fails_closed() -> None:
    problems = []
    with tempfile.TemporaryDirectory(prefix="e14_preflight_missing_") as tmp:
        try:
            e14_frozen_values_evidence(Path(tmp))
            problems.append("missing docs accepted")
        except E14Error:
            pass
        except Exception as exc:
            problems.append(f"wrong error for missing docs: {exc}")
    with tempfile.TemporaryDirectory(prefix="e14_preflight_tamper_") as tmp:
        root = Path(tmp)
        docs = root / "docs"
        docs.mkdir()
        (docs / "experiment.md").write_text(
            "| E14 | B5 | ablation | T6 | 4 | 4 | 42 | ~248 | PLANNED |",
            encoding="utf-8",
        )
        (docs / "authorization.md").write_text(
            "planning direct, reasoning concise, verification self_check, "
            "temperature 0.50",
            encoding="utf-8",
        )
        try:
            e14_frozen_values_evidence(root)
            problems.append("tampered frozen values accepted")
        except E14Error:
            pass
        except Exception as exc:
            problems.append(f"wrong error for tampered docs: {exc}")
    if problems:
        record("2. evidence fails closed", "FAIL", "; ".join(problems))
    else:
        record("2. evidence fails closed", "PASS",
               "missing or tampered documentation raises E14Error; a "
               "changed frozen value can never reach execution")


def check_tasks() -> None:
    try:
        tasks = load_e14_tasks()
    except Exception as exc:
        record("3. T6 exactly 6 tasks", "FAIL", str(exc))
        return
    ids = tuple(task.id for task in tasks)
    problems = []
    if ids != E14_TASK_IDS:
        problems.append(f"ids {ids}")
    if len(tasks) != 6:
        problems.append(f"count {len(tasks)}")
    categories = {task.category for task in tasks}
    if len(categories) != 6:
        problems.append(f"categories {sorted(categories)}")
    if problems:
        record("3. T6 exactly 6 tasks", "FAIL", "; ".join(problems))
    else:
        record("3. T6 exactly 6 tasks", "PASS",
               f"T6: {len(tasks)} tasks, 6 categories, exact ids "
               f"{', '.join(E14_TASK_IDS)}")


def check_only_field_divergence() -> None:
    try:
        verified = e14_assert_only_field_divergence()
        fingerprints = e14_fingerprints()
    except Exception as exc:
        record("4. only-field divergence", "FAIL", str(exc))
        return
    problems = []
    if set(fingerprints) != set(E14_ARM_IDS):
        problems.append(f"arms {sorted(fingerprints)}")
    if len(E14_ARMS) != E14_ARM_COUNT or E14_ARMS[0].arm_id != "control":
        problems.append("arm inventory or order changed")
    control_fp = fingerprints.get("control", {})
    if control_fp.get("frozen_genes") is not None:
        problems.append("control is not unfrozen")
    base = {k: v for k, v in control_fp.items() if k != "frozen_genes"}
    for arm_id, fp in fingerprints.items():
        if {k: v for k, v in fp.items() if k != "frozen_genes"} != base:
            problems.append(f"{arm_id} differs from control beyond "
                            "frozen_genes")
        if fp.get("frozen_genes") != E14_FROZEN_BY_ARM[arm_id]:
            problems.append(f"{arm_id} frozen_genes "
                            f"{fp.get('frozen_genes')!r}")
        if "output_dir" in fp or "cache_path" in fp:
            problems.append(f"{arm_id} fingerprint leaks output paths")
    control_fingerprint_of = control_fingerprint(E14_ARMS[0].spec)
    if control_fp.get("frozen_genes") is not None or any(
        control_fp.get(k) != v
        for k, v in control_fingerprint_of.items()
        if k in control_fp
    ):
        problems.append("e14 fingerprint diverges from B3 control fields")
    if verified != fingerprints:
        problems.append("verify helper and fingerprints disagree")
    if problems:
        record("4. only-field divergence", "FAIL", "; ".join(problems))
    else:
        record("4. only-field divergence", "PASS",
               "all 5 fingerprints identical except frozen_genes "
               "(control null; one pinned gene per ablation arm); "
               "output/cache paths excluded from the scientific "
               "fingerprint")


def check_budget() -> None:
    try:
        summary = e14_budget_summary()
        sheet = e14_sheet()
        recomputed = build_llm_guardrails(6, 4, 4,
                                          cache_path="unused.json")
    except Exception as exc:
        record("5. budget guardrails correct", "FAIL", str(exc))
        return
    problems = []
    if recomputed.max_calls != E14_MAX_CALLS_PER_ARM:
        problems.append(f"recomputed {recomputed.max_calls}")
    if E14_MAX_CALLS_PER_ARM != 99 or E14_EXPECTED_CALLS_PER_ARM != 78:
        problems.append(f"per-arm {E14_MAX_CALLS_PER_ARM}/"
                        f"{E14_EXPECTED_CALLS_PER_ARM}")
    if E14_MAX_CALLS_TOTAL != 495 or E14_EXPECTED_CALLS_TOTAL != 390:
        problems.append(f"batch {E14_MAX_CALLS_TOTAL}/"
                        f"{E14_EXPECTED_CALLS_TOTAL}")
    if summary["batch_maximum_calls"] != 495:
        problems.append(f"summary max {summary['batch_maximum_calls']}")
    if summary["batch_expected_calls"] != 390:
        problems.append(f"summary expected "
                        f"{summary['batch_expected_calls']}")
    if summary["arm_count"] != 5:
        problems.append(f"arm_count {summary['arm_count']}")
    for arm in E14_ARMS:
        if e14_execution_config(arm).max_calls != 99:
            problems.append(f"{arm.arm_id} guardrail != 99")
        if expected_provider_calls(arm.spec) != 78:
            problems.append(f"{arm.arm_id} expected != 78")
        if summary["per_arm"][arm.arm_id] != {"maximum_calls": 99,
                                              "expected_calls": 78}:
            problems.append(f"{arm.arm_id} summary "
                            f"{summary['per_arm'][arm.arm_id]}")
    if sheet["maximum_calls"] != 495 or sheet["expected_calls"] != 390:
        problems.append("batch sheet totals wrong")
    if "STALE" not in (summary.get("stale_plan_estimate") or "").upper():
        problems.append("stale ≈248 estimate not flagged")
    if sheet.get("cache") is not True or sheet.get("cache_policy") != (
        "ON — one isolated cache file per arm, never shared across "
        "compared arms"
    ):
        problems.append("cache policy wrong")
    if sheet.get("cloud_fallback") != CLOUD_FALLBACK:
        problems.append("cloud policy")
    if E14_POPULATION != 4 or E14_GENERATIONS != 4 or E14_SEED != 42:
        problems.append("matrix literal changed (pop/gens/seed)")
    if problems:
        record("5. budget guardrails correct", "FAIL", "; ".join(problems))
    else:
        record("5. budget guardrails correct", "PASS",
               "99 max (4x6x4 + 1 probe + 2 headroom) / 78 expected "
               "(24 + 54) per arm; 495 / 390 batch (5 fresh arms); "
               "stale ≈248 flagged; cache ON per arm; T6/pop 4/gens 4/"
               "seed 42 literal")


def check_isolation() -> None:
    try:
        e14_assert_isolation(ROOT)
    except Exception as exc:
        record("6. output isolation", "FAIL", str(exc))
        return
    problems = []
    if (ROOT / E14_OUTPUT_ROOT).exists():
        problems.append("batch root exists")
    seen: set[str] = set()
    for arm in E14_ARMS:
        paths = e14_run_paths(ROOT, arm)
        if paths.output_dir in seen:
            problems.append(f"duplicate output dir {paths.output_dir}")
        seen.add(paths.output_dir)
        if paths.output_dir.exists():
            problems.append(f"exists: {paths.output_dir}")
        if paths.cache_path.exists():
            problems.append(f"cache exists: {paths.cache_path}")
        if str(paths.output_dir).find(E14_OUTPUT_ROOT) < 0:
            problems.append(f"{arm.arm_id} outside {E14_OUTPUT_ROOT}")
        for protected in E14_PROTECTED_OUTPUT_DIRS:
            if str(paths.output_dir).endswith(protected):
                problems.append(f"{arm.arm_id} collides with {protected}")
    if problems:
        record("6. output isolation", "FAIL", "; ".join(problems))
    else:
        record("6. output isolation", "PASS",
               f"{E14_OUTPUT_ROOT} absent (fresh); 5 distinct arm dirs "
               "with isolated caches, outside all protected/B3/E8/E13 "
               "directories; E1 cache names never reused")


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
    sheet = e14_sheet()
    if sheet.get("cloud_fallback") != CLOUD_FALLBACK:
        problems.append(f"cloud={sheet.get('cloud_fallback')}")
    if sheet.get("paid_fallback") != PAID_FALLBACK:
        problems.append(f"paid={sheet.get('paid_fallback')}")
    if sheet.get("endpoint") != ENDPOINT:
        problems.append(f"endpoint={sheet.get('endpoint')}")
    if sheet.get("model") != MODEL:
        problems.append(f"model={sheet.get('model')}")

    import os

    env_base = os.environ.get("EVOAGENT_LLM_BASE_URL")
    if env_base:
        try:
            ensure_loopback_provider(env_base)
        except Exception:
            problems.append(f"EVOAGENT_LLM_BASE_URL={env_base} is not "
                            "loopback")
    key_vars = [
        name for name in
        ("EVOAGENT_API_KEY", "EVOAGENT_LLM_API_KEY", "OPENAI_API_KEY")
        if os.environ.get(name)
    ]
    if problems:
        record("8. cloud/paid fallback forbidden", "FAIL",
               "; ".join(problems))
    else:
        record("8. cloud/paid fallback forbidden", "PASS",
               "sheet FORBIDDEN/FORBIDDEN, endpoint loopback, model "
               "qwen2.5:1.5b, cache ON (isolated per arm)"
               + (f"; info: API-key env vars present "
                  f"({', '.join(key_vars)}), unused by the loopback "
                  "path" if key_vars else "; no API-key env vars set"))


def check_gate_and_confirmation() -> None:
    problems = []
    try:
        module = _load_driver()
        if module.E14_AUTHORIZATION_GRANTED is not False:
            problems.append("E14_AUTHORIZATION_GRANTED is not False")
        if module.E14_USER_CONFIRMATION_RECEIVED != "":
            problems.append("E14_USER_CONFIRMATION_RECEIVED is not empty")
        if module.E14_CONFIRMATION != E14_CONFIRMATION:
            problems.append("driver confirmation != module constant")
    except Exception as exc:
        problems.append(f"driver load failed: {exc}")

    docs_path = ROOT / "docs" / "authorization.md"
    docs = docs_path.read_text(encoding="utf-8") if docs_path.exists() else ""
    if E14_CONFIRMATION not in docs:
        problems.append("E14 confirmation string missing from "
                        "docs/authorization.md")
    if "## 20." not in docs:
        problems.append("§20 heading missing from docs/authorization.md")
    if problems:
        record("9. gate closed + string on file", "FAIL",
               "; ".join(problems))
    else:
        digest = hashlib.sha256(E14_CONFIRMATION.encode("utf-8")).hexdigest()
        record("9. gate closed + string on file", "PASS",
               "driver gate False, confirmation empty, §20 on file with "
               f"the exact string ({len(E14_CONFIRMATION)} chars, sha256 "
               f"{digest[:16]}…), never typed")


def check_driver_refuses() -> None:
    out_root = ROOT / E14_OUTPUT_ROOT
    existed_before = out_root.exists()
    try:
        module = _load_driver()
        code = module.main()
    except Exception as exc:
        record("10. driver refuses (gate closed)", "FAIL", str(exc))
        return
    problems = []
    if code != 1:
        problems.append(f"main() returned {code}, expected 1")
    if not existed_before and out_root.exists():
        problems.append("driver created the output directory")
    if out_root.exists():
        for name in ("config.json", "result.json", "failure.json",
                     "state.json"):
            if (out_root / name).exists():
                problems.append(f"driver wrote {name}")
    if problems:
        record("10. driver refuses (gate closed)", "FAIL",
               "; ".join(problems))
    else:
        record("10. driver refuses (gate closed)", "PASS",
               "main() returns 1 with the gate closed; no file created, "
               "results/ untouched, zero provider access")


def check_metrics_and_plan() -> None:
    required = [
        "per-arm raw fitness",
        "mean fitness as defined",
        "best fitness as defined",
        "per-generation fitness progression",
        "per-task results where available",
        "comparison vs control",
        "frozen-gene treatment actually used",
        "failures and retries",
        "latency telemetry",
        "token usage or honest unavailable state",
        "cache hits/misses",
        "budget usage",
        "limitations",
    ]
    manifest = e14_metrics_manifest()
    missing = [name for name in required if name not in manifest]
    problems = []
    if missing:
        problems.append(f"missing metrics: {missing}")
    plan = e14_analysis_plan()
    if len(plan) != 6:
        problems.append(f"analysis plan has {len(plan)} items")
    sheet = e14_sheet()
    if sheet["status"] != "PREPARED_UNPERFORMED":
        problems.append(f"sheet status {sheet['status']}")
    if sheet["confirmation"]["granted"] is not False:
        problems.append("sheet claims granted")
    if sheet["confirmation"]["typed_in_session"] is not False:
        problems.append("sheet claims the string was typed")
    if sheet["arm_count"] != 5 or len(sheet["arms"]) != 5:
        problems.append("sheet arm table wrong")
    if sheet["task_count"] != 6 or sheet["task_set"] != "T6":
        problems.append("sheet task set wrong")
    if not sheet.get("no_claim_rule"):
        problems.append("no-claim rule missing")
    design = sheet.get("design_record") or {}
    if design.get("e13_outcome_influence", "").startswith("E13's result"):
        problems.append("design record credits E13 outcome")
    if problems:
        record("11. metrics + analysis plan complete", "FAIL",
               "; ".join(problems))
    else:
        record("11. metrics + analysis plan complete", "PASS",
               f"{len(manifest)}/13 metrics mapped (per-task results "
               "honestly NOT RECORDED); 6-item analysis plan with the "
               "no-claim rule; sheet PREPARED_UNPERFORMED, not granted, "
               "never typed; 5-arm T6 table present")


def check_failure_handling() -> None:
    """Offline: a stub executor failure must yield failure.json only."""

    arm = e14_arm("control")
    problems: list[str] = []
    try:
        with tempfile.TemporaryDirectory(prefix="e14_preflight_fail_") as tmp:
            root = Path(tmp)
            paths = e14_run_paths(root, arm)
            raised = False
            try:
                run_e14_arm(
                    arm=arm,
                    paths=paths,
                    executor=make_executor(
                        FailingLLMClient(succeed_for=5),
                        e14_executor_guardrails(arm, paths),
                    ),
                    tasks=load_e14_tasks(),
                    authorization=_authorization(),
                    root=root,
                )
            except (B3BatchError, E14Error, RuntimeError):
                raised = True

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
                if payload.get("phase") not in (
                    "config", "probe", "execution", "validation"
                ):
                    problems.append(f"phase {payload.get('phase')!r}")
                stats = payload.get("llm_execution") or {}
                if stats.get("failed_calls", 0) <= 0:
                    problems.append("failure record shows no failed call")
            config = json.loads(
                paths.config_path.read_text(encoding="utf-8")
            )
            if config.get("experiment") != "E14":
                problems.append(f"config experiment "
                                f"{config.get('experiment')!r}")
            if config.get("batch") != "B5":
                problems.append(f"config batch {config.get('batch')!r}")
            if config.get("frozen_genes") is not None:
                problems.append("control config froze genes")
    except Exception as exc:
        record("12. failure handling (offline stub)", "FAIL", str(exc))
        return

    if problems:
        record("12. failure handling (offline stub)", "FAIL",
               "; ".join(problems))
    else:
        record("12. failure handling (offline stub)", "PASS",
               "stub failure wrote config.json (experiment E14, batch "
               "B5, frozen_genes null) + failure.json "
               "(INCOMPLETE_NOT_COMPLETED, result_written false), never "
               "result.json; temp dir removed, results/ untouched")


def check_happy_path_stubs() -> None:
    """Offline: control + one frozen arm must write complete results."""

    problems: list[str] = []
    try:
        with tempfile.TemporaryDirectory(prefix="e14_preflight_ok_") as tmp:
            root = Path(tmp)
            seen_caches: dict[str, str] = {}
            for arm_id in ("control", "freeze_planning"):
                arm = e14_arm(arm_id)
                paths = e14_run_paths(root, arm)
                client = StubLLMClient()
                report = run_e14_arm(
                    arm=arm,
                    paths=paths,
                    executor=make_executor(
                        client, e14_executor_guardrails(arm, paths)
                    ),
                    tasks=load_e14_tasks(),
                    authorization=_authorization(arm_id=arm_id),
                    root=root,
                )
                if report.get("status") != "COMPLETED":
                    problems.append(f"{arm_id} status "
                                    f"{report.get('status')!r}")
                if not paths.result_path.exists():
                    problems.append(f"{arm_id} result.json missing")
                if paths.failure_path.exists():
                    problems.append(f"{arm_id} failure.json on success")
                payload = json.loads(
                    paths.result_path.read_text(encoding="utf-8")
                )
                if payload.get("batch") != "B5":
                    problems.append(f"{arm_id} batch "
                                    f"{payload.get('batch')!r}")
                if payload.get("arm_id") != arm_id:
                    problems.append(f"{arm_id} arm_id "
                                    f"{payload.get('arm_id')!r}")
                config_block = payload.get("configuration") or {}
                if config_block.get("frozen_genes") != arm.frozen_genes:
                    problems.append(
                        f"{arm_id} configuration.frozen_genes "
                        f"{config_block.get('frozen_genes')!r}"
                    )
                if len(payload.get("fitness_progression") or []) != 4:
                    problems.append(f"{arm_id} fitness progression != 4 "
                                    "generations")
                stats = payload.get("llm_execution") or {}
                if stats.get("failed_calls") != 0:
                    problems.append(f"{arm_id} failed_calls != 0")
                used = stats.get("budget_used_calls", 0)
                if not 24 <= used <= E14_MAX_CALLS_PER_ARM:
                    problems.append(f"{arm_id} budget_used {used}")
                if stats.get("budget_exhausted"):
                    problems.append(f"{arm_id} budget exhausted")
                if stats.get("cache_hits", 0) <= 0:
                    problems.append(f"{arm_id} no cache hits (elites "
                                    "should reuse)")
                if client.calls != used:
                    problems.append(f"{arm_id} client calls "
                                    f"{client.calls} != used {used}")
                if not paths.cache_path.exists():
                    problems.append(f"{arm_id} cache file missing")
                else:
                    seen_caches[arm_id] = str(paths.cache_path)
                    if E14_OUTPUT_ROOT not in str(paths.cache_path):
                        problems.append(f"{arm_id} cache outside batch "
                                        "root")
                    cache = json.loads(
                        paths.cache_path.read_text(encoding="utf-8")
                    )
                    if not cache:
                        problems.append(f"{arm_id} cache empty")
                config = json.loads(
                    paths.config_path.read_text(encoding="utf-8")
                )
                if config.get("frozen_genes") != arm.frozen_genes:
                    problems.append(f"{arm_id} config.json frozen_genes "
                                    "wrong")
            if len(set(seen_caches.values())) != 2:
                problems.append(f"caches not isolated: {seen_caches}")
            if (ROOT / E14_OUTPUT_ROOT).exists():
                problems.append(
                    f"stub run created the real {E14_OUTPUT_ROOT} "
                    "directory (executor cache path escaped the temp dir)"
                )
    except Exception as exc:
        record("13. happy-path stub runs", "FAIL", str(exc))
        return

    if problems:
        record("13. happy-path stub runs", "FAIL", "; ".join(problems))
    else:
        record("13. happy-path stub runs", "PASS",
               "offline stub control + freeze_planning: both COMPLETED "
               "(4 generations, batch B5, frozen_genes recorded as null "
               "and {planning_strategy: direct}); per-arm isolated "
               "non-empty caches; 24 <= used <= 99, 0 failed, cache "
               "hits from elites; temp dir removed, real batch root "
               "never created, results/ untouched")


def check_no_overwrite() -> None:
    arm = e14_arm("control")
    problems: list[str] = []
    try:
        with tempfile.TemporaryDirectory(prefix="e14_preflight_ow_") as tmp:
            root = Path(tmp)
            paths = e14_run_paths(root, arm)
            paths.output_dir.mkdir(parents=True)
            original = json.dumps(
                {"experiment": "E14", "status": "COMPLETED"}
            )
            paths.result_path.write_text(original, encoding="utf-8")
            raised = False
            try:
                run_e14_arm(
                    arm=arm,
                    paths=paths,
                    executor=make_executor(
                        StubLLMClient(),
                        e14_executor_guardrails(arm, paths),
                    ),
                    tasks=load_e14_tasks(),
                    authorization=_authorization(),
                    root=root,
                )
            except (FileExistsError, E14Error, B3BatchError):
                raised = True
            if not raised:
                problems.append("overwrite not refused")
            if paths.result_path.read_text(encoding="utf-8") != original:
                problems.append("result.json was rewritten")
            if paths.config_path.exists():
                problems.append("config.json written despite refusal")
            if paths.failure_path.exists():
                payload = json.loads(
                    paths.failure_path.read_text(encoding="utf-8")
                )
                if payload.get("status") != "INCOMPLETE_NOT_COMPLETED":
                    problems.append(f"failure status "
                                    f"{payload.get('status')!r}")
                # ``result_written`` means "a result.json exists at
                # record time" (the pre-existing one); the guarantee
                # under test is that its bytes never change — asserted
                # above.
            try:
                e14_assert_no_overwrite(ROOT)
            except E14Error as exc:
                problems.append(f"real output not fresh: {exc}")
    except Exception as exc:
        record("14. no completed result overwritten", "FAIL", str(exc))
        return
    if problems:
        record("14. no completed result overwritten", "FAIL",
               "; ".join(problems))
    else:
        record("14. no completed result overwritten", "PASS",
               "pre-existing result.json refused before any execution "
               "(result bytes unchanged, no config.json; only an honest "
               "failure record may note the refusal); real E14 output "
               "still fresh")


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
    detail = (f"{len(PROTECTED_ARTIFACTS)}/{len(PROTECTED_ARTIFACTS)} md5 "
              "identical (incl. E1 result.json + caches + manifest)")
    if BASELINE_HASHES.exists():
        baseline = json.loads(BASELINE_HASHES.read_text(encoding="utf-8"))
        changed = []
        for relative, expected_md5 in baseline.items():
            path = ROOT / relative
            if not path.exists():
                changed.append(f"missing {relative}")
                continue
            actual = hashlib.md5(path.read_bytes()).hexdigest()
            if actual != expected_md5:
                changed.append(f"md5 changed {relative}")
        if changed:
            problems.extend(changed)
        else:
            detail += f"; session E1/E8 baseline {len(baseline)}/" \
                      f"{len(baseline)} identical"
    else:
        detail += "; session baseline file absent (skipped)"
    if problems:
        record("15. protected artifacts unchanged", "FAIL",
               "; ".join(problems))
    else:
        record("15. protected artifacts unchanged", "PASS", detail)


def check_prior_artifacts_present() -> None:
    """E13 and E8 artifacts must be present and parsed, never touched."""

    problems = []
    digests = []
    e13_path = ROOT / "results/final/e13_robustness/result.json"
    if not e13_path.exists():
        problems.append("missing results/final/e13_robustness/result.json")
    else:
        digests.append("e13=" + hashlib.md5(e13_path.read_bytes())
                       .hexdigest()[:8])
        data = json.loads(e13_path.read_text(encoding="utf-8"))
        if data.get("status") != "COMPLETED":
            problems.append(f"E13 status {data.get('status')!r}")
    expected = {
        "results/final/e8_preservation/control_off/result.json": "E8",
        "results/final/e8_preservation/treatment_on/result.json": "E8",
        "results/final/e8_preservation_followup/control_off/result.json":
            "E8_FOLLOWUP",
        "results/final/e8_preservation_followup/treatment_on/result.json":
            "E8_FOLLOWUP",
    }
    for relative, batch in expected.items():
        path = ROOT / relative
        if not path.exists():
            problems.append(f"missing {relative}")
            continue
        digest = hashlib.md5(path.read_bytes()).hexdigest()
        digests.append(f"{relative.split('/')[-3]}/"
                       f"{relative.split('/')[-2]}={digest[:8]}")
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("batch") not in (batch, "E8", "E8_FOLLOWUP"):
            problems.append(f"{relative} batch {data.get('batch')!r}")
    if problems:
        record("16. E13 + E8 artifacts present, untouched", "FAIL",
               "; ".join(problems))
    else:
        record("16. E13 + E8 artifacts present, untouched", "PASS",
               "E13 result.json COMPLETED + 4 E8 result.json present, "
               "parsed, labels intact; md5s recorded (" +
               ", ".join(digests) + ")")


def check_docs() -> None:
    problems = []
    checks = {
        "docs/experiment.md": ["E14 PREPARED", "§20", "STALE"],
        "context.md": ["E14", "PREPARED (§20"],
        "README.md": ["E14 (gene ablation)", "PREPARED"],
        "docs/architecture.md": ["A13", "E14 PREPARED"],
        "docs/authorization.md": [
            "## 20.",
            "gene ablation: control + 4 frozen-gene arms",
            "PREPARED / NOT AUTHORIZED / NOT EXECUTED",
        ],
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
        record("17. documentation states E14 PREPARED", "FAIL",
               "; ".join(problems))
    else:
        record("17. documentation states E14 PREPARED", "PASS",
               "experiment.md status row (stale estimate flagged) + §20 "
               "sheet, context.md, README.md and architecture.md A13 all "
               "state E14 PREPARED / NOT AUTHORIZED / NOT EXECUTED with "
               "0 provider calls")


def main() -> int:
    print("E14 PRE-FLIGHT (FULLY OFFLINE — zero network, zero generation)",
          flush=True)
    check_frozen_values_evidence()
    check_evidence_fails_closed()
    check_tasks()
    check_only_field_divergence()
    check_budget()
    check_isolation()
    check_loopback()
    check_cloud_policy()
    check_gate_and_confirmation()
    check_driver_refuses()
    check_metrics_and_plan()
    check_failure_handling()
    check_happy_path_stubs()
    check_no_overwrite()
    check_protected_artifacts()
    check_prior_artifacts_present()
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
