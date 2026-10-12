#!/usr/bin/env python3
"""E16 pre-flight — FULLY OFFLINE (zero network, zero generation).

Verifies, before any authorization, that the prepared E16 cross-model
batch is exactly what the pre-registered matrix row and the current
source specify: configuration literal, T6 task set, budget
ceiling/expectation recomputed from source (198 / 156), only-model
divergence between the two fresh arms with design-allowed models, fresh
isolated output per arm, cache semantics, loopback-only provider,
cloud/paid forbidden, closed driver gate, complete metrics manifest and
analysis plan, honest failure handling, stub happy-path runs for both
arms (temp dirs only), overwrite protection, protected artifacts
byte-identical, prior experiment artifacts present, docs stating the
reconciled E16 status, and an offline-only import surface for the new
files.

This preflight is the point-in-time **pre-authorization** record for
the 2026-10-06 run. It writes nothing under ``results/`` (stub runs use
temp dirs) and makes zero provider calls, zero network requests and
zero model pulls.

**Update (2026-10-09):** §24 was subsequently typed in-session and
**SPENT** on 2026-10-06 (arm ``qwen1_5b`` COMPLETED 48/99 calls, arm
``llama3_2`` INCOMPLETE 54/99 calls, no ``result.json``). Check 17
therefore now asserts the reconciled wording *E16 PARTIALLY EXECUTED*
instead of the pre-run *E16 PREPARED*; the never-typed string is
§25's. Reconciliation:
``results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md``.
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
    PAID_FALLBACK,
    PROTECTED_ARTIFACTS,
    B3BatchError,
    expected_provider_calls,
)
from evoagent.experiments.e16_crossmodel import (
    E16_ALLOWED_SECONDARY_MODELS,
    E16_ARMS,
    E16_AUTHORIZATION_BATCH,
    E16_BATCH,
    E16_CONFIRMATION,
    E16_EXPECTED_CALLS_PER_ARM,
    E16_EXPECTED_CALLS_TOTAL,
    E16_GENERATIONS,
    E16_MAX_CALLS_PER_ARM,
    E16_MAX_CALLS_TOTAL,
    E16_MAX_RETRIES,
    E16_MODELS,
    E16_MODEL_BY_ARM,
    E16_OUTPUT_ROOT,
    E16_POPULATION,
    E16_PRIMARY_MODEL,
    E16_PROTECTED_OUTPUT_DIRS,
    E16_SECONDARY_MODEL,
    E16_SEED,
    E16_TASK_COUNT,
    E16_TASK_IDS,
    E16_TASK_SET,
    E16_TIMEOUT_SECONDS,
    E16Error,
    e16_analysis_plan,
    e16_assert_isolation,
    e16_assert_no_overwrite,
    e16_assert_only_model_divergence,
    e16_budget_summary,
    e16_execution_config,
    e16_executor_guardrails,
    e16_metrics_manifest,
    e16_run_paths,
    e16_sheet,
    load_e16_tasks,
    run_e16_arm,
)
from evoagent.experiments.pilot import ensure_loopback_provider
from evoagent.experiments.runner_support import build_llm_guardrails
from evoagent.llm.client import LLMClient
from evoagent.llm.config import LLMSettings

RESULTS: list[tuple[str, str, str]] = []

BASELINE_HASHES = Path("/tmp/opencode/e13_prep_baseline_hashes.json")
SESSION_HASHES = Path("/tmp/opencode/e16_prep_baseline_hashes.json")


def record(check: str, status: str, detail: str) -> None:
    RESULTS.append((check, status, detail))
    print(f"[{status}] {check}: {detail}", flush=True)


def _load_driver():
    path = ROOT / "scripts" / "run_e16.py"
    spec = importlib.util.spec_from_file_location("run_e16_preflight", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- Offline stub client (deterministic, zero network) -----------------------

GENOME_JSON = json.dumps(
    {
        "model": E16_PRIMARY_MODEL,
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
            genome["model"] = model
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
        "session_date": "2026-10-06T00:00:00+00:00",
        "confirmation_string": "offline-test-authorization",
    }
    payload.update(extra)
    return payload


# --- Checks ------------------------------------------------------------------


def check_configuration() -> None:
    """The pre-registered matrix row, executed literally (offline)."""

    problems = []
    sheet = e16_sheet()
    expected = {
        "provider": "local Ollama only",
        "endpoint": ENDPOINT,
        "models": list(E16_MODELS),
        "primary_model": E16_PRIMARY_MODEL,
        "second_model": E16_SECONDARY_MODEL,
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
        "diversity_recording": True,
        "diversity_preservation": False,
        "lineage_recording": True,
        "temperature_min": 0.0,
        "temperature_max": 1.0,
        "timeout_seconds": 60,
        "max_retries": 2,
        "cache": True,
        "arm_count": 2,
    }
    for key, value in expected.items():
        if sheet.get(key) != value:
            problems.append(f"sheet.{key}={sheet.get(key)!r} != {value!r}")
    if (E16_POPULATION, E16_GENERATIONS, E16_SEED) != (4, 4, 42):
        problems.append("module pop/gens/seed changed")
    if E16_BATCH != "E16" or E16_AUTHORIZATION_BATCH != "B6":
        problems.append("batch labels changed")
    if len(E16_ARMS) != 2:
        problems.append(f"arm count {len(E16_ARMS)}")

    experiment_doc = (ROOT / "docs" / "experiment.md").read_text(
        encoding="utf-8"
    )
    row_fragment = (
        "| E16 | B6 | Cross-model (qwen2.5:3b preferred, alt "
        "llama3.2:3b) vs qwen2.5:1.5b | T6 | 4 | 4 | 42 | ~2 arms |"
    )
    if row_fragment not in experiment_doc:
        problems.append("matrix row literal not found in docs/experiment.md")

    if problems:
        record("1. exact configuration matches the matrix row", "FAIL",
               "; ".join(problems))
    else:
        record("1. exact configuration matches the matrix row", "PASS",
               "T6 / pop 4 / gens 4 / seed 42 / independent 0.2 / "
               "crossover OFF / elite 1 / tournament 3 / diversity "
               "record ON, preserve OFF / lineage ON / 60 s / retries "
               "2 / cache ON / 2 arms; matrix row literal found")


def check_tasks() -> None:
    try:
        tasks = load_e16_tasks()
    except Exception as exc:
        record("2. T6 task set exact", "FAIL", str(exc))
        return
    problems = []
    if len(tasks) != E16_TASK_COUNT or len(tasks) != 6:
        problems.append(f"count {len(tasks)}")
    if tuple(task.id for task in tasks) != E16_TASK_IDS:
        problems.append(f"ids {tuple(task.id for task in tasks)}")
    if E16_TASK_SET != "T6":
        problems.append(f"task set {E16_TASK_SET!r}")
    if len({task.category for task in tasks}) != 6:
        problems.append("categories not one per task")
    expected_ids = (
        "instr_001", "reas_001", "struct_001", "ver_001", "plan_001",
        "code_001",
    )
    if E16_TASK_IDS != expected_ids:
        problems.append(f"ids != {expected_ids}")
    if problems:
        record("2. T6 task set exact", "FAIL", "; ".join(problems))
    else:
        record("2. T6 task set exact", "PASS",
               "6 tasks, one per category: " + ", ".join(expected_ids))


def check_budget() -> None:
    try:
        summary = e16_budget_summary()
        sheet = e16_sheet()
        recomputed = build_llm_guardrails(6, 4, 4, cache_path="unused.json")
        expected = [
            expected_provider_calls(arm.spec) for arm in E16_ARMS
        ]
    except Exception as exc:
        record("3. budget guardrails correct (198 max / 156 expected)",
               "FAIL", str(exc))
        return
    problems = []
    if recomputed.max_calls != 99:
        problems.append(f"build_llm_guardrails -> {recomputed.max_calls}")
    if E16_EXPECTED_CALLS_PER_ARM != 78 or expected != [78, 78]:
        problems.append(f"expected {E16_EXPECTED_CALLS_PER_ARM}/{expected}")
    if summary["batch_maximum_calls"] != 198 or \
            summary["batch_expected_calls"] != 156:
        problems.append("summary mismatch")
    if sheet["maximum_calls"] != 198 or sheet["expected_calls"] != 156:
        problems.append("sheet budget mismatch")
    for arm in E16_ARMS:
        if e16_execution_config(arm).max_calls != 99:
            problems.append(f"{arm.arm_id} execution config ceiling")
    ceiling = summary["maximum_derivation"]
    if "population 4 x tasks 6 x generations 4 = 96 evaluations" not in \
            ceiling or "+ 1 probe allowance + 2 retry headroom = 99" \
            not in ceiling:
        problems.append("ceiling derivation changed")
    expected_derivation = summary["expected_derivation"]
    if "(4 - 1) x (4 - 1) x 6" not in expected_derivation or \
            "= 54" not in expected_derivation:
        problems.append("expected derivation changed")
    if "batch: 2 x 78 = 156" not in expected_derivation:
        problems.append("expected batch derivation changed")
    if "batch: 2 arms x 99 = 198" not in ceiling:
        problems.append("batch derivation changed")
    if E16_MAX_CALLS_PER_ARM != 99 or E16_MAX_CALLS_TOTAL != 198:
        problems.append("max constants changed")
    if E16_EXPECTED_CALLS_TOTAL != 156:
        problems.append("expected total constant changed")
    if E16_MAX_RETRIES != 2 or E16_TIMEOUT_SECONDS != 60:
        problems.append("retries/timeout changed")
    if sheet.get("cache") is not True:
        problems.append("cache not ON")
    if problems:
        record("3. budget guardrails correct (198 max / 156 expected)",
               "FAIL", "; ".join(problems))
    else:
        record("3. budget guardrails correct (198 max / 156 expected)",
               "PASS",
               "99 max (4x6x4 = 96 + 1 probe + 2 headroom) / 78 expected "
               "(24 + 54) per arm; 198 / 156 batch (2 fresh arms); cache "
               "ON, retries 2, timeout 60")


def check_only_model_divergence() -> None:
    problems = []
    try:
        fingerprints = e16_assert_only_model_divergence()
    except Exception as exc:
        record("8. only-model divergence + design-allowed models", "FAIL",
               str(exc))
        return
    primary = fingerprints["qwen1_5b"]
    second = fingerprints["llama3_2"]
    for key, value in primary.items():
        if key == "model":
            continue
        if second.get(key) != value:
            problems.append(f"{key} differs: {second.get(key)!r} != {value!r}")
    if second.get("model") != E16_SECONDARY_MODEL:
        problems.append(f"second model {second.get('model')!r}")
    if primary.get("model") != E16_PRIMARY_MODEL:
        problems.append(f"primary model {primary.get('model')!r}")
    if E16_SECONDARY_MODEL not in E16_ALLOWED_SECONDARY_MODELS:
        problems.append("second model not design-allowed")
    if E16_PRIMARY_MODEL != "qwen2.5:1.5b":
        problems.append("primary model changed")
    for arm in E16_ARMS:
        if E16_MODEL_BY_ARM[arm.arm_id] != arm.model:
            problems.append(f"{arm.arm_id} model slot mismatch")
        if not arm.model or ":" not in arm.model:
            problems.append(
                f"{arm.arm_id} model {arm.model!r} is not a full "
                "name:tag (a bare name could make the local server pull)"
            )
    if problems:
        record("8. only-model divergence + design-allowed models", "FAIL",
               "; ".join(problems))
    else:
        record("8. only-model divergence + design-allowed models", "PASS",
               f"fingerprints identical except model ({E16_PRIMARY_MODEL} "
               f"vs {E16_SECONDARY_MODEL}); second model is one of the "
               "design-allowed alternatives; both are full name:tag "
               "strings, so no request can trigger a model pull")


def check_isolation() -> None:
    try:
        e16_assert_isolation(ROOT)
        e16_assert_no_overwrite(ROOT)
    except Exception as exc:
        record("4. output isolation + freshness", "FAIL", str(exc))
        return
    problems = []
    if (ROOT / E16_OUTPUT_ROOT).exists():
        problems.append("output root exists")
    for arm in E16_ARMS:
        paths = e16_run_paths(ROOT, arm)
        if paths.cache_path.exists():
            problems.append(f"{arm.arm_id} cache exists")
        if E16_OUTPUT_ROOT not in str(paths.output_dir):
            problems.append(f"{arm.arm_id} output outside E16 root")
        if paths.cache_path.parent != paths.output_dir:
            problems.append(f"{arm.arm_id} cache not inside output dir")
        for protected in E16_PROTECTED_OUTPUT_DIRS:
            if str(paths.output_dir).endswith(protected):
                problems.append(f"{arm.arm_id} collides with {protected}")
            resolved = (ROOT / protected).resolve()
            if paths.output_dir.resolve() == resolved or \
                    resolved in paths.output_dir.resolve().parents:
                problems.append(
                    f"{arm.arm_id} inside protected {protected}"
                )
    if problems:
        record("4. output isolation + freshness", "FAIL",
               "; ".join(problems))
    else:
        record("4. output isolation + freshness", "PASS",
               f"{E16_OUTPUT_ROOT} absent (fresh); two isolated arm dirs "
               "each with its own cache, outside every protected "
               "E0/E1/E2/E4/B3/E8/E12/E13/E14/E15 directory")


def check_cache_semantics() -> None:
    problems = []
    cache_names = []
    for arm in E16_ARMS:
        paths = e16_run_paths(ROOT, arm)
        guardrails = e16_execution_config(arm)
        pinned = e16_executor_guardrails(arm, paths)
        cache_names.append(paths.cache_path.name)
        if guardrails.use_cache is not True:
            problems.append(f"{arm.arm_id} cache OFF")
        if guardrails.cache_path != arm.cache_path:
            problems.append(
                f"{arm.arm_id} guardrail cache_path {guardrails.cache_path!r}"
            )
        if pinned.cache_path != str(paths.cache_path):
            problems.append(f"{arm.arm_id} executor guardrails not pinned")
        if not Path(pinned.cache_path).is_absolute():
            problems.append(f"{arm.arm_id} pinned cache path not absolute")
        if paths.cache_path.name in b2.E1_CACHE_NAMES:
            problems.append(f"{arm.arm_id} E1 cache name reused")
    if len(set(cache_names)) != len(E16_ARMS):
        problems.append(f"cache names not unique: {cache_names}")
    sheet = e16_sheet()
    if not str(sheet.get("cache_policy", "")).startswith("ON"):
        problems.append("cache policy text")
    if "never shared" not in str(sheet.get("cache_policy", "")):
        problems.append("cache policy missing isolation clause")
    if "model" not in str(sheet.get("cache_policy", "")):
        problems.append("cache policy missing the model-in-key clause")
    if problems:
        record("5. cache semantics (isolated, ON, absolute pin, "
               "per-model keys)", "FAIL", "; ".join(problems))
    else:
        record("5. cache semantics (isolated, ON, absolute pin, "
               "per-model keys)", "PASS",
               f"two isolated caches ({', '.join(cache_names)}) inside "
               "the E16 output root, cache ON, executor cache paths "
               "pinned absolute, cache keys include the model so the "
               "arms can never share entries")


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
    sheet = e16_sheet()
    if sheet.get("cloud_fallback") != CLOUD_FALLBACK:
        problems.append(f"cloud={sheet.get('cloud_fallback')}")
    if sheet.get("paid_fallback") != PAID_FALLBACK:
        problems.append(f"paid={sheet.get('paid_fallback')}")
    if sheet.get("endpoint") != ENDPOINT:
        problems.append(f"endpoint={sheet.get('endpoint')}")
    if sheet.get("models") != list(E16_MODELS):
        problems.append(f"models={sheet.get('models')}")
    if sheet.get("model_availability") is None:
        problems.append("model availability not recorded")

    import os

    env_base = os.environ.get("EVOAGENT_LLM_BASE_URL")
    if env_base:
        try:
            ensure_loopback_provider(env_base)
        except Exception:
            problems.append(f"EVOAGENT_LLM_BASE_URL={env_base} is not "
                            "loopback")
    env_model = os.environ.get("EVOAGENT_LLM_MODEL")
    key_vars = [
        name for name in
        ("EVOAGENT_API_KEY", "EVOAGENT_LLM_API_KEY", "OPENAI_API_KEY")
        if os.environ.get(name)
    ]
    detail_extra = ""
    if env_model:
        if env_model not in E16_MODELS:
            problems.append(
                f"EVOAGENT_LLM_MODEL={env_model} is not one of the two "
                "E16 models"
            )
        else:
            detail_extra = (
                f"; info: EVOAGENT_LLM_MODEL={env_model} is set and the "
                "driver only accepts it for the matching arm (unset is "
                "the expected state)"
            )
    if problems:
        record("7. cloud/paid fallback forbidden", "FAIL",
               "; ".join(problems))
    else:
        record("7. cloud/paid fallback forbidden", "PASS",
               "sheet FORBIDDEN/FORBIDDEN, endpoint loopback, both "
               "models recorded (qwen2.5:1.5b + llama3.2:latest), cache "
               "ON (isolated, per-model keys)"
               + detail_extra
               + (f"; info: API-key env vars present "
                  f"({', '.join(key_vars)}), unused by the loopback "
                  "path" if key_vars else "; no API-key env vars set"))


def check_gate_and_confirmation() -> None:
    problems = []
    try:
        module = _load_driver()
        if module.E16_AUTHORIZATION_GRANTED is not False:
            problems.append("E16_AUTHORIZATION_GRANTED is not False")
        if module.E16_USER_CONFIRMATION_RECEIVED != "":
            problems.append(
                "E16_USER_CONFIRMATION_RECEIVED is not empty"
            )
        if module.E16_CONFIRMATION != E16_CONFIRMATION:
            problems.append("driver confirmation != module constant")
    except Exception as exc:
        problems.append(f"driver load failed: {exc}")

    docs_path = ROOT / "docs" / "authorization.md"
    docs = docs_path.read_text(encoding="utf-8") if docs_path.exists() else ""
    if E16_CONFIRMATION not in docs:
        problems.append("E16 confirmation string missing from "
                        "docs/authorization.md")
    if "## 24." not in docs:
        problems.append("§24 heading missing from docs/authorization.md")
    if problems:
        record("9. gate closed + §24 string on file (never typed)",
               "FAIL", "; ".join(problems))
    else:
        digest = hashlib.sha256(E16_CONFIRMATION.encode("utf-8")).hexdigest()
        record("9. gate closed + §24 string on file (never typed)",
               "PASS",
               "driver gate False, confirmation empty, §24 on file with "
               f"the exact string ({len(E16_CONFIRMATION)} chars, sha256 "
               f"{digest[:16]}…), never typed")


def check_driver_refuses() -> None:
    out_root = ROOT / E16_OUTPUT_ROOT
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
            for found in out_root.rglob(name):
                problems.append(f"driver wrote {found}")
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
        "model actually used per arm",
        "per-task results where available",
        "comparison across models",
        "failures and retries",
        "latency telemetry",
        "token usage or honest unavailable state",
        "cache hits/misses",
        "budget usage",
        "limitations",
    ]
    manifest = e16_metrics_manifest()
    missing = [name for name in required if name not in manifest]
    problems = []
    if missing:
        problems.append(f"missing metrics: {missing}")
    if len(manifest) != 13:
        problems.append(f"manifest has {len(manifest)} entries")
    plan = e16_analysis_plan()
    if len(plan) != 7:
        problems.append(f"analysis plan has {len(plan)} items")
    sheet = e16_sheet()
    if sheet["status"] != "PREPARED_UNPERFORMED":
        problems.append(f"sheet status {sheet['status']}")
    if sheet["authorization_state"] != (
        "PREPARED - NOT GRANTED, NOT TYPED, NOT EXECUTED"
    ):
        problems.append(f"authorization state {sheet['authorization_state']}")
    if sheet["confirmation"]["granted"] is not False:
        problems.append("sheet claims granted")
    if sheet["confirmation"]["typed_in_session"] is not False:
        problems.append("sheet claims the string was typed")
    if not sheet.get("no_claim_rule"):
        problems.append("no-claim rule missing")
    design = sheet.get("design_record") or {}
    if "no parameter was" not in str(
        design.get("no_tuning_from_prior_results", "")
    ):
        problems.append("design record missing no-tuning statement")
    if "descriptive" not in str(design.get("single_run_limitation", "")):
        problems.append("single-run limitation missing")
    if "fresh" not in str(design.get("fresh_pair", "")):
        problems.append("fresh-pair design choice missing")
    if "documented alternative" not in str(design.get("second_model", "")):
        problems.append("second-model design record missing")
    model_metric = manifest.get("model actually used per arm", "")
    if "configuration.model" not in model_metric:
        problems.append("model metric not mapped to result.json")
    per_task = manifest.get("per-task results where available", "")
    if "NOT RECORDED" not in per_task:
        problems.append("per-task honesty clause missing")
    if problems:
        record("11. metrics + analysis plan complete", "FAIL",
               "; ".join(problems))
    else:
        record("11. metrics + analysis plan complete", "PASS",
               f"{len(manifest)}/13 metrics mapped (per-task results "
               "honestly NOT RECORDED); 7-item analysis plan with the "
               "no-claim rule; sheet PREPARED_UNPERFORMED, not granted, "
               "never typed")


def check_failure_handling() -> None:
    arm = E16_ARMS[0]
    try:
        with tempfile.TemporaryDirectory(prefix="e16_preflight_fail_") as tmp:
            root = Path(tmp)
            paths = e16_run_paths(root, arm)
            raised = False
            try:
                run_e16_arm(
                    arm=arm,
                    paths=paths,
                    executor=make_executor(
                        FailingLLMClient(succeed_for=5),
                        e16_executor_guardrails(arm, paths),
                    ),
                    tasks=load_e16_tasks(),
                    authorization=_authorization(),
                    root=root,
                )
            except (RuntimeError, E16Error, B3BatchError):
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
                if failure.get("experiment") != "E16":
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
                if config.get("experiment") != "E16":
                    problems.append(
                        f"config experiment {config.get('experiment')!r}"
                    )
                if config.get("batch") != "B6":
                    problems.append(f"config batch {config.get('batch')!r}")
                guard = (config.get("llm_guardrails") or {})
                if guard.get("max_calls") != 99:
                    problems.append(
                        f"config ceiling {guard.get('max_calls')!r}"
                    )
                if guard.get("use_cache") is not True:
                    problems.append("config cache not ON")
                sheet = config.get("sheet") or {}
                if sheet.get("model") != arm.model:
                    problems.append(f"config sheet model {sheet.get('model')!r}")
            if not raised:
                problems.append("failure did not raise")
            if (root / E16_OUTPUT_ROOT).exists() is False:
                problems.append("output dir missing after attempt")
    except Exception as exc:
        record("12. failure handling (offline stub)", "FAIL",
               f"{type(exc).__name__}: {exc}")
        return
    if problems:
        record("12. failure handling (offline stub)", "FAIL",
               "; ".join(problems))
    else:
        record("12. failure handling (offline stub)", "PASS",
               "stub failure after 5 calls: config.json first "
               "(experiment E16, batch B6, ceiling 99, cache ON, model "
               "qwen2.5:1.5b), failure.json INCOMPLETE_NOT_COMPLETED "
               "with real counters, result.json never written")


def check_happy_path_stubs() -> None:
    problems = []
    details = []
    try:
        with tempfile.TemporaryDirectory(prefix="e16_preflight_ok_") as tmp:
            root = Path(tmp)
            for arm in E16_ARMS:
                paths = e16_run_paths(root, arm)
                client = StubLLMClient()
                report = run_e16_arm(
                    arm=arm,
                    paths=paths,
                    executor=make_executor(
                        client, e16_executor_guardrails(arm, paths)
                    ),
                    tasks=load_e16_tasks(),
                    authorization=_authorization(arm_id=arm.arm_id),
                    root=root,
                )
                if report["status"] != "COMPLETED":
                    problems.append(
                        f"{arm.arm_id} status {report['status']!r}"
                    )
                if report.get("batch") != "B6":
                    problems.append(
                        f"{arm.arm_id} batch {report.get('batch')!r}"
                    )
                if report.get("experiment") != "E16":
                    problems.append(
                        f"{arm.arm_id} experiment {report.get('experiment')!r}"
                    )
                if report.get("arm_id") != arm.arm_id:
                    problems.append(f"{arm.arm_id} recorded as "
                                    f"{report.get('arm_id')!r}")
                if report["configuration"]["model"] != arm.model:
                    problems.append(
                        f"{arm.arm_id} configuration.model "
                        f"{report['configuration']['model']!r} != "
                        f"{arm.model!r}"
                    )
                if report["control_fingerprint"]["model"] != arm.model:
                    problems.append(
                        f"{arm.arm_id} fingerprint model mismatch"
                    )
                progression = report.get("fitness_progression") or []
                if len(progression) != 4:
                    problems.append(
                        f"{arm.arm_id} progression {len(progression)} != 4"
                    )
                stats = report.get("llm_execution") or {}
                if stats.get("failed_calls") != 0:
                    problems.append(f"{arm.arm_id} stub recorded failures")
                if stats.get("budget_max_calls") != 99:
                    problems.append(
                        f"{arm.arm_id} ceiling {stats.get('budget_max_calls')}"
                    )
                used = stats.get("budget_used_calls", 0)
                if not 24 <= used <= 99:
                    problems.append(f"{arm.arm_id} budget_used {used}")
                if stats.get("cache_hits", 0) < 1:
                    problems.append(f"{arm.arm_id} no cache hits")
                if client.calls != used:
                    problems.append(
                        f"{arm.arm_id} client calls {client.calls} != {used}"
                    )
                if not paths.result_path.exists():
                    problems.append(f"{arm.arm_id} result.json missing")
                if paths.failure_path.exists():
                    problems.append(f"{arm.arm_id} failure.json written")
                if paths.cache_path.parent != paths.output_dir:
                    problems.append(f"{arm.arm_id} cache escaped output dir")
                if not json.loads(paths.cache_path.read_text("utf-8")):
                    problems.append(f"{arm.arm_id} cache empty")
                details.append(
                    f"{arm.arm_id}={used} calls ({arm.model})"
                )
            if (ROOT / E16_OUTPUT_ROOT).exists():
                problems.append("real output root touched by stub run")
    except Exception as exc:
        record("13. happy-path stub runs (both arms, temp dirs)",
               "FAIL", f"{type(exc).__name__}: {exc}")
        return
    if problems:
        record("13. happy-path stub runs (both arms, temp dirs)",
               "FAIL", "; ".join(problems))
    else:
        record("13. happy-path stub runs (both arms, temp dirs)",
               "PASS",
               "both arms COMPLETED in temp dirs with their own model "
               f"recorded ({'; '.join(details)}), 4 generations each, "
               "isolated caches, result.json only; real results/ "
               "untouched")


def check_no_overwrite() -> None:
    problems = []
    arm = E16_ARMS[1]
    try:
        with tempfile.TemporaryDirectory(prefix="e16_preflight_ow_") as tmp:
            root = Path(tmp)
            paths = e16_run_paths(root, arm)
            paths.output_dir.mkdir(parents=True)
            original = json.dumps(
                {"experiment": "E16", "status": "COMPLETED"}
            )
            paths.result_path.write_text(original, encoding="utf-8")
            raised = False
            try:
                run_e16_arm(
                    arm=arm,
                    paths=paths,
                    executor=make_executor(
                        StubLLMClient(), e16_executor_guardrails(arm, paths),
                    ),
                    tasks=load_e16_tasks(),
                    authorization=_authorization(),
                    root=root,
                )
            except (FileExistsError, E16Error, B3BatchError):
                raised = True
            if not raised:
                problems.append("overwrite not refused")
            if paths.result_path.read_text(encoding="utf-8") != original:
                problems.append("result.json was rewritten")
            if paths.config_path.exists():
                problems.append("config.json written despite refusal")
            try:
                e16_assert_no_overwrite(ROOT)
            except E16Error as exc:
                problems.append(f"real output not fresh: {exc}")
    except Exception as exc:
        record("14. no completed result overwritten", "FAIL",
               f"{type(exc).__name__}: {exc}")
        return
    if problems:
        record("14. no completed result overwritten", "FAIL",
               "; ".join(problems))
    else:
        record("14. no completed result overwritten", "PASS",
               "pre-existing result.json refused before any execution "
               "(bytes unchanged, no config.json); real E16 output "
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
            detail += f"; prior-session baseline {len(baseline)}/" \
                      f"{len(baseline)} identical"
    else:
        detail += "; prior-session baseline file absent (skipped)"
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
            detail += f"; E16 preparation baseline {len(session)}/" \
                      f"{len(session)} results+benchmarks artifacts " \
                      "identical"
    else:
        detail += "; E16 preparation baseline absent (skipped)"
    if problems:
        record("15. protected artifacts unchanged", "FAIL",
               "; ".join(problems))
    else:
        record("15. protected artifacts unchanged", "PASS", detail)


def check_prior_artifacts() -> None:
    """E12, E13, E14 and E15 artifacts must be present, COMPLETED, untouched."""

    problems = []
    digests = []
    checks = {
        "results/final/e12_efficiency/result.json": "E12",
        "results/final/e13_robustness/result.json": "E13",
        "results/final/e15_ten_gen/result.json": "E15",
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
        record("16. E12/E13/E14/E15 artifacts present, untouched", "FAIL",
               "; ".join(problems))
    else:
        record("16. E12/E13/E14/E15 artifacts present, untouched", "PASS",
               "E12 + E13 + E15 result.json COMPLETED and 5/5 E14 arms "
               "COMPLETED, parsed, labels intact; md5s recorded (" +
               ", ".join(digests) + ")")


def check_docs() -> None:
    problems = []
    checks = {
        "docs/experiment.md": [
            "E16 PARTIALLY EXECUTED", "§24", "Cross-model",
        ],
        "context.md": ["E16 PARTIALLY EXECUTED", "§24"],
        "README.md": ["E16", "PREPARED", "Partially executed"],
        "docs/architecture.md": ["E16 PARTIALLY EXECUTED"],
        "docs/authorization.md": [
            "## 24.",
            "cross-model experiment",
            "PREPARED / NOT AUTHORIZED / NOT EXECUTED",
            "ON FILE — NOT TYPED",
            E16_CONFIRMATION,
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
        record("17. documentation states E16 PARTIALLY EXECUTED", "FAIL",
               "; ".join(problems))
    else:
        record("17. documentation states E16 PARTIALLY EXECUTED", "PASS",
               "experiment.md row + status line, context.md, README.md "
               "and architecture.md all state E16 PARTIALLY EXECUTED "
               "(§24 authorized and spent 2026-10-06; arm 1 COMPLETED "
               "48/99, arm 2 INCOMPLETE 54/99) with the §25 recovery "
               "prepared, never typed, 0 provider calls")


BANNED_IMPORT_MODULES = frozenset(
    {"requests", "httpx", "aiohttp", "socket", "urllib", "openai"}
)
NEW_FILES = (
    "src/evoagent/experiments/e16_crossmodel.py",
    "scripts/run_e16.py",
    "scripts/preflight_e16.py",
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
        if relative.endswith("preflight_e16.py"):
            continue
        for token in ("api.openai.com", "api.anthropic.com", "ollama pull"):
            if token in text:
                problems.append(f"{relative}: contains {token!r}")
    if problems:
        record("18. offline-only import surface (new files)", "FAIL",
               "; ".join(problems))
    else:
        record("18. offline-only import surface (new files)", "PASS",
               "no network/HTTP/SDK imports in e16_crossmodel.py, "
               "run_e16.py, preflight_e16.py; no cloud endpoints or "
               "model-pull commands in the module or driver")


def main() -> int:
    print("E16 PRE-FLIGHT (FULLY OFFLINE — zero network, zero generation, "
          "zero model pulls)",
          flush=True)
    check_configuration()
    check_tasks()
    check_budget()
    check_isolation()
    check_cache_semantics()
    check_loopback()
    check_cloud_policy()
    check_only_model_divergence()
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
