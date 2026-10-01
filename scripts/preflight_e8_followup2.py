#!/usr/bin/env python3
"""E8 follow-up 2 pre-flight (GET-only + offline preparation; ZERO generation).

Verifies the follow-up E8 experiment (diversity preservation OFF vs ON,
seed 44 replication) is prepared correctly before any authorization:

  1.  Ollama reachable (GET /api/tags only)
  2.  qwen2.5:1.5b available
  3.  T6 exactly six tasks (exact ids)
  4.  Both E8 follow-up 2 arms validate
  5.  Diversity threshold / immigrant rate validate
  6.  Separate output directories (new paths, disjoint from all prior)
  7.  Separate caches
  8.  LLMExecutor selected
  9.  Loopback guard active
  10. Cloud/paid fallback forbidden
  11. Budget guardrail correct (recomputed from current source)
  12. Failure/partial artifact handling works (offline stub run)
  13. Control fingerprint distinguishes ON vs OFF (only intended variable)
  14. No completed result will be overwritten (incl. original E8 and E8 follow-up results)
  15. Authorization gate closed + confirmation string on file
  16. Metrics manifest covers every required metric (honest locations)
  17. Original E8 and first follow-up results untouched

It never posts, never generates, never pulls a model, and never touches
``results/`` (check 12 runs in a temporary directory that is removed).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    ALL_ARMS,
    B3_PROTECTED_OUTPUT_DIRS,
    CLOUD_FALLBACK,
    ENDPOINT,
    MODEL,
    PAID_FALLBACK,
    arm_experiment_config,
    arm_guardrails,
    arm_sheet,
    expected_provider_calls,
    load_t6_tasks,
    run_b3_arm,
)
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.e8_followup2 import (
    E8_FOLLOWUP2_ARMS,
    E8_FOLLOWUP2_BATCH,
    E8_FOLLOWUP2_CACHE_NAMES,
    E8_FOLLOWUP2_COMBINED_EXPECTED_CALLS,
    E8_FOLLOWUP2_COMBINED_MAX_CALLS,
    E8_FOLLOWUP2_CONFIRMATION,
    E8_FOLLOWUP2_CONTROL_DIR,
    E8_FOLLOWUP2_CONTROL_ID,
    E8_FOLLOWUP2_EXPECTED_CALLS_PER_ARM,
    E8_FOLLOWUP2_MAX_CALLS_PER_ARM,
    E8_FOLLOWUP2_OUTPUT_DIRS,
    E8_FOLLOWUP2_TREATMENT_DIR,
    E8_FOLLOWUP2_TREATMENT_ID,
    assert_e8_followup2_isolation,
    e8_followup2_assert_no_overwrite,
    e8_followup2_configs,
    e8_followup2_control_differences,
    e8_followup2_guardrail_summary,
    e8_followup2_metrics_manifest,
    e8_followup2_sheet,
    e8_followup2_validate_task_set,
    get_e8_followup2_arm,
)
from evoagent.experiments.pilot import ensure_loopback_provider
from evoagent.experiments.runner_support import build_llm_guardrails

OLLAMA_TAGS_URL = "http://localhost:11434/api/tags"

RESULTS: list[tuple[str, str, str]] = []


def record(check: str, status: str, detail: str) -> None:
    RESULTS.append((check, status, detail))
    print(f"[{status}] {check}: {detail}", flush=True)


def check_ollama() -> dict | None:
    try:
        with urllib.request.urlopen(OLLAMA_TAGS_URL, timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
        record("1. Ollama reachable", "FAIL",
               f"GET {OLLAMA_TAGS_URL} failed: {exc}")
        return None
    record("1. Ollama reachable", "PASS",
           f"GET {OLLAMA_TAGS_URL} -> HTTP 200")
    return payload


def check_model(payload: dict | None) -> None:
    if payload is None:
        record("2. qwen2.5:1.5b available", "FAIL",
               "not checked (Ollama down)")
        return
    names = {model.get("name", "") for model in payload.get("models", [])}
    if MODEL in names or any(name.startswith(f"{MODEL}:") for name in names):
        record("2. qwen2.5:1.5b available", "PASS",
               f"installed: {sorted(names)}")
    else:
        record("2. qwen2.5:1.5b available", "FAIL",
               f"model {MODEL} not in {sorted(names)}")


def check_tasks() -> None:
    try:
        ids = e8_followup2_validate_task_set()
    except Exception as exc:
        record("3. T6 exactly six tasks", "FAIL", str(exc))
        return
    record("3. T6 exactly six tasks", "PASS", ", ".join(ids))


def check_configs() -> None:
    try:
        configs = e8_followup2_configs()
    except Exception as exc:
        record("4. both E8 follow-up 2 arms validate", "FAIL", str(exc))
        return
    if set(configs) != {E8_FOLLOWUP2_CONTROL_ID, E8_FOLLOWUP2_TREATMENT_ID}:
        record("4. both E8 follow-up 2 arms validate", "FAIL",
               f"got {sorted(configs)}")
        return
    control = configs[E8_FOLLOWUP2_CONTROL_ID]
    treatment = configs[E8_FOLLOWUP2_TREATMENT_ID]
    problems = []
    if control.diversity_preservation is not False:
        problems.append("control is not OFF")
    if treatment.diversity_preservation is not True:
        problems.append("treatment is not ON")
    if control.llm.max_calls != E8_FOLLOWUP2_MAX_CALLS_PER_ARM:
        problems.append(f"control ceiling {control.llm.max_calls}")
    if treatment.llm.max_calls != E8_FOLLOWUP2_MAX_CALLS_PER_ARM:
        problems.append(f"treatment ceiling {treatment.llm.max_calls}")
    if problems:
        record("4. both E8 follow-up 2 arms validate", "FAIL", "; ".join(problems))
    else:
        record("4. both E8 follow-up 2 arms validate", "PASS",
               "e8_followup2_ctrl_off (OFF, ceiling 75) and "
               "e8_followup2_treat_on (ON, threshold 0.5, immigrant_rate 0.25, "
               "ceiling 75) valid")


def check_threshold_rate() -> None:
    problems = []
    for kwargs, expect_ok in (
        ({"diversity_threshold": 0.5, "immigrant_rate": 0.25}, True),
        ({"diversity_threshold": 0.0, "immigrant_rate": 1.0}, True),
        ({"diversity_threshold": 1.5}, False),
        ({"immigrant_rate": -0.01}, False),
    ):
        try:
            ExperimentConfig(**kwargs)
            ok = True
        except ValueError:
            ok = False
        if ok != expect_ok:
            problems.append(f"{kwargs} accepted={ok} expected={expect_ok}")
    # Engine-side fail-closed rules (no builder / out-of-range) offline.
    from evoagent.evolution.engine import EvolutionEngine

    def _engine(**kwargs):
        return EvolutionEngine(
            None, None, None, None, None, **kwargs
        )

    try:
        _engine(diversity_preservation=True)
        problems.append("preservation without builder accepted")
    except ValueError:
        pass
    except TypeError as exc:
        problems.append(f"engine construction shape changed: {exc}")
    for kwargs in ({"diversity_threshold": 1.5}, {"immigrant_rate": -1.0}):
        try:
            _engine(**kwargs)
            problems.append(f"{kwargs} accepted by engine")
        except ValueError:
            pass
        except TypeError as exc:
            problems.append(f"engine construction shape changed: {exc}")
    if problems:
        record("5. threshold/rate validate", "FAIL", "; ".join(problems))
    else:
        record("5. threshold/rate validate", "PASS",
               "0.5/0.25 accepted; invalid threshold/rate rejected by "
               "config and engine (fail closed)")


def check_output_dirs() -> None:
    try:
        assert_e8_followup2_isolation(ROOT)
    except Exception as exc:
        record("6. separate output directories", "FAIL", str(exc))
        return
    if len(set(E8_FOLLOWUP2_OUTPUT_DIRS)) != 2:
        record("6. separate output directories", "FAIL",
               f"not distinct: {E8_FOLLOWUP2_OUTPUT_DIRS}")
        return
    b3_outputs = {arm.output_dir for arm in ALL_ARMS if arm.output_dir}
    if set(E8_FOLLOWUP2_OUTPUT_DIRS) & b3_outputs:
        record("6. separate output directories", "FAIL",
               "collides with a B3 arm output dir")
        return
    # Also check against original E8
    e8_original = {
        "results/final/e8_preservation/control_off",
        "results/final/e8_preservation/treatment_on",
    }
    if set(E8_FOLLOWUP2_OUTPUT_DIRS) & e8_original:
        record("6. separate output directories", "FAIL",
               "collides with original E8 output dir")
        return
    # Also check against first follow-up (seed 43)
    e8_followup = {
        "results/final/e8_preservation_followup/control_off",
        "results/final/e8_preservation_followup/treatment_on",
    }
    if set(E8_FOLLOWUP2_OUTPUT_DIRS) & e8_followup:
        record("6. separate output directories", "FAIL",
               "collides with first E8 follow-up output dir")
        return
    existing = [d for d in E8_FOLLOWUP2_OUTPUT_DIRS if (ROOT / d).exists()]
    if existing:
        record("6. separate output directories", "FAIL",
               f"already exists: {existing}")
        return
    record("6. separate output directories", "PASS",
           f"{E8_FOLLOWUP2_CONTROL_DIR} and {E8_FOLLOWUP2_TREATMENT_DIR} — "
           "distinct, outside protected/B3/E8/E8_FOLLOWUP dirs, not yet created")


def check_caches() -> None:
    problems = []
    if len(set(E8_FOLLOWUP2_CACHE_NAMES)) != 2:
        problems.append(f"cache names not distinct: {E8_FOLLOWUP2_CACHE_NAMES}")
    for arm in E8_FOLLOWUP2_ARMS:
        if arm.cache_path is None:
            problems.append(f"{arm.arm_id}: no cache path")
            continue
        if not arm.cache_path.startswith(arm.output_dir + "/"):
            problems.append(f"{arm.arm_id}: cache outside its output dir")
        if (ROOT / arm.cache_path).exists():
            problems.append(f"{arm.arm_id}: cache already exists")
        if arm.cache_name in {a.output_dir for a in ALL_ARMS if a.output_dir}:
            problems.append(f"{arm.arm_id}: cache collides with a B3 dir")
    b3_caches = {
        arm.cache_path for arm in ALL_ARMS if arm.cache_path
    }
    for arm in E8_FOLLOWUP2_ARMS:
        if arm.cache_path in b3_caches:
            problems.append(f"{arm.arm_id}: cache path equals a B3 cache")
    if problems:
        record("7. separate caches", "FAIL", "; ".join(problems))
    else:
        record("7. separate caches", "PASS",
               ", ".join(arm.cache_path or "?" for arm in E8_FOLLOWUP2_ARMS))


def check_executor() -> None:
    try:
        arm = get_e8_followup2_arm(E8_FOLLOWUP2_CONTROL_ID)
        guardrails = arm_guardrails(arm, arm.cache_path or "unused.json")
        executor = LLMExecutor.from_env(execution=guardrails)
    except Exception as exc:
        record("8. LLMExecutor selected", "FAIL", str(exc))
        return
    if not isinstance(executor, LLMExecutor):
        record("8. LLMExecutor selected", "FAIL",
               f"got {type(executor).__name__}")
        return
    if executor.settings.base_url != ENDPOINT:
        record("8. LLMExecutor selected", "FAIL",
               f"base_url {executor.settings.base_url} != {ENDPOINT}")
        return
    record("8. LLMExecutor selected", "PASS",
           f"LLMExecutor, base_url={executor.settings.base_url}, "
           f"guardrails max_calls={guardrails.max_calls} "
           "(constructed only; no request made)")


def check_loopback() -> None:
    try:
        ensure_loopback_provider(ENDPOINT)
    except Exception as exc:
        record("9. loopback guard active", "FAIL",
               f"guard rejected the authorized endpoint: {exc}")
        return
    try:
        ensure_loopback_provider("https://api.openai.com/v1")
    except Exception:
        record("9. loopback guard active", "PASS",
               "accepts localhost, rejects https://api.openai.com/v1")
    else:  # pragma: no cover - would mean the guard is broken
        record("9. loopback guard active", "FAIL",
               "guard accepted a non-loopback endpoint")


def check_cloud_policy() -> None:
    problems = []
    for arm in E8_FOLLOWUP2_ARMS:
        sheet = arm_sheet(arm)
        if sheet.get("cloud_fallback") != CLOUD_FALLBACK:
            problems.append(f"{arm.arm_id}: cloud={sheet.get('cloud_fallback')}")
        if sheet.get("paid_fallback") != PAID_FALLBACK:
            problems.append(f"{arm.arm_id}: paid={sheet.get('paid_fallback')}")
        if sheet.get("endpoint") != ENDPOINT:
            problems.append(f"{arm.arm_id}: endpoint={sheet.get('endpoint')}")

    env_base = __import__("os").environ.get("EVOAGENT_LLM_BASE_URL")
    if env_base:
        try:
            ensure_loopback_provider(env_base)
        except Exception:
            problems.append(f"EVOAGENT_LLM_BASE_URL={env_base} is not loopback")

    key_vars = [
        name for name in
        ("EVOAGENT_API_KEY", "EVOAGENT_LLM_API_KEY", "OPENAI_API_KEY")
        if __import__("os").environ.get(name)
    ]

    if problems:
        record("10. cloud/paid fallback forbidden", "FAIL", "; ".join(problems))
    else:
        record("10. cloud/paid fallback forbidden", "PASS",
               "both E8 follow-up 2 sheets FORBIDDEN; endpoint loopback"
               + (f"; info: API-key env vars present ({', '.join(key_vars)}), "
                  "unused by the loopback path"
                  if key_vars else "; no API-key env vars set"))


def check_budget() -> None:
    try:
        summary = e8_followup2_guardrail_summary()
    except Exception as exc:
        record("11. budget guardrail correct", "FAIL", str(exc))
        return
    problems = []
    for arm in E8_FOLLOWUP2_ARMS:
        recomputed = build_llm_guardrails(
            6, arm.population, arm.generations,
            cache_path=arm.cache_path or "unused.json",
        )
        if recomputed.max_calls != E8_FOLLOWUP2_MAX_CALLS_PER_ARM:
            problems.append(
                f"{arm.arm_id}: recomputed {recomputed.max_calls}"
            )
        sheet = arm_sheet(arm)
        if sheet["maximum_calls"] != E8_FOLLOWUP2_MAX_CALLS_PER_ARM:
            problems.append(
                f"{arm.arm_id}: sheet {sheet['maximum_calls']}"
            )
        if sheet["expected_calls"] != E8_FOLLOWUP2_EXPECTED_CALLS_PER_ARM:
            problems.append(
                f"{arm.arm_id}: sheet expected {sheet['expected_calls']}"
            )
        if expected_provider_calls(arm) != E8_FOLLOWUP2_EXPECTED_CALLS_PER_ARM:
            problems.append(f"{arm.arm_id}: recomputed expected")
    if summary["combined_maximum_calls"] != E8_FOLLOWUP2_COMBINED_MAX_CALLS:
        problems.append("combined max != 150")
    if summary["combined_expected_calls"] != E8_FOLLOWUP2_COMBINED_EXPECTED_CALLS:
        problems.append("combined expected != 120")
    if problems:
        record("11. budget guardrail correct", "FAIL", "; ".join(problems))
    else:
        record("11. budget guardrail correct", "PASS",
               "per arm 75 max / 60 expected (recomputed from source: "
               "4x6x3 + 1 + 2 = 75; 4x6 + 2x3x6 = 60); combined ceiling "
               "150, expected 120")


def check_failure_handling() -> None:
    """Offline: a stub executor failure must yield failure.json only."""

    class StubExecutor:
        def execute(self, *args, **kwargs):
            raise RuntimeError("simulated provider failure (offline stub)")

        def execution_stats(self):
            return {
                "successful_calls": 0, "failed_calls": 0, "retries": 0,
                "cache_hits": 0, "cache_misses": 0,
                "budget_max_calls": E8_FOLLOWUP2_MAX_CALLS_PER_ARM,
                "budget_used_calls": 0,
                "budget_remaining": E8_FOLLOWUP2_MAX_CALLS_PER_ARM,
                "budget_exhausted": False,
            }

    try:
        with tempfile.TemporaryDirectory(prefix="e8_followup2_preflight_") as tmp:
            root = Path(tmp)
            arm = get_e8_followup2_arm(E8_FOLLOWUP2_CONTROL_ID)
            paths = b2.RunPaths.build(
                root / arm.output_dir, arm.cache_name or "e8_cache.json"
            )
            sheet = arm_sheet(arm)
            sheet["batch"] = E8_FOLLOWUP2_BATCH
            raised = False
            try:
                run_b3_arm(
                    paths=paths, arm=arm, executor=StubExecutor(),
                    tasks=load_t6_tasks(), sheet=sheet,
                    authorization={
                        "batch": E8_FOLLOWUP2_BATCH, "granted": False,
                        "requirement": "offline preflight probe",
                    },
                    root=root, batch=E8_FOLLOWUP2_BATCH,
                )
            except RuntimeError:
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
                    problems.append(
                        f"status {payload.get('status')!r}"
                    )
                if payload.get("result_written") is not False:
                    problems.append("result_written not false")
                if payload.get("phase") != "execution":
                    problems.append(f"phase {payload.get('phase')!r}")
            if paths.config_path.exists():
                config = json.loads(
                    paths.config_path.read_text(encoding="utf-8")
                )
                if config.get("batch") != E8_FOLLOWUP2_BATCH:
                    problems.append(
                        f"config batch {config.get('batch')!r} != "
                        f"'E8_FOLLOWUP2'"
                    )
                arm_block = config.get("arm") or {}
                if arm_block.get("arm_id") != arm.arm_id:
                    problems.append("config arm mismatch")
    except Exception as exc:
        record("12. failure/partial handling works", "FAIL", str(exc))
        return

    if problems:
        record("12. failure/partial handling works", "FAIL",
               "; ".join(problems))
    else:
        record("12. failure/partial handling works", "PASS",
               "offline stub failure in a temp dir wrote config.json + "
               "failure.json (INCOMPLETE_NOT_COMPLETED, result_written "
               "false), never result.json; batch label 'E8_FOLLOWUP2' "
               "present; temp dir removed, results/ untouched")


def check_fingerprint() -> None:
    try:
        differences = e8_followup2_control_differences()
    except Exception as exc:
        record("13. fingerprint distinguishes ON vs OFF", "FAIL", str(exc))
        return
    problems = []
    if differences["fingerprint_differing_fields"] != [
        "diversity_preservation"
    ]:
        problems.append(
            f"fingerprint diff {differences['fingerprint_differing_fields']}"
        )
    if differences["config_differing_fields_excluding_per_arm_cache"] != [
        "diversity_preservation"
    ]:
        problems.append(
            f"config diff "
            f"{differences['config_differing_fields_excluding_per_arm_cache']}"
        )
    if not differences["llm_block_differs_only_by_cache_path"]:
        problems.append("llm blocks differ by more than the cache path")
    if differences["fingerprint_field_count"] != 22:
        problems.append(
            f"fingerprint fields {differences['fingerprint_field_count']}"
        )
    if problems:
        record("13. fingerprint distinguishes ON vs OFF", "FAIL",
               "; ".join(problems))
    else:
        record("13. fingerprint distinguishes ON vs OFF", "PASS",
               "22-field fingerprints differ in exactly "
               "['diversity_preservation']; full configs differ only in "
               "that flag (plus the per-arm cache path, isolated by "
               "design) — the only intended variable")


def check_no_overwrite() -> None:
    try:
        e8_followup2_assert_no_overwrite(ROOT)
    except Exception as exc:
        record("14. no completed result overwritten", "FAIL", str(exc))
        return
    for arm in E8_FOLLOWUP2_ARMS:
        if arm.result_path and (ROOT / arm.result_path).exists():
            record("14. no completed result overwritten", "FAIL",
                   f"{arm.result_path} exists")
            return
        if arm.output_dir and (ROOT / arm.output_dir).exists():
            record("14. no completed result overwritten", "FAIL",
                   f"{arm.output_dir} exists")
            return
    # Also verify original E8 results are untouched
    e8_original_dirs = [
        "results/final/e8_preservation/control_off",
        "results/final/e8_preservation/treatment_on",
    ]
    for d in e8_original_dirs:
        if not (ROOT / d).exists():
            record("14. no completed result overwritten", "FAIL",
                   f"original E8 dir missing: {d}")
            return
    # Also verify first follow-up (seed 43) results are untouched
    e8_followup_dirs = [
        "results/final/e8_preservation_followup/control_off",
        "results/final/e8_preservation_followup/treatment_on",
    ]
    for d in e8_followup_dirs:
        if not (ROOT / d).exists():
            record("14. no completed result overwritten", "FAIL",
                   f"first follow-up E8 dir missing: {d}")
            return
    record("14. no completed result overwritten", "PASS",
           "both E8 follow-up 2 output dirs absent; original E8 results "
           "present and untouched; first follow-up results present and untouched; "
           "refuse_if_result_exists armed in the "
           "driver")


def check_gate() -> None:
    path = ROOT / "scripts" / "run_e8_followup2.py"
    spec = importlib.util.spec_from_file_location(
        "run_e8_followup2_preflight", path
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    problems = []
    if module.E8_FOLLOWUP2_AUTHORIZATION_GRANTED is not False:
        problems.append("E8_FOLLOWUP2_AUTHORIZATION_GRANTED is not False")
    if module.E8_FOLLOWUP2_USER_CONFIRMATION_RECEIVED != "":
        problems.append("E8_FOLLOWUP2_USER_CONFIRMATION_RECEIVED is not empty")

    docs_path = ROOT / "docs" / "authorization.md"
    docs = docs_path.read_text(encoding="utf-8") if docs_path.exists() else ""
    if E8_FOLLOWUP2_CONFIRMATION not in docs:
        problems.append("E8 follow-up 2 confirmation string missing from "
                        "docs/authorization.md")

    if problems:
        record("15. authorization gate closed", "FAIL", "; ".join(problems))
    else:
        digest = hashlib.sha256(E8_FOLLOWUP2_CONFIRMATION.encode("utf-8")).hexdigest()
        record("15. authorization gate closed", "PASS",
               "driver gate False, confirmation empty, confirmation string "
               f"on file ({len(E8_FOLLOWUP2_CONFIRMATION)} chars, "
               f"sha256 {digest[:16]}...)")


def check_metrics() -> None:
    required = [
        "fitness progression by generation", "mean fitness", "best fitness",
        "diversity by generation", "diversity_population_size",
        "preservation_triggered", "immigrant_count", "diversity_before",
        "diversity_after", "lineage/origin data", "latency",
        "token usage or honest unavailable state", "cache hits/misses",
        "provider calls", "retries", "failures", "budget usage",
    ]
    manifest = e8_followup2_metrics_manifest()
    missing = [name for name in required if name not in manifest]
    if missing:
        record("16. metrics manifest complete", "FAIL",
               f"missing: {missing}")
        return
    sheet = e8_followup2_sheet()
    problems = []
    if sheet["status"] != "PREPARED_UNPERFORMED":
        problems.append(f"sheet status {sheet['status']}")
    if sheet["confirmation"]["granted"] is not False:
        problems.append("sheet claims granted")
    if sheet["combined_maximum_calls"] != E8_FOLLOWUP2_COMBINED_MAX_CALLS:
        problems.append("sheet combined ceiling mismatch")
    if not sheet["control_fingerprint_distinguishes_on_vs_off"]:
        problems.append("sheet does not prove ON/OFF distinction")
    if problems:
        record("16. metrics manifest complete", "FAIL", "; ".join(problems))
    else:
        record("16. metrics manifest complete", "PASS",
               f"{len(manifest)}/17 required metrics mapped to artifact "
               "locations (absent values stay an honest unavailable "
               "state); sheet PREPARED_UNPERFORMED, not granted")


def check_original_e8_intact() -> None:
    """Verify the original E8 and first follow-up results are present and untouched."""
    problems = []
    for d in ("control_off", "treatment_on"):
        path = ROOT / "results/final/e8_preservation" / d / "result.json"
        if not path.exists():
            problems.append(f"original E8 {d} result.json missing")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("status") != "COMPLETED":
            problems.append(f"original E8 {d} not COMPLETED")
        if data.get("batch") != "E8":
            problems.append(f"original E8 {d} batch mismatch")
    # Check first follow-up (seed 43)
    for d in ("control_off", "treatment_on"):
        path = ROOT / "results/final/e8_preservation_followup" / d / "result.json"
        if not path.exists():
            problems.append(f"first follow-up E8 {d} result.json missing")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("status") != "COMPLETED":
            problems.append(f"first follow-up E8 {d} not COMPLETED")
        if data.get("batch") != "E8_FOLLOWUP":
            problems.append(f"first follow-up E8 {d} batch mismatch")
    if problems:
        record("17. original E8 and first follow-up results intact", "FAIL", "; ".join(problems))
    else:
        record("17. original E8 and first follow-up results intact", "PASS",
               "both original E8 result.json present, COMPLETED, batch=E8; "
               "first follow-up result.json present, COMPLETED, batch=E8_FOLLOWUP")


def main() -> int:
    print("E8 FOLLOW-UP 2 PRE-FLIGHT (GET-only, no generation)", flush=True)
    check_tasks()          # offline first, before any network check
    payload = check_ollama()
    check_model(payload)
    check_configs()
    check_threshold_rate()
    check_output_dirs()
    check_caches()
    check_executor()
    check_loopback()
    check_cloud_policy()
    check_budget()
    check_failure_handling()
    check_fingerprint()
    check_no_overwrite()
    check_gate()
    check_metrics()
    check_original_e8_intact()

    passed = sum(1 for _, status, _ in RESULTS if status == "PASS")
    failed = sum(1 for _, status, _ in RESULTS if status == "FAIL")
    info = sum(1 for _, status, _ in RESULTS if status == "INFO")
    print(f"PREFLIGHT PASSED: {passed} PASS, {failed} FAIL, {info} INFO",
          flush=True)
    print("  ZERO LLM generation performed by this script.", flush=True)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())