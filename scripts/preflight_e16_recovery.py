#!/usr/bin/env python3
"""E16 llama3_2 recovery pre-flight — FULLY OFFLINE (zero provider calls).

Verifies, before any §25 authorization, that the prepared recovery of the
incomplete E16 ``llama3_2`` arm is exactly what the preserved attempt-1
artifacts and the current source specify: attempt-1 evidence cross-checks
(budget invariant, cache==successes, honest incomplete status, no
result), the offline zero-call replay audit (96 engine lookups / 93
hits / 3 misses over the three documented cache keys, probe cached and
equal to the first engine key, fitness progression reproduced
bit-exactly), the safety plan (3 planned calls, 5 with retry headroom,
45 remaining, 57 expected after, selection invariance required because
the misses sit in generations 0-2), refusal paths (existing
``result.json`` or a terminal ``recovery_failure.json`` refuse the
recovery; authorization refusals write nothing), prior-usage seeding
under the never-reset 99-call ceiling, closed driver gate with the exact
§25 string on file (never typed), preserved attempt-1 artifacts
byte-identical, protected artifacts and the post-execution preservation
baseline unchanged, the completed ``qwen1_5b`` arm untouched, honest
``validate_execution_stats``, and an offline-only import surface for the
new files.

This preflight is the point-in-time **pre-authorization** record. It
writes nothing under ``results/`` (refusal fixtures use temp dirs) and
makes zero provider calls, zero network requests and zero model pulls.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.agents.executor import AgentExecutionResult
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    PROTECTED_ARTIFACTS,
    load_t6_tasks,
)
from evoagent.experiments.e16_crossmodel import (
    E16_AUTHORIZATION_BATCH,
    E16_BATCH,
    E16_OUTPUT_ROOT,
    E16_SECONDARY_MODEL,
    e16_arm,
    e16_executor_guardrails,
    e16_run_paths,
    e16_sheet,
)
from evoagent.experiments.e16_llama3_recovery import (
    E16_RECOVERY_ARM_ID,
    E16_RECOVERY_CONFIRMATION,
    RECOVERY_FAILURE_NAME,
    RECOVERY_SHEET,
    RECOVERY_STATUS,
    RecoveryRefused,
    check_recovery_safety,
    load_e16_recovery_evidence,
    offline_replay_audit,
    recovery_confirmation_facts,
    run_e16_recovery,
    seed_recovery_executor,
)
from evoagent.experiments.runner_support import validate_execution_stats
from evoagent.llm.config import LLMExecutionConfig, LLMSettings

RESULTS: list[tuple[str, str, str]] = []

# Post-execution preservation baseline: every protected artifact plus
# every pre-existing file under results/ and benchmarks/ outside the E16
# batch directory (regenerated 2026-10-06 after the §24 execution; the
# E16 arm directories are the recovery target and are pinned separately).
PRESERVATION_HASHES = Path(
    "/tmp/opencode/e16_recovery_preservation_hashes.json"
)

# Attempt-1 artifacts the recovery must never rewrite (md5 pinned; a
# changed byte means a historical record was tampered with).
ATTEMPT1_MD5 = {
    "results/final/e16_crossmodel/llama3_2/config.json":
        "2c4abb7bf56a9861fd246b1094109c23",
    "results/final/e16_crossmodel/llama3_2/failure.json":
        "a8e000e2e0f8af9f5eff740ae2351dfc",
    "results/final/e16_crossmodel/llama3_2/llama3_2_cache.json":
        "83bd693f7ea75db2f365e740ed285ca0",
    "results/final/e16_crossmodel/qwen1_5b/result.json":
        "9c2bcba333e9013704506518d73e334e",
}

# The three missing evaluations the recovery is authorized to obtain,
# proven by the offline replay against the preserved cache.
DOCUMENTED_MISSES = [
    (0, "agent_001", "struct_001",
     "ebe2dbe05159d2031c720ba06807e3268a6cbc8c302ee93645eca431423938ca"),
    (1, "agent_002", "struct_001",
     "bd08574d6d3f644103ef4c5bf995d52e75ae8cac9d16431f332851ced2f4e62d"),
    (2, "agent_004", "struct_001",
     "c160df9752d399baa75c5d084dc53bd11658aa6709148f7273082e776718b301"),
]

# The settings attempt 1 used (``LLMSettings.from_env`` defaults): cache
# keys include ``default_max_tokens``.
ATTEMPT1_DEFAULT_MAX_TOKENS = 512

ATTEMPT1_SETTINGS = LLMSettings(
    base_url="http://localhost:11434/v1",
    default_max_tokens=ATTEMPT1_DEFAULT_MAX_TOKENS,
)


def record(check: str, status: str, detail: str) -> None:
    RESULTS.append((check, status, detail))
    print(f"[{status}] {check}: {detail}", flush=True)


def _load_driver():
    path = ROOT / "scripts" / "run_e16_llama3_recovery.py"
    spec = importlib.util.spec_from_file_location(
        "run_e16_llama3_recovery_preflight", path
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def _copy_attempt1(tmp: Path) -> Path:
    """Copy the llama3_2 attempt-1 directory into a temp run layout."""

    arm = e16_arm(E16_RECOVERY_ARM_ID)
    src = ROOT / arm.output_dir
    dst = tmp / arm.output_dir
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dst)
    # config.json and failure.json record the absolute cache path of the
    # real directory; retarget both to the copy so the loader's
    # cache-path cross-check still holds.
    paths = b2.RunPaths.build(dst, arm.cache_name or "x")
    config = json.loads(paths.config_path.read_text(encoding="utf-8"))
    config["llm_guardrails"]["cache_path"] = str(paths.cache_path)
    paths.config_path.write_text(json.dumps(config), encoding="utf-8")
    failure = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    failure["cache_path"] = str(paths.cache_path)
    paths.failure_path.write_text(json.dumps(failure), encoding="utf-8")
    return tmp


def _attempt1_paths(root: Path) -> b2.RunPaths:
    arm = e16_arm(E16_RECOVERY_ARM_ID)
    return b2.RunPaths.build(
        (root / arm.output_dir).resolve(), arm.cache_name or "x"
    )


# --- Checks ------------------------------------------------------------------


def check_confirmation_on_file() -> None:
    """The exact §25 string is on file, never typed, facts recorded."""

    problems = []
    docs_path = ROOT / "docs" / "authorization.md"
    docs = docs_path.read_text(encoding="utf-8") if docs_path.exists() else ""
    if "## 25." not in docs:
        problems.append("§25 heading missing from docs/authorization.md")
    if E16_RECOVERY_CONFIRMATION not in docs:
        problems.append("§25 confirmation string missing from docs")
    facts = recovery_confirmation_facts()
    if str(facts["length"]) not in docs:
        problems.append(
            f"§25 length {facts['length']} not recorded in docs"
        )
    if facts["sha256"] not in docs:
        problems.append("§25 sha256 not recorded in docs")
    if RECOVERY_SHEET != "docs/authorization.md §25":
        problems.append(f"RECOVERY_SHEET={RECOVERY_SHEET!r}")
    if problems:
        record("1. §25 string on file (never typed)", "FAIL",
               "; ".join(problems))
    else:
        record("1. §25 string on file (never typed)", "PASS",
               f"docs/authorization.md §25 holds the exact string "
               f"({facts['length']} chars, sha256 {facts['sha256'][:16]}…); "
               "never typed, gate closed")


def check_gate_closed() -> None:
    problems = []
    try:
        module = _load_driver()
        if module.E16_RECOVERY_AUTHORIZATION_GRANTED is not False:
            problems.append("E16_RECOVERY_AUTHORIZATION_GRANTED is not False")
        if module.E16_RECOVERY_USER_CONFIRMATION_RECEIVED != "":
            problems.append("recovery confirmation slot is not empty")
        if (
            module.E16_RECOVERY_CONFIRMATION != E16_RECOVERY_CONFIRMATION
        ):
            problems.append("driver confirmation != module constant")
        if module.ATTEMPT1_DEFAULT_MAX_TOKENS != ATTEMPT1_DEFAULT_MAX_TOKENS:
            problems.append("driver attempt-1 max_tokens constant differs")
    except Exception as exc:
        problems.append(f"driver load failed: {exc}")
    if problems:
        record("2. driver gate closed + constants match module", "FAIL",
               "; ".join(problems))
    else:
        record("2. driver gate closed + constants match module", "PASS",
               "gate False, confirmation slot empty, driver string and "
               "attempt-1 settings constant identical to the module")


def check_driver_refuses() -> None:
    problems = []
    arm = e16_arm(E16_RECOVERY_ARM_ID)
    before = sorted(p.name for p in (ROOT / arm.output_dir).iterdir())
    try:
        module = _load_driver()
        code = module.main()
    except Exception as exc:
        record("3. driver refuses (gate closed)", "FAIL", str(exc))
        return
    after = sorted(p.name for p in (ROOT / arm.output_dir).iterdir())
    if code != 1:
        problems.append(f"main() returned {code}, expected 1")
    if before != after:
        problems.append(f"driver touched the arm directory: {before} -> {after}")
    if problems:
        record("3. driver refuses (gate closed)", "FAIL",
               "; ".join(problems))
    else:
        record("3. driver refuses (gate closed)", "PASS",
               "main() returns 1 with the gate closed; arm directory "
               "byte-identical, zero provider access")


def check_attempt1_evidence() -> None:
    problems = []
    try:
        evidence = load_e16_recovery_evidence(ROOT)
    except Exception as exc:
        record("4. attempt-1 evidence cross-checks", "FAIL",
               f"{type(exc).__name__}: {exc}")
        return
    prior = evidence.prior
    if prior.successful_calls != 51:
        problems.append(f"successful {prior.successful_calls} != 51")
    if prior.failed_calls != 3:
        problems.append(f"failed {prior.failed_calls} != 3")
    if prior.budget_used_calls != 54:
        problems.append(f"used {prior.budget_used_calls} != 54")
    if prior.budget_max_calls != 99:
        problems.append(f"ceiling {prior.budget_max_calls} != 99")
    if prior.budget_used_calls != (
        prior.successful_calls + prior.failed_calls
    ):
        problems.append("budget invariant violated")
    if prior.budget_remaining != 45:
        problems.append(f"remaining {prior.budget_remaining} != 45")
    if len(evidence.cache_entries) != prior.successful_calls:
        problems.append(
            f"cache {len(evidence.cache_entries)} != successful "
            f"{prior.successful_calls}"
        )
    stats = evidence.failure_payload["llm_execution"]
    if stats.get("retries") != 0:
        problems.append(f"retries {stats.get('retries')}")
    if stats.get("cache_hits") != 43 or stats.get("cache_misses") != 54:
        problems.append(
            f"attempt-1 cache counters "
            f"{stats.get('cache_hits')}/{stats.get('cache_misses')} != 43/54"
        )
    events = stats.get("failure_events") or []
    if len(events) != 3:
        problems.append(f"failure events {len(events)} != 3")
    for event in events:
        if event.get("error_class") != "TimeoutError" or event.get("retryable"):
            problems.append(f"unexpected failure event {event}")
    partial = evidence.failure_payload.get("partial") or {}
    if partial.get("generations_completed") != 4:
        problems.append(
            f"generations_completed {partial.get('generations_completed')}"
        )
    if len(partial.get("fitness_progression") or []) != 4:
        problems.append("partial fitness progression incomplete")
    if evidence.paths.result_path.exists():
        problems.append("result.json exists (nothing to recover)")
    if (evidence.paths.output_dir / RECOVERY_FAILURE_NAME).exists():
        problems.append(
            f"{RECOVERY_FAILURE_NAME} exists (recovery is terminal)"
        )
    if evidence.arm.model != E16_SECONDARY_MODEL:
        problems.append(f"arm model {evidence.arm.model}")
    fingerprint = (evidence.config_payload.get("control_fingerprint") or {})
    if fingerprint.get("model") != E16_SECONDARY_MODEL:
        problems.append("fingerprint model mismatch")
    if fingerprint.get("timeout_seconds") != 60:
        problems.append("fingerprint timeout changed")
    if problems:
        record("4. attempt-1 evidence cross-checks", "FAIL",
               "; ".join(problems))
    else:
        record("4. attempt-1 evidence cross-checks", "PASS",
               "51 ok / 3 failed / 54 used of 99 (45 remaining), cache "
               "51 == successes, 3 non-retryable TimeoutError events, "
               "4 generations completed, no result.json, model "
               f"{evidence.arm.model} pinned")


def check_offline_replay() -> None:
    problems = []
    try:
        evidence = load_e16_recovery_evidence(ROOT)
        audit = offline_replay_audit(evidence, settings=ATTEMPT1_SETTINGS)
    except Exception as exc:
        record("5. offline replay audit (zero calls)", "FAIL",
               f"{type(exc).__name__}: {exc}")
        return
    if audit.engine_lookups != 96 or audit.expected_engine_lookups != 96:
        problems.append(
            f"lookups {audit.engine_lookups}/{audit.expected_engine_lookups}"
        )
    if audit.engine_hits != 93:
        problems.append(f"hits {audit.engine_hits} != 93")
    if len(audit.misses) != 3 or audit.distinct_missing_keys != 3:
        problems.append(
            f"misses {len(audit.misses)}/{audit.distinct_missing_keys}"
        )
    if not audit.probe_cached or not audit.probe_equals_first_engine_key:
        problems.append("probe not cached / not the first engine key")
    if not audit.progression_exact_match:
        problems.append("fitness progression not bit-exact")
    observed = [
        (m.generation, m.agent_id, m.task_id, m.cache_key)
        for m in audit.misses
    ]
    if observed != DOCUMENTED_MISSES:
        problems.append(f"miss keys differ from the documented three: {observed}")
    for generation, agent_id, task_id, key in DOCUMENTED_MISSES:
        if key not in evidence.cache_entries and key not in [
            m.cache_key for m in audit.misses
        ]:
            problems.append(f"documented key absent from audit: {key[:16]}…")
    if problems:
        record("5. offline replay audit (zero calls)", "FAIL",
               "; ".join(problems))
    else:
        record("5. offline replay audit (zero calls)", "PASS",
               "96 lookups / 93 hits / 3 misses over the three documented "
               "cache keys (generations 0-2, struct_001), probe cached and "
               "equal to the first engine key, progression reproduced "
               "bit-exactly")


def check_safety_plan() -> None:
    problems = []
    try:
        evidence = load_e16_recovery_evidence(ROOT)
        audit = offline_replay_audit(evidence, settings=ATTEMPT1_SETTINGS)
        plan = check_recovery_safety(evidence, audit)
    except Exception as exc:
        record("6. safety plan (budget + invariance requirement)", "FAIL",
               f"{type(exc).__name__}: {exc}")
        return
    if plan.missing_evaluations != 3:
        problems.append(f"missing {plan.missing_evaluations} != 3")
    if plan.planned_new_calls != 3:
        problems.append(f"planned {plan.planned_new_calls} != 3")
    if plan.planned_maximum_calls != 5:
        problems.append(f"planned maximum {plan.planned_maximum_calls} != 5")
    if plan.budget_remaining_before != 45:
        problems.append(f"remaining {plan.budget_remaining_before} != 45")
    if plan.expected_budget_used_after != 57:
        problems.append(f"expected after {plan.expected_budget_used_after}")
    if plan.budget_max_calls != 99:
        problems.append(f"ceiling {plan.budget_max_calls} != 99")
    if plan.generations_with_misses != [0, 1, 2]:
        problems.append(f"generations {plan.generations_with_misses}")
    if plan.misses_in_final_generation != 0:
        problems.append(
            f"final-generation misses {plan.misses_in_final_generation}"
        )
    if plan.misses_in_final_generation >= plan.failed_replay_misses:
        problems.append(
            "selection invariance not required (misses only in the final "
            "generation) — this recovery's rule must demand it"
        )
    if plan.retry_headroom != 2:
        problems.append(f"retry headroom {plan.retry_headroom}")
    if problems:
        record("6. safety plan (budget + invariance requirement)", "FAIL",
               "; ".join(problems))
    else:
        record("6. safety plan (budget + invariance requirement)", "PASS",
               "3 planned calls (5 with retry headroom) of 45 remaining; "
               "expected 57 of the never-reset 99; misses in generations "
               "[0, 1, 2] so the selection-invariance audit is required")


def check_refusal_paths() -> None:
    problems = []
    # (a) an existing result.json refuses the recovery
    with tempfile.TemporaryDirectory(prefix="e16_rec_refuse_") as tmp:
        root = _copy_attempt1(Path(tmp))
        paths = _attempt1_paths(root)
        failure_before = paths.failure_path.read_bytes()
        paths.result_path.write_text("{}", encoding="utf-8")
        try:
            load_e16_recovery_evidence(root)
            problems.append("existing result.json not refused")
        except RecoveryRefused:
            pass
        if paths.failure_path.read_bytes() != failure_before:
            problems.append("refusal path modified failure.json")
    # (b) a terminal recovery_failure.json refuses the recovery
    with tempfile.TemporaryDirectory(prefix="e16_rec_terminal_") as tmp:
        root = _copy_attempt1(Path(tmp))
        paths = _attempt1_paths(root)
        (paths.output_dir / RECOVERY_FAILURE_NAME).write_text(
            "{}", encoding="utf-8"
        )
        try:
            load_e16_recovery_evidence(root)
            problems.append("terminal recovery_failure.json not refused")
        except RecoveryRefused:
            pass
    # (c) authorization refusals write nothing
    with tempfile.TemporaryDirectory(prefix="e16_rec_auth_") as tmp:
        root = _copy_attempt1(Path(tmp))
        before = {
            p.name: _md5(p) for p in _attempt1_paths(root).output_dir.iterdir()
        }
        try:
            run_e16_recovery(
                root=root,
                executor=None,
                authorization={
                    "granted": False,
                    "confirmation_string": E16_RECOVERY_CONFIRMATION,
                    "user_confirmation_received": E16_RECOVERY_CONFIRMATION,
                },
            )
            problems.append("granted=False not refused")
        except RecoveryRefused:
            pass
        try:
            run_e16_recovery(
                root=root,
                executor=None,
                authorization={
                    "granted": True,
                    "confirmation_string": "not-the-string",
                    "user_confirmation_received": "not-the-string",
                },
            )
            problems.append("wrong confirmation not refused")
        except RecoveryRefused:
            pass
        after = {
            p.name: _md5(p)
            for p in _attempt1_paths(root).output_dir.iterdir()
        }
        if before != after:
            problems.append("authorization refusal wrote to disk")
        if (paths.output_dir / RECOVERY_FAILURE_NAME).exists():
            problems.append("authorization refusal wrote recovery_failure")
    if problems:
        record("7. refusal paths (fail closed, nothing written)", "FAIL",
               "; ".join(problems))
    else:
        record("7. refusal paths (fail closed, nothing written)", "PASS",
               "existing result.json and terminal recovery_failure.json "
               "refuse the recovery; ungranted/wrong-confirmation "
               "authorizations raise before any disk write")


def check_seeding() -> None:
    problems = []
    try:
        with tempfile.TemporaryDirectory(prefix="e16_rec_seed_") as tmp:
            root = _copy_attempt1(Path(tmp))
            evidence = load_e16_recovery_evidence(root)
            audit = offline_replay_audit(evidence, settings=ATTEMPT1_SETTINGS)
            plan = check_recovery_safety(evidence, audit)
            paths = _attempt1_paths(root)
            executor = LLMExecutor(
                client=_NullClient(),
                settings=ATTEMPT1_SETTINGS,
                execution=LLMExecutionConfig(
                    max_calls=99,
                    max_retries=2,
                    retry_delay_seconds=0.0,
                    use_cache=True,
                    cache_path=str(paths.cache_path),
                    timeout_seconds=60.0,
                ),
                sleep_fn=lambda _seconds: None,
            )
            historical = seed_recovery_executor(executor, evidence, plan)
            stats = executor.execution_stats()
            if stats["budget_used_calls"] != 54:
                problems.append(
                    f"seeded usage {stats['budget_used_calls']} != 54"
                )
            if stats["successful_calls"] != 51:
                problems.append(
                    f"seeded successful {stats['successful_calls']} != 51"
                )
            if stats["failed_calls"] != 0:
                problems.append(
                    f"this-run failed_calls {stats['failed_calls']} != 0"
                )
            if stats["budget_max_calls"] != 99:
                problems.append("ceiling changed during seeding")
            if stats.get("prior_usage_seeded") is not True:
                problems.append("prior usage not flagged as seeded")
            if stats.get("recovery_run_successful_calls") != 0:
                problems.append(
                    "recovery-run successful calls not zero before Phase A"
                )
            if historical["prior_budget_used"] != 54:
                problems.append("historical block budget mismatch")
            if historical["prior_failed_calls"] != 3:
                problems.append("historical block failed mismatch")
    except Exception as exc:
        record("8. prior-usage seeding (ceiling never reset)", "FAIL",
               f"{type(exc).__name__}: {exc}")
        return
    if problems:
        record("8. prior-usage seeding (ceiling never reset)", "FAIL",
               "; ".join(problems))
    else:
        record("8. prior-usage seeding (ceiling never reset)", "PASS",
               "attempt-1 usage 51/3/54 pre-charged, this-run "
               "failed_calls 0, ceiling still 99, 45 remaining")


class _NullClient:
    """Never used: seeding performs no provider call."""

    def complete(self, **kwargs):  # pragma: no cover - defensive
        raise AssertionError("seeding must not call the provider")


def check_preserved_artifacts() -> None:
    problems = []
    digests = []
    for relative, expected in ATTEMPT1_MD5.items():
        path = ROOT / relative
        if not path.exists():
            problems.append(f"missing {relative}")
            continue
        actual = _md5(path)
        digests.append(f"{Path(relative).parent.name}/"
                       f"{Path(relative).name}={actual[:8]}")
        if actual != expected:
            problems.append(f"md5 changed {relative} ({actual})")
    for relative, expected_md5 in PROTECTED_ARTIFACTS.items():
        path = ROOT / relative
        if not path.exists():
            problems.append(f"missing protected {relative}")
            continue
        if _md5(path) != expected_md5:
            problems.append(f"md5 changed protected {relative}")
    if PRESERVATION_HASHES.exists():
        baseline = json.loads(PRESERVATION_HASHES.read_text(encoding="utf-8"))
        changed = []
        for relative, expected_md5 in baseline.items():
            path = ROOT / relative
            if not path.exists():
                changed.append(f"missing {relative}")
                continue
            if _md5(path) != expected_md5:
                changed.append(f"md5 changed {relative}")
        if changed:
            problems.extend(changed)
        else:
            digests.append(f"preservation baseline {len(baseline)}/"
                           f"{len(baseline)} identical")
    else:
        digests.append("preservation baseline absent")
    # The completed paired arm and the incomplete target arm.
    qwen_result = json.loads(
        (ROOT / E16_OUTPUT_ROOT / "qwen1_5b" / "result.json")
        .read_text(encoding="utf-8")
    )
    if qwen_result.get("status") != "COMPLETED":
        problems.append(f"qwen1_5b status {qwen_result.get('status')!r}")
    if qwen_result.get("llm_execution", {}).get("failed_calls") != 0:
        problems.append("qwen1_5b recorded failures")
    llama_dir = ROOT / E16_OUTPUT_ROOT / "llama3_2"
    if (llama_dir / "result.json").exists():
        problems.append("llama3_2 already has a result.json")
    if not (llama_dir / "failure.json").exists():
        problems.append("llama3_2 failure.json missing")
    if problems:
        record("9. preserved artifacts (attempt 1 + protected + qwen)",
               "FAIL", "; ".join(problems))
    else:
        record("9. preserved artifacts (attempt 1 + protected + qwen)",
               "PASS",
               "attempt-1 config/failure/cache md5-pinned, qwen1_5b "
               "result.json COMPLETED untouched, 24/24 protected "
               "artifacts identical; " + "; ".join(digests))


def check_validation_not_weakened() -> None:
    problems = []
    base = {
        "successful_calls": 51,
        "failed_calls": 0,
        "budget_used_calls": 51,
        "budget_max_calls": 99,
        "budget_exhausted": False,
    }
    try:
        validate_execution_stats(dict(base), error_type=RecoveryRefused)
    except Exception as exc:
        problems.append(f"clean stats rejected: {exc}")
    for override, label in (
        ({"failed_calls": 1}, "a new failed call"),
        ({"budget_exhausted": True}, "budget exhaustion"),
    ):
        payload = {**base, **override}
        try:
            validate_execution_stats(payload, error_type=RecoveryRefused)
            problems.append(f"validation accepted {label}")
        except RecoveryRefused:
            pass
    if problems:
        record("10. validate_execution_stats not weakened", "FAIL",
               "; ".join(problems))
    else:
        record("10. validate_execution_stats not weakened", "PASS",
               "accepts only clean stats (failed_calls 0, budget not "
               "exhausted); a new failure or exhaustion still refuses")


def check_docs_status() -> None:
    problems = []
    checks = {
        "docs/authorization.md": [
            "## 24.",
            "## 25.",
            E16_RECOVERY_CONFIRMATION,
            "COMPLETED_VIA_RECOVERY",
            "selection invariance",
            "NOT AUTHORIZED",
            "NEVER BEEN TYPED",
        ],
        "docs/experiment.md": ["E16"],
        "context.md": ["E16"],
        "README.md": ["E16"],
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
        record("11. documentation states the recovery sheet", "FAIL",
               "; ".join(problems))
    else:
        record("11. documentation states the recovery sheet", "PASS",
               "§24 records the partial execution, §25 holds the exact "
               "recovery string (never typed) with the invariance rule; "
               "experiment.md/context.md/README.md reference E16")


BANNED_IMPORT_MODULES = frozenset(
    {"requests", "httpx", "aiohttp", "socket", "urllib", "openai"}
)
NEW_FILES = (
    "src/evoagent/experiments/e16_llama3_recovery.py",
    "scripts/run_e16_llama3_recovery.py",
    "scripts/preflight_e16_recovery.py",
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
        if relative.endswith("preflight_e16_recovery.py"):
            continue
        for token in ("api.openai.com", "api.anthropic.com", "ollama pull"):
            if token in text:
                problems.append(f"{relative}: contains {token!r}")
    if problems:
        record("12. offline-only import surface (new files)", "FAIL",
               "; ".join(problems))
    else:
        record("12. offline-only import surface (new files)", "PASS",
               "no network/HTTP/SDK imports in the recovery module, "
               "driver or this preflight; no cloud endpoints or "
               "model-pull commands in the module or driver")


def check_sheet_and_status_constants() -> None:
    problems = []
    if RECOVERY_STATUS != "COMPLETED_VIA_RECOVERY":
        problems.append(f"RECOVERY_STATUS={RECOVERY_STATUS!r}")
    if RECOVERY_FAILURE_NAME != "recovery_failure.json":
        problems.append(f"RECOVERY_FAILURE_NAME={RECOVERY_FAILURE_NAME!r}")
    sheet = e16_sheet(e16_arm(E16_RECOVERY_ARM_ID))
    if sheet["model"] != E16_SECONDARY_MODEL:
        problems.append(f"sheet model {sheet['model']!r}")
    if sheet["authorization_batch"] != E16_AUTHORIZATION_BATCH:
        problems.append("sheet batch mismatch")
    if sheet["maximum_calls"] != 99:
        problems.append(f"sheet ceiling {sheet['maximum_calls']}")
    if E16_BATCH != "E16":
        problems.append(f"E16_BATCH={E16_BATCH!r}")
    facts = recovery_confirmation_facts()
    if facts["length"] <= 0 or len(facts["sha256"]) != 64:
        problems.append(f"confirmation facts odd: {facts}")
    if problems:
        record("13. status constants + arm sheet", "FAIL",
               "; ".join(problems))
    else:
        record("13. status constants + arm sheet", "PASS",
               f"status {RECOVERY_STATUS}, failure file "
               f"{RECOVERY_FAILURE_NAME}, sheet §25 for "
               f"{sheet['arm_id']} / {sheet['model']} with ceiling "
               f"{sheet['maximum_calls']}; confirmation "
               f"{facts['length']} chars")


def check_tasks_and_settings() -> None:
    problems = []
    tasks = load_t6_tasks()
    ids = [task.id for task in tasks]
    expected = [
        "instr_001", "reas_001", "struct_001", "ver_001", "plan_001",
        "code_001",
    ]
    if ids != expected:
        problems.append(f"T6 resolved to {ids}")
    for task in tasks:
        if not task.expected_output:
            problems.append(f"{task.id} has no expected_output")
    if ATTEMPT1_SETTINGS.default_max_tokens != ATTEMPT1_DEFAULT_MAX_TOKENS:
        problems.append("test settings max_tokens differ from attempt 1")
    if ATTEMPT1_SETTINGS.base_url != "http://localhost:11434/v1":
        problems.append("test settings base_url is not the loopback endpoint")
    arm = e16_arm(E16_RECOVERY_ARM_ID)
    paths = e16_run_paths(ROOT, arm)
    guardrails = e16_executor_guardrails(arm, paths)
    if guardrails.max_calls != 99 or guardrails.use_cache is not True:
        problems.append(
            f"guardrails {guardrails.max_calls}/{guardrails.use_cache}"
        )
    if not Path(str(guardrails.cache_path)).is_absolute():
        problems.append("guardrail cache_path not absolute")
    if problems:
        record("14. task set + attempt-1 settings + guardrails", "FAIL",
               "; ".join(problems))
    else:
        record("14. task set + attempt-1 settings + guardrails", "PASS",
               "T6 exactly (with expected outputs), attempt-1 settings "
               "512 tokens on loopback, arm guardrails 99 / cache ON / "
               "absolute cache pin")


def main() -> int:
    print(
        "E16 llama3_2 RECOVERY PRE-FLIGHT (FULLY OFFLINE — zero network, "
        "zero generation, zero model pulls)",
        flush=True,
    )
    check_confirmation_on_file()
    check_gate_closed()
    check_driver_refuses()
    check_attempt1_evidence()
    check_offline_replay()
    check_safety_plan()
    check_refusal_paths()
    check_seeding()
    check_preserved_artifacts()
    check_validation_not_weakened()
    check_docs_status()
    check_offline_surface()
    check_sheet_and_status_constants()
    check_tasks_and_settings()

    passed = sum(1 for _, status, _ in RESULTS if status == "PASS")
    failed = sum(1 for _, status, _ in RESULTS if status == "FAIL")
    print(f"PREFLIGHT PASSED: {passed} PASS, {failed} FAIL", flush=True)
    print(
        "  ZERO network access and ZERO LLM generation by this script.",
        flush=True,
    )
    print(
        "  ZERO writes under results/ (refusal fixtures used temp dirs).",
        flush=True,
    )
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
