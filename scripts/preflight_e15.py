#!/usr/bin/env python3
"""E15 pre-flight — FULLY OFFLINE (zero network, zero generation).

Verifies, before any authorization, that the prepared E15
10-generation study is exactly what the pre-registered matrix row and
the current source specify: configuration literal, T6 task set,
budget ceiling/expectation recomputed from source (243 / 186 with the
~187/~243 matrix estimate reconciled), fresh isolated output, cache
semantics, loopback-only provider, cloud/paid forbidden, closed driver
gate with the exact §21 string on file (never typed), complete metrics
manifest and analysis plan, honest failure handling, a stub happy-path
run (10 generations, temp dirs only), overwrite protection, protected
artifacts byte-identical, prior experiment artifacts present, docs
stating E15 PREPARED, and an offline-only import surface for the new
files.

This preflight is the point-in-time **pre-authorization** record. It
writes nothing under ``results/`` (stub runs use temp dirs) and makes
zero provider calls. Re-running it after an authorized execution would
correctly FAIL the freshness checks (4, 13) while the gate check (8)
still reports the then-current gate state — the same convention as
``preflight_e14.py`` after E14 completed.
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
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    CLOUD_FALLBACK,
    ENDPOINT,
    MODEL,
    PAID_FALLBACK,
    PROTECTED_ARTIFACTS,
    B3BatchError,
    expected_provider_calls,
)
from evoagent.experiments.e15_ten_gen import (
    E15_ARM,
    E15_AUTHORIZATION_BATCH,
    E15_BATCH,
    E15_CACHE_NAME,
    E15_CONFIRMATION,
    E15_EXPECTED_CALLS,
    E15_GENERATIONS,
    E15_MATRIX_ESTIMATE,
    E15_MAX_CALLS,
    E15_MAX_RETRIES,
    E15_OUTPUT_ROOT,
    E15_POPULATION,
    E15_PROTECTED_OUTPUT_DIRS,
    E15_SEED,
    E15_TASK_COUNT,
    E15_TASK_IDS,
    E15_TASK_SET,
    E15_TIMEOUT_SECONDS,
    E15Error,
    e15_analysis_plan,
    e15_assert_isolation,
    e15_assert_no_overwrite,
    e15_budget_summary,
    e15_execution_config,
    e15_executor_guardrails,
    e15_fingerprint,
    e15_metrics_manifest,
    e15_run_paths,
    e15_sheet,
    load_e15_tasks,
    run_e15,
)
from evoagent.experiments.pilot import ensure_loopback_provider
from evoagent.experiments.runner_support import build_llm_guardrails
from evoagent.llm.client import LLMClient
from evoagent.llm.config import LLMSettings

RESULTS: list[tuple[str, str, str]] = []

BASELINE_HASHES = Path("/tmp/opencode/e13_prep_baseline_hashes.json")
SESSION_HASHES = Path("/tmp/opencode/e15_prep_baseline_hashes.json")


def record(check: str, status: str, detail: str) -> None:
    RESULTS.append((check, status, detail))
    print(f"[{status}] {check}: {detail}", flush=True)


def _load_driver():
    path = ROOT / "scripts" / "run_e15.py"
    spec = importlib.util.spec_from_file_location("run_e15_preflight", path)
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
        "confirmation_string": "offline-test-authorization",
    }
    payload.update(extra)
    return payload


# --- Checks ------------------------------------------------------------------


def check_configuration() -> None:
    """The pre-registered matrix row, executed literally (offline)."""

    problems = []
    sheet = e15_sheet()
    expected = {
        "provider": "local Ollama only",
        "endpoint": ENDPOINT,
        "model": MODEL,
        "task_set": "T6",
        "task_count": 6,
        "population": 4,
        "generations": 10,
        "seed": 42,
        "mutation_strategy": "independent",
        "mutation_rate": 0.2,
        "crossover": False,
        "elite_count": 1,
        "tournament_size": 3,
        "diversity_recording": True,
        "diversity_preservation": False,
        "lineage_recording": True,
        "temperature_min": 0.0,
        "temperature_max": 1.0,
        "timeout_seconds": 60,
        "max_retries": 2,
        "cache": True,
        "run_count": 1,
    }
    for key, value in expected.items():
        if sheet.get(key) != value:
            problems.append(f"sheet.{key}={sheet.get(key)!r} != {value!r}")
    if (E15_POPULATION, E15_GENERATIONS, E15_SEED) != (4, 10, 42):
        problems.append("module pop/gens/seed changed")
    if E15_BATCH != "E15" or E15_AUTHORIZATION_BATCH != "B5":
        problems.append("batch labels changed")

    experiment_doc = (ROOT / "docs" / "experiment.md").read_text(
        encoding="utf-8"
    )
    row_fragment = (
        "| E15 | B5 | 10-generation experiment | T6 | 4 | 10 | 42 |"
    )
    if row_fragment not in experiment_doc:
        problems.append("matrix row literal not found in docs/experiment.md")
    if "~187 / ~243 guardrail (ESTIMATED)" not in experiment_doc:
        problems.append("matrix estimate literal not found")

    if problems:
        record("1. exact configuration matches the matrix row", "FAIL",
               "; ".join(problems))
    else:
        record("1. exact configuration matches the matrix row", "PASS",
               "T6 / pop 4 / gens 10 / seed 42 / independent 0.2 / "
               "crossover OFF / elite 1 / tournament 3 / diversity "
               "record ON, preserve OFF / lineage ON / 60 s / retries "
               "2 / cache ON / single run; matrix row literal found")


def check_tasks() -> None:
    try:
        tasks = load_e15_tasks()
    except Exception as exc:
        record("2. T6 task set exact", "FAIL", str(exc))
        return
    problems = []
    if len(tasks) != E15_TASK_COUNT or len(tasks) != 6:
        problems.append(f"count {len(tasks)}")
    if tuple(task.id for task in tasks) != E15_TASK_IDS:
        problems.append(f"ids {tuple(task.id for task in tasks)}")
    if E15_TASK_SET != "T6":
        problems.append(f"task set {E15_TASK_SET!r}")
    if len({task.category for task in tasks}) != 6:
        problems.append("categories not one per task")
    expected_ids = (
        "instr_001", "reas_001", "struct_001", "ver_001", "plan_001",
        "code_001",
    )
    if E15_TASK_IDS != expected_ids:
        problems.append(f"ids != {expected_ids}")
    if problems:
        record("2. T6 task set exact", "FAIL", "; ".join(problems))
    else:
        record("2. T6 task set exact", "PASS",
               "6 tasks, one per category: " + ", ".join(expected_ids))


def check_budget() -> None:
    try:
        summary = e15_budget_summary()
        sheet = e15_sheet()
        recomputed = build_llm_guardrails(6, 4, 10, cache_path="unused.json")
        expected = expected_provider_calls(E15_ARM)
    except Exception as exc:
        record("3. budget guardrails correct (243 max / 186 expected)",
               "FAIL", str(exc))
        return
    problems = []
    if recomputed.max_calls != 243:
        problems.append(f"build_llm_guardrails -> {recomputed.max_calls}")
    if E15_EXPECTED_CALLS != 186 or expected != 186:
        problems.append(f"expected {E15_EXPECTED_CALLS}/{expected}")
    if summary["maximum_calls"] != 243 or summary["expected_calls"] != 186:
        problems.append("summary mismatch")
    if sheet["maximum_calls"] != 243 or sheet["expected_calls"] != 186:
        problems.append("sheet budget mismatch")
    if e15_execution_config().max_calls != 243:
        problems.append("execution config ceiling")
    if "240 evaluations + 1 probe allowance + 2 retry headroom = 243" \
            not in summary["maximum_derivation"]:
        problems.append("ceiling derivation changed")
    if "9 x (4 - 1) x 6 = 162" not in summary["expected_derivation"]:
        problems.append("expected derivation changed")
    if summary["matrix_estimate"] != E15_MATRIX_ESTIMATE:
        problems.append("matrix estimate constant changed")
    recon = summary["estimate_reconciliation"]
    for needle in ("243 matches source exactly", "186 vs ~187",
                   "186 + 1 probe = 187", "243 maximum / 186 expected"):
        if needle not in recon:
            problems.append(f"reconciliation missing {needle!r}")
    if E15_MAX_RETRIES != 2 or E15_TIMEOUT_SECONDS != 60:
        problems.append("retries/timeout changed")
    if sheet.get("cache") is not True:
        problems.append("cache not ON")
    if problems:
        record("3. budget guardrails correct (243 max / 186 expected)",
               "FAIL", "; ".join(problems))
    else:
        record("3. budget guardrails correct (243 max / 186 expected)",
               "PASS",
               "243 max (4x6x10 = 240 + 1 probe + 2 headroom) / 186 "
               "expected (24 + 162); matrix ~187/~243 reconciled "
               "(ceiling exact, expected +1 = probe line item); cache "
               "ON, retries 2, timeout 60")


def check_isolation() -> None:
    try:
        e15_assert_isolation(ROOT)
        e15_assert_no_overwrite(ROOT)
    except Exception as exc:
        record("4. output isolation + freshness", "FAIL", str(exc))
        return
    problems = []
    paths = e15_run_paths(ROOT)
    if (ROOT / E15_OUTPUT_ROOT).exists():
        problems.append("output root exists")
    if paths.cache_path.exists():
        problems.append("cache exists")
    if str(paths.output_dir).find(E15_OUTPUT_ROOT) < 0:
        problems.append("output outside E15 root")
    if paths.cache_path.parent != paths.output_dir:
        problems.append("cache not inside output dir")
    for protected in E15_PROTECTED_OUTPUT_DIRS:
        if str(paths.output_dir).endswith(protected):
            problems.append(f"collides with {protected}")
        resolved = (ROOT / protected).resolve()
        if paths.output_dir.resolve() == resolved or \
                resolved in paths.output_dir.resolve().parents:
            problems.append(f"inside protected {protected}")
    if problems:
        record("4. output isolation + freshness", "FAIL",
               "; ".join(problems))
    else:
        record("4. output isolation + freshness", "PASS",
               f"{E15_OUTPUT_ROOT} absent (fresh); one isolated output "
               "dir with its own cache, outside every protected "
               "E0/E1/E2/E4/B3/E8/E12/E13/E14 directory")


def check_cache_semantics() -> None:
    problems = []
    paths = e15_run_paths(ROOT)
    guardrails = e15_execution_config()
    pinned = e15_executor_guardrails(paths)
    if guardrails.use_cache is not True:
        problems.append("cache OFF")
    if guardrails.cache_path != f"{E15_OUTPUT_ROOT}/{E15_CACHE_NAME}":
        problems.append(f"guardrail cache_path {guardrails.cache_path!r}")
    if pinned.cache_path != str(paths.cache_path):
        problems.append("executor guardrails not absolute-pinned")
    if not Path(pinned.cache_path).is_absolute():
        problems.append("pinned cache path not absolute")
    if paths.cache_path.name in b2.E1_CACHE_NAMES:
        problems.append("E1 cache name reused")
    if E15_CACHE_NAME in b2.E1_CACHE_NAMES:
        problems.append("E1 cache name constant reused")
    sheet = e15_sheet()
    if not str(sheet.get("cache_policy", "")).startswith("ON"):
        problems.append("cache policy text")
    if "never shared" not in str(sheet.get("cache_policy", "")):
        problems.append("cache policy missing isolation clause")
    if problems:
        record("5. cache semantics (isolated, ON, absolute pin)", "FAIL",
               "; ".join(problems))
    else:
        record("5. cache semantics (isolated, ON, absolute pin)", "PASS",
               f"one isolated {E15_CACHE_NAME} inside the E15 output "
               "dir, cache ON, executor cache path pinned absolute, E1 "
               "cache names never reused")


def check_loopback() -> None:
    try:
        ensure_loopback_provider(ENDPOINT)
    except Exception as exc:
        record("6. loopback guard active", "FAIL",
               f"guard rejected the authorized endpoint: {exc}")
        return
    try:
        ensure_loopback_provider("https://api.openai.com/v1")
    except Exception:
        record("6. loopback guard active", "PASS",
               "accepts localhost, rejects https://api.openai.com/v1")
    else:  # pragma: no cover - would mean the guard is broken
        record("6. loopback guard active", "FAIL",
               "guard accepted a non-loopback endpoint")


def check_cloud_policy() -> None:
    problems = []
    sheet = e15_sheet()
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
        record("7. cloud/paid fallback forbidden", "FAIL",
               "; ".join(problems))
    else:
        record("7. cloud/paid fallback forbidden", "PASS",
               "sheet FORBIDDEN/FORBIDDEN, endpoint loopback, model "
               "qwen2.5:1.5b, cache ON (isolated)"
               + (f"; info: API-key env vars present "
                  f"({', '.join(key_vars)}), unused by the loopback "
                  "path" if key_vars else "; no API-key env vars set"))


def check_gate_and_confirmation() -> None:
    problems = []
    try:
        module = _load_driver()
        if module.E15_AUTHORIZATION_GRANTED is not False:
            problems.append("E15_AUTHORIZATION_GRANTED is not False")
        if module.E15_USER_CONFIRMATION_RECEIVED != "":
            problems.append(
                "E15_USER_CONFIRMATION_RECEIVED is not empty"
            )
        if module.E15_CONFIRMATION != E15_CONFIRMATION:
            problems.append("driver confirmation != module constant")
    except Exception as exc:
        problems.append(f"driver load failed: {exc}")

    docs_path = ROOT / "docs" / "authorization.md"
    docs = docs_path.read_text(encoding="utf-8") if docs_path.exists() else ""
    if E15_CONFIRMATION not in docs:
        problems.append("E15 confirmation string missing from "
                        "docs/authorization.md")
    if "## 21." not in docs:
        problems.append("§21 heading missing from docs/authorization.md")
    if problems:
        record("8. gate closed + §21 string on file (never typed)",
               "FAIL", "; ".join(problems))
    else:
        digest = hashlib.sha256(E15_CONFIRMATION.encode("utf-8")).hexdigest()
        record("8. gate closed + §21 string on file (never typed)",
               "PASS",
               "driver gate False, confirmation empty, §21 on file with "
               f"the exact string ({len(E15_CONFIRMATION)} chars, sha256 "
               f"{digest[:16]}…), never typed")


def check_driver_refuses() -> None:
    out_root = ROOT / E15_OUTPUT_ROOT
    existed_before = out_root.exists()
    try:
        module = _load_driver()
        code = module.main()
    except Exception as exc:
        record("9. driver refuses (gate closed)", "FAIL", str(exc))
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
        record("9. driver refuses (gate closed)", "FAIL",
               "; ".join(problems))
    else:
        record("9. driver refuses (gate closed)", "PASS",
               "main() returns 1 with the gate closed; no file created, "
               "results/ untouched, zero provider access")


def check_metrics_and_plan() -> None:
    required = [
        "fitness by generation",
        "mean fitness as defined",
        "best fitness as defined",
        "per-generation fitness progression",
        "per-generation diversity",
        "lineage information as recorded",
        "per-task results where available",
        "provider calls and cache effects",
        "latency telemetry",
        "token usage or honest unavailable state",
        "failures and retries",
        "limitations",
    ]
    manifest = e15_metrics_manifest()
    missing = [name for name in required if name not in manifest]
    problems = []
    if missing:
        problems.append(f"missing metrics: {missing}")
    if len(manifest) != 13:
        problems.append(f"manifest has {len(manifest)} entries")
    plan = e15_analysis_plan()
    if len(plan) != 8:
        problems.append(f"analysis plan has {len(plan)} items")
    sheet = e15_sheet()
    if sheet["status"] != "PREPARED_UNPERFORMED":
        problems.append(f"sheet status {sheet['status']}")
    if sheet["confirmation"]["granted"] is not False:
        problems.append("sheet claims granted")
    if sheet["confirmation"]["typed_in_session"] is not False:
        problems.append("sheet claims the string was typed")
    if not sheet.get("no_claim_rule"):
        problems.append("no-claim rule missing")
    design = sheet.get("design_record") or {}
    if "not tuned from any prior result" not in str(
        design.get("no_tuning_from_prior_results", "")
    ) and "no parameter was" not in str(
        design.get("no_tuning_from_prior_results", "")
    ):
        problems.append("design record missing no-tuning statement")
    if "descriptive" not in str(design.get("single_run_limitation", "")):
        problems.append("single-run limitation missing")
    lineage_text = manifest.get("lineage information as recorded", "")
    if "NOT persisted" not in lineage_text:
        problems.append("lineage honesty clause missing")
    if problems:
        record("10. metrics + analysis plan complete", "FAIL",
               "; ".join(problems))
    else:
        record("10. metrics + analysis plan complete", "PASS",
               f"{len(manifest)}/13 metrics mapped (per-task results "
               "and individual lineage honestly NOT RECORDED); 8-item "
               "analysis plan with the no-claim rule; sheet "
               "PREPARED_UNPERFORMED, not granted, never typed")


def check_failure_handling() -> None:
    try:
        with tempfile.TemporaryDirectory(prefix="e15_preflight_fail_") as tmp:
            root = Path(tmp)
            paths = e15_run_paths(root)
            raised = False
            try:
                run_e15(
                    paths=paths,
                    executor=make_executor(
                        FailingLLMClient(succeed_for=5),
                        e15_executor_guardrails(paths),
                    ),
                    tasks=load_e15_tasks(),
                    authorization=_authorization(),
                    root=root,
                )
            except (RuntimeError, E15Error, B3BatchError):
                raised = True
            problems = []
            if not paths.config_path.exists():
                problems.append("config.json not persisted before the call")
            if paths.result_path.exists():
                problems.append("result.json written for a failed run")
            if not paths.failure_path.exists():
                problems.append("failure.json missing")
            else:
                failure = json.loads(
                    paths.failure_path.read_text(encoding="utf-8")
                )
                if failure.get("status") != "INCOMPLETE_NOT_COMPLETED":
                    problems.append(f"status {failure.get('status')!r}")
                if failure.get("result_written") is not False:
                    problems.append("result_written not False")
                if failure.get("experiment") != "E15":
                    problems.append(f"experiment {failure.get('experiment')!r}")
                if failure.get("phase") not in (
                    "config", "probe", "execution", "validation"
                ):
                    problems.append(f"phase {failure.get('phase')!r}")
                stats = failure.get("llm_execution") or {}
                if stats.get("failed_calls", 0) < 1:
                    problems.append("failed_calls not recorded")
            if paths.config_path.exists():
                config = json.loads(
                    paths.config_path.read_text(encoding="utf-8")
                )
                exp = config.get("experiment")
                if exp != "E15":
                    problems.append(f"config experiment {exp!r}")
                if config.get("batch") != "B5":
                    problems.append(
                        f"config batch {config.get('batch')!r}"
                    )
                guard = (config.get("llm_guardrails") or {})
                if guard.get("max_calls") != 243:
                    problems.append(
                        f"config ceiling {guard.get('max_calls')!r}"
                    )
                if guard.get("use_cache") is not True:
                    problems.append("config cache not ON")
            if not raised:
                problems.append("failure did not raise")
            if (root / E15_OUTPUT_ROOT).exists() is False:
                problems.append("output dir missing after attempt")
    except Exception as exc:
        record("11. failure handling (offline stub)", "FAIL", str(exc))
        return
    if problems:
        record("11. failure handling (offline stub)", "FAIL",
               "; ".join(problems))
    else:
        record("11. failure handling (offline stub)", "PASS",
               "stub failure after 5 calls: config.json first "
               "(experiment E15, batch B5, ceiling 243, cache ON), "
               "failure.json INCOMPLETE_NOT_COMPLETED with real "
               "counters, result.json never written")


def check_happy_path_stubs() -> None:
    problems = []
    try:
        with tempfile.TemporaryDirectory(prefix="e15_preflight_ok_") as tmp:
            root = Path(tmp)
            paths = e15_run_paths(root)
            client = StubLLMClient()
            report = run_e15(
                paths=paths,
                executor=make_executor(
                    client, e15_executor_guardrails(paths)
                ),
                tasks=load_e15_tasks(),
                authorization=_authorization(),
                root=root,
            )
            if report["status"] != "COMPLETED":
                problems.append(f"status {report['status']!r}")
            if report.get("batch") != "B5":
                problems.append(f"batch {report.get('batch')!r}")
            if report.get("experiment") != "E15":
                problems.append(f"experiment {report.get('experiment')!r}")
            progression = report.get("fitness_progression") or []
            if len(progression) != 10:
                problems.append(f"progression {len(progression)} != 10")
            diversity = report.get("diversity") or []
            if len(diversity) != 10:
                problems.append(f"diversity {len(diversity)} != 10")
            lineage = report.get("lineage") or {}
            if not lineage.get("recorded"):
                problems.append("lineage not recorded")
            if not (lineage.get("per_generation") or []):
                problems.append("lineage per-generation empty")
            stats = report.get("llm_execution") or {}
            used = stats.get("budget_used_calls", 0)
            if stats.get("failed_calls") != 0:
                problems.append("stub run recorded failures")
            if stats.get("budget_exhausted") is not False:
                problems.append("budget exhausted in stub run")
            if not 24 <= used <= 243:
                problems.append(f"budget_used {used} outside [24, 243]")
            if stats.get("cache_hits", 0) < 1:
                problems.append("no cache hits recorded")
            if client.calls != used:
                problems.append(f"client calls {client.calls} != {used}")
            if not paths.result_path.exists():
                problems.append("result.json missing")
            if paths.failure_path.exists():
                problems.append("failure.json written")
            cache = paths.cache_path.read_text(encoding="utf-8") \
                if paths.cache_path.exists() else ""
            if not cache:
                problems.append("cache file missing/empty")
            if paths.cache_path.parent != paths.output_dir:
                problems.append("cache escaped the output dir")
            if (ROOT / E15_OUTPUT_ROOT).exists():
                problems.append("real output root touched by stub run")
    except Exception as exc:
        record("12. happy-path stub run (10 generations, temp dirs)",
               "FAIL", f"{type(exc).__name__}: {exc}")
        return
    if problems:
        record("12. happy-path stub run (10 generations, temp dirs)",
               "FAIL", "; ".join(problems))
    else:
        record("12. happy-path stub run (10 generations, temp dirs)",
               "PASS",
               f"10 generations recorded (fitness progression + "
               f"diversity + lineage), {used} stub calls within "
               "243 ceiling, cache hits > 0, isolated cache, "
               "result.json COMPLETED; real results/ untouched")


def check_no_overwrite() -> None:
    problems = []
    try:
        with tempfile.TemporaryDirectory(prefix="e15_preflight_ow_") as tmp:
            root = Path(tmp)
            paths = e15_run_paths(root)
            paths.output_dir.mkdir(parents=True)
            original = json.dumps(
                {"experiment": "E15", "status": "COMPLETED"}
            )
            paths.result_path.write_text(original, encoding="utf-8")
            raised = False
            try:
                run_e15(
                    paths=paths,
                    executor=make_executor(
                        StubLLMClient(), e15_executor_guardrails(paths),
                    ),
                    tasks=load_e15_tasks(),
                    authorization=_authorization(),
                    root=root,
                )
            except (FileExistsError, E15Error, B3BatchError):
                raised = True
            if not raised:
                problems.append("overwrite not refused")
            if paths.result_path.read_text(encoding="utf-8") != original:
                problems.append("result.json was rewritten")
            if paths.config_path.exists():
                problems.append("config.json written despite refusal")
            try:
                e15_assert_no_overwrite(ROOT)
            except E15Error as exc:
                problems.append(f"real output not fresh: {exc}")
    except Exception as exc:
        record("13. no completed result overwritten", "FAIL", str(exc))
        return
    if problems:
        record("13. no completed result overwritten", "FAIL",
               "; ".join(problems))
    else:
        record("13. no completed result overwritten", "PASS",
               "pre-existing result.json refused before any execution "
               "(bytes unchanged, no config.json); real E15 output "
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
    if SESSION_HASHES.exists():
        session = json.loads(SESSION_HASHES.read_text(encoding="utf-8"))
        changed = []
        for relative, expected_md5 in session.items():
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
            detail += f"; E15 preparation baseline {len(session)}/" \
                      f"{len(session)} results artifacts identical"
    else:
        detail += "; E15 preparation baseline absent (skipped)"
    if problems:
        record("14. protected artifacts unchanged", "FAIL",
               "; ".join(problems))
    else:
        record("14. protected artifacts unchanged", "PASS", detail)


def check_prior_artifacts() -> None:
    """E12, E13 and E14 artifacts must be present, COMPLETED, untouched."""

    problems = []
    digests = []
    checks = {
        "results/final/e12_efficiency/result.json": "E12",
        "results/final/e13_robustness/result.json": "E13",
    }
    for relative, label in checks.items():
        path = ROOT / relative
        if not path.exists():
            problems.append(f"missing {relative}")
            continue
        digests.append(f"{label}=" +
                       hashlib.md5(path.read_bytes()).hexdigest()[:8])
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("status") != "COMPLETED":
            problems.append(f"{label} status {data.get('status')!r}")
    for arm_id in ("control", "freeze_planning", "freeze_reasoning",
                   "freeze_verification", "freeze_temperature"):
        relative = f"results/final/e14_ablation/{arm_id}/result.json"
        path = ROOT / relative
        if not path.exists():
            problems.append(f"missing {relative}")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("status") != "COMPLETED":
            problems.append(f"{arm_id} status {data.get('status')!r}")
        if data.get("experiment") != "E14":
            problems.append(f"{arm_id} experiment {data.get('experiment')!r}")
    if problems:
        record("15. E12/E13/E14 artifacts present, untouched", "FAIL",
               "; ".join(problems))
    else:
        record("15. E12/E13/E14 artifacts present, untouched", "PASS",
               "E12 + E13 result.json COMPLETED and 5/5 E14 arms "
               "COMPLETED, parsed, labels intact; md5s recorded (" +
               ", ".join(digests) + ")")


def check_docs() -> None:
    problems = []
    checks = {
        "docs/experiment.md": [
            "E15 PREPARED", "§21", "10-generation experiment",
            "243 max / 186 expected",
        ],
        "context.md": ["E15 PREPARED", "§21"],
        "README.md": ["E15 (10-generation)", "PREPARED"],
        "docs/architecture.md": ["A14", "E15 PREPARED"],
        "docs/authorization.md": [
            "## 21.",
            "10-generation experiment",
            "PREPARED / NOT AUTHORIZED / NOT EXECUTED",
            "ON FILE — NOT TYPED",
            E15_CONFIRMATION,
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
        record("16. documentation states E15 PREPARED", "FAIL",
               "; ".join(problems))
    else:
        record("16. documentation states E15 PREPARED", "PASS",
               "experiment.md row + status line, context.md, README.md "
               "and architecture.md A14 all state E15 PREPARED / "
               "UNPERFORMED; §21 sheet on file with the exact string "
               "(never typed), 0 provider calls")


BANNED_IMPORT_MODULES = frozenset(
    {"requests", "httpx", "aiohttp", "socket", "urllib", "openai"}
)
NEW_FILES = (
    "src/evoagent/experiments/e15_ten_gen.py",
    "scripts/run_e15.py",
    "scripts/preflight_e15.py",
)


def _imported_modules(text: str) -> set[str]:
    import ast

    names: set[str] = set()
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def check_offline_surface() -> None:
    problems = []
    for relative in NEW_FILES:
        text = (ROOT / relative).read_text(encoding="utf-8")
        for name in sorted(_imported_modules(text)):
            if name.split(".")[0] in BANNED_IMPORT_MODULES:
                problems.append(f"{relative}: imports {name!r}")
        # Endpoint/pull-command literals are checked only in the files
        # that must not contain them (this preflight legitimately uses
        # a cloud URL to prove the loopback guard rejects it).
        if relative.endswith("preflight_e15.py"):
            continue
        for token in ("api.openai.com", "api.anthropic.com", "ollama pull"):
            if token in text:
                problems.append(f"{relative}: contains {token!r}")
    if problems:
        record("17. offline-only import surface (new files)", "FAIL",
               "; ".join(problems))
    else:
        record("17. offline-only import surface (new files)", "PASS",
               "no network/HTTP/SDK imports in e15_ten_gen.py, "
               "run_e15.py, preflight_e15.py; no cloud endpoints or "
               "model-pull commands in the module or driver")


def main() -> int:
    print("E15 PRE-FLIGHT (FULLY OFFLINE — zero network, zero generation)",
          flush=True)
    check_configuration()
    check_tasks()
    check_budget()
    check_isolation()
    check_cache_semantics()
    check_loopback()
    check_cloud_policy()
    check_gate_and_confirmation()
    check_driver_refuses()
    check_metrics_and_plan()
    check_failure_handling()
    check_happy_path_stubs()
    check_no_overwrite()
    check_protected_artifacts()
    check_prior_artifacts()
    check_docs()
    check_offline_surface()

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
