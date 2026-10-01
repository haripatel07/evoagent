#!/usr/bin/env python3
"""Read-only B3 pre-flight (batch B3: E5–E11). PREPARATION ONLY.

Runs only GET-only and offline checks. It never generates, never calls
Ollama's generation endpoints, never pulls a model, never writes inside
``results/``, and never touches a protected artifact.

Checks (one line each, PASS / FAIL / INFO):

  1.  Ollama reachable (GET /api/tags)
  2.  qwen2.5:1.5b present
  3.  T6 resolves to exactly six tasks
  4.  every B3 arm config validates (blocked arm reported separately)
  5.  output directories isolated and outside protected dirs
  6.  caches isolated (unique, per-arm, never an E1 cache name)
  7.  LLMExecutor selected with the arm guardrails
  8.  loopback guard active (accepts localhost, rejects cloud)
  9.  cloud/paid policy FORBIDDEN in every sheet and in the environment
  10. authorization gate closed (B3A driver gate False, §14 string on file)
  11. protected artifacts md5-identical
  12. shared-control reuse state (Group B — controls REUSABLE after B3A; readiness ≠ authorization, §16 prepared)
  13. B3A partition is exhaustive, disjoint, and self-covering

Exit code 0 = no FAIL (blocked arms and pending reuse are expected at
preparation time and reported explicitly), 1 = at least one FAIL.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.experiments.b3_batch import (
    B3A_CONFIRMATION,
    B3A_EXCLUDED_ARM_IDS,
    B3A_GROUP_A_ARM_IDS,
    B3A_GROUP_B_ARM_IDS,
    B3A_MAX_CALLS,
    B3_CONFIRMATION,
    ALL_ARMS,
    BLOCKED_ARMS,
    ENDPOINT,
    EXECUTABLE_ARMS,
    MODEL,
    PROTECTED_ARTIFACTS,
    REUSED_ARMS,
    T6_TASK_IDS,
    arm_guardrails,
    arm_group,
    arm_sheet,
    assert_b3_isolation,
    b3a_ceiling,
    expected_provider_calls,
    load_t6_tasks,
    reuse_status,
    validate_all_arms,
)
from evoagent.experiments.pilot import ensure_loopback_provider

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
        record("2. qwen2.5:1.5b present", "FAIL", "not checked (Ollama down)")
        return
    names = {model.get("name", "") for model in payload.get("models", [])}
    if MODEL in names or any(name.startswith(f"{MODEL}:") for name in names):
        record("2. qwen2.5:1.5b present", "PASS", f"installed: {sorted(names)}")
    else:
        record("2. qwen2.5:1.5b present", "FAIL",
               f"model {MODEL} not in {sorted(names)}")


def check_tasks() -> None:
    try:
        tasks = load_t6_tasks()
    except Exception as exc:
        record("3. T6 exactly six tasks", "FAIL", str(exc))
        return
    ids = [task.id for task in tasks]
    if ids == list(T6_TASK_IDS):
        record("3. T6 exactly six tasks", "PASS", ", ".join(ids))
    else:
        record("3. T6 exactly six tasks", "FAIL", f"resolved to {ids}")


def check_configs() -> None:
    try:
        configs = validate_all_arms()
    except Exception as exc:
        record("4. B3 arm configs validate", "FAIL", str(exc))
        return
    runnable = len(EXECUTABLE_ARMS) + len(REUSED_ARMS)
    if len(configs) != runnable:
        record("4. B3 arm configs validate", "FAIL",
               f"{len(configs)} configs for {runnable} runnable arms")
        return
    record("4. B3 arm configs validate", "PASS",
           f"{len(configs)}/{runnable} runnable arm configs valid; "
           f"blocked: {', '.join(a.arm_id for a in BLOCKED_ARMS) or 'none'}")
    for arm in BLOCKED_ARMS:
        record("4b. blocked arm fails closed", "INFO",
               f"{arm.arm_id}: {arm.blocked_reason}")


def check_isolation() -> None:
    try:
        assert_b3_isolation(ROOT)
    except Exception as exc:
        record("5/6. output + cache isolation", "FAIL", str(exc))
        return
    outputs = [arm.output_dir for arm in EXECUTABLE_ARMS]
    caches = [arm.cache_path for arm in EXECUTABLE_ARMS]
    record("5. output directories isolated", "PASS",
           f"{len(outputs)} distinct outputs, none inside protected dirs")
    record("6. caches isolated", "PASS",
           f"{len(caches)} distinct per-arm caches; no E1 cache name reused")

    problems = []
    completed, incomplete, recovered = [], [], []
    for arm in EXECUTABLE_ARMS:
        out = ROOT / arm.output_dir
        if not out.exists():
            continue
        names = {q.name for q in out.iterdir()}
        if "config.json" not in names:
            problems.append(f"{arm.arm_id}: config.json missing")
        has_result, has_failure = (
            "result.json" in names, "failure.json" in names
        )
        if has_result and has_failure:
            # only the §15-recovered arm may hold both: its attempt-1
            # failure.json is preserved next to the recovered result
            payload = json.loads(
                (out / "result.json").read_text(encoding="utf-8")
            )
            prior = json.loads(
                (out / "failure.json").read_text(encoding="utf-8")
            )
            if (
                payload.get("status") == "COMPLETED_VIA_RECOVERY"
                and prior.get("status") == "INCOMPLETE_NOT_COMPLETED"
                and prior.get("result_written") is False
            ):
                recovered.append(arm.arm_id)
            else:
                problems.append(
                    f"{arm.arm_id}: unexpected record pair "
                    f"(result={payload.get('status')!r}, "
                    f"failure={prior.get('status')!r})"
                )
        elif has_result:
            completed.append(arm.arm_id)
        elif has_failure:
            incomplete.append(arm.arm_id)
        else:
            problems.append(
                f"{arm.arm_id}: no terminal record (half-written run)"
            )
    for arm in list(REUSED_ARMS) + list(BLOCKED_ARMS):
        if arm.output_dir and (ROOT / arm.output_dir).exists():
            problems.append(
                f"{arm.arm_id}: output exists but it is outside Group A"
            )
    if problems:
        record("5b. output state consistent", "FAIL", "; ".join(problems))
    elif completed or incomplete or recovered:
        record(
            "5b. output state consistent", "PASS",
            "Group A only: " + f"{len(completed)} COMPLETED"
            + (f", {', '.join(recovered)} COMPLETED_VIA_RECOVERY"
               if recovered else "")
            + (f", incomplete: {', '.join(incomplete)}" if incomplete else "")
            + "; Group B/E8 have no output; no partial (non-terminal) dir",
        )
    else:
        record("5b. output state consistent", "PASS",
               "no B3 output directory exists yet (nothing executed)")


def check_executor() -> None:
    try:
        arm = EXECUTABLE_ARMS[0]
        guardrails = arm_guardrails(arm, arm.cache_path or "unused.json")
        executor = LLMExecutor.from_env(execution=guardrails)
    except Exception as exc:
        record("7. LLMExecutor selected", "FAIL", str(exc))
        return
    if not isinstance(executor, LLMExecutor):
        record("7. LLMExecutor selected", "FAIL",
               f"got {type(executor).__name__}")
        return
    if executor.settings.base_url != ENDPOINT:
        record("7. LLMExecutor selected", "FAIL",
               f"base_url {executor.settings.base_url} != {ENDPOINT}")
        return
    record("7. LLMExecutor selected", "PASS",
           f"LLMExecutor, base_url={executor.settings.base_url}, "
           f"guardrails max_calls={guardrails.max_calls} "
           f"(control arm {arm.arm_id})")


def check_loopback() -> None:
    try:
        ensure_loopback_provider(ENDPOINT)
    except Exception as exc:
        record("8. loopback guard active", "FAIL",
               f"guard rejected the authorized endpoint: {exc}")
        return
    try:
        ensure_loopback_provider("https://api.openai.com/v1")
    except Exception:
        record("8. loopback guard active", "PASS",
               "accepts localhost, rejects https://api.openai.com/v1")
    else:  # pragma: no cover - would mean the guard is broken
        record("8. loopback guard active", "FAIL",
               "guard accepted a non-loopback endpoint")


def check_cloud_policy() -> None:
    problems = []
    for arm in EXECUTABLE_ARMS + REUSED_ARMS + BLOCKED_ARMS:
        sheet = arm_sheet(arm)
        if sheet.get("cloud_fallback") != "FORBIDDEN":
            problems.append(f"{arm.arm_id}: cloud={sheet.get('cloud_fallback')}")
        if sheet.get("paid_fallback") != "FORBIDDEN":
            problems.append(f"{arm.arm_id}: paid={sheet.get('paid_fallback')}")
        endpoint = sheet.get("endpoint")
        if endpoint != ENDPOINT:
            problems.append(f"{arm.arm_id}: endpoint={endpoint}")

    env_base = os.environ.get("EVOAGENT_LLM_BASE_URL")
    if env_base:
        try:
            ensure_loopback_provider(env_base)
        except Exception:
            problems.append(f"EVOAGENT_LLM_BASE_URL={env_base} is not loopback")

    key_vars = [name for name in
                ("EVOAGENT_API_KEY", "EVOAGENT_LLM_API_KEY", "OPENAI_API_KEY")
                if os.environ.get(name)]

    if problems:
        record("9. cloud/paid forbidden", "FAIL", "; ".join(problems))
    else:
        record("9. cloud/paid forbidden", "PASS",
               "all 16 sheets FORBIDDEN; endpoint loopback"
               + (f"; info: API-key env vars present ({', '.join(key_vars)}), "
                  "unused by the loopback path"
                  if key_vars else "; no API-key env vars set"))


def check_gate() -> None:
    path = ROOT / "scripts" / "run_b3_arm.py"
    spec = importlib.util.spec_from_file_location("run_b3_arm_preflight", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    docs = (ROOT / "docs" / "authorization.md").read_text(encoding="utf-8")

    problems = []
    if module.B3A_AUTHORIZATION_GRANTED is not False:
        problems.append("B3A_AUTHORIZATION_GRANTED is not False")
    if module.B3A_USER_CONFIRMATION_RECEIVED != "":
        problems.append("B3A_USER_CONFIRMATION_RECEIVED is not empty")
    if B3A_CONFIRMATION not in docs:
        problems.append("§14 B3A confirmation string missing from "
                        "docs/authorization.md")
    if B3_CONFIRMATION not in docs:
        problems.append("§13 (superseded) confirmation string missing from "
                        "docs/authorization.md")

    if problems:
        record("10. authorization gate closed", "FAIL", "; ".join(problems))
    else:
        record("10. authorization gate closed", "PASS",
               "B3A driver gate False, confirmation empty, §14 string on "
               f"file ({len(B3A_CONFIRMATION)} chars); §13 retained as "
               "superseded")


def check_protected() -> None:
    problems = []
    for relative, expected in PROTECTED_ARTIFACTS.items():
        path = ROOT / relative
        if not path.exists():
            problems.append(f"missing {relative}")
            continue
        actual = hashlib.md5(path.read_bytes()).hexdigest()
        if actual != expected:
            problems.append(f"changed {relative} ({actual} != {expected})")
    if problems:
        record("11. protected artifacts safe", "FAIL", "; ".join(problems))
    else:
        record("11. protected artifacts safe", "PASS",
               f"{len(PROTECTED_ARTIFACTS)} md5s identical")


def check_reuse_state() -> None:
    counts: dict[str, list[str]] = {}
    for arm in REUSED_ARMS:
        entry = reuse_status(arm, ROOT)
        counts.setdefault(entry["status"], []).append(arm.arm_id)
        in_b3a = "group B" if arm_group(arm) == "B" else "excluded (E8)"
        record(
            f"12. reuse {arm.arm_id}",
            "INFO",
            f"{entry['status']} [{in_b3a}] — {entry['detail']}",
        )
    reusable = counts.get("REUSABLE", [])
    if reusable:
        record(
            "12b. reusable controls present", "PASS",
            f"{len(reusable)}/6 controls COMPLETED with exact fingerprint "
            "match — eligible for 0-call reuse under a later sheet; "
            "readiness is not authorization, so they remain Group B "
            "outside the B3A ceiling: " + ", ".join(sorted(reusable)),
        )
    else:
        record("12b. reusable controls present", "INFO",
               "no control reusable yet — reuse arms stay outside the "
               "B3A ceiling")


def check_partition() -> None:
    """B3A must cover every arm exactly once and self-cover its ceiling."""

    problems = []
    groups = [arm_group(arm) for arm in ALL_ARMS]
    if sorted(groups) != ["A"] * len(B3A_GROUP_A_ARM_IDS) + [
        "B"
    ] * len(B3A_GROUP_B_ARM_IDS) + ["excluded"] * len(B3A_EXCLUDED_ARM_IDS):
        problems.append(f"unexpected group sizes: {groups}")
    if sorted(
        B3A_GROUP_A_ARM_IDS + B3A_GROUP_B_ARM_IDS + B3A_EXCLUDED_ARM_IDS
    ) != sorted(arm.arm_id for arm in ALL_ARMS):
        problems.append("partition does not cover every arm")
    recomputed = sum(
        arm_guardrails(arm, arm.cache_path or "x").max_calls
        for arm in EXECUTABLE_ARMS
    )
    if recomputed != B3A_MAX_CALLS:
        problems.append(f"ceiling {B3A_MAX_CALLS} != recomputed {recomputed}")
    if B3A_MAX_CALLS < sum(
        arm_guardrails(arm, arm.cache_path or "x").max_calls
        for arm in EXECUTABLE_ARMS
        if arm.arm_id in B3A_GROUP_A_ARM_IDS
    ):
        problems.append("ceiling does not cover Group A")
    if any(arm_group(arm) != "A" for arm in EXECUTABLE_ARMS):
        problems.append("an executable arm is outside Group A")
    if any(arm_group(arm) == "A" for arm in REUSED_ARMS + BLOCKED_ARMS):
        problems.append("a reuse or blocked arm leaked into Group A")

    if problems:
        record("13. B3A partition", "FAIL", "; ".join(problems))
    else:
        record("13. B3A partition", "PASS",
               f"exhaustive + disjoint: Group A {len(B3A_GROUP_A_ARM_IDS)} "
               f"(ceiling {B3A_MAX_CALLS} = worst case of authorized work), "
               f"Group B {len(B3A_GROUP_B_ARM_IDS)} (not authorized), "
               f"excluded {len(B3A_EXCLUDED_ARM_IDS)} (E8)")


def main() -> int:
    print("B3A PRE-FLIGHT (GET-only, no generation)", flush=True)
    print(
        f"  model={MODEL} endpoint={ENDPOINT} task_set=T6 "
        f"batch B3A = Group A {len(B3A_GROUP_A_ARM_IDS)} arms "
        f"/ Group B {len(B3A_GROUP_B_ARM_IDS)} reuse arms (not authorized) "
        f"/ excluded {len(B3A_EXCLUDED_ARM_IDS)} (E8)",
        flush=True,
    )

    payload = check_ollama()
    check_model(payload)
    check_tasks()
    check_configs()
    check_isolation()
    check_executor()
    check_loopback()
    check_cloud_policy()
    check_gate()
    check_protected()
    check_reuse_state()

    ceiling = b3a_ceiling()
    print(
        "  B3A budget: group_a_max="
        f"{ceiling['max_calls']} group_a_expected={ceiling['expected_calls']} "
        f"worst_case_of_authorized_work={ceiling['worst_case_of_authorized_work']} "
        f"group_b_not_authorized={ceiling['group_b_fresh_max_calls_not_authorized']} "
        f"cumulative_if_group_b_ran_fresh={ceiling['cumulative_if_group_b_ran_fresh_not_authorized']} "
        "(NOT covered) "
        f"(per-arm Group A ceilings recomputed from source: "
        + ", ".join(
            f"{arm.arm_id}={arm_guardrails(arm, arm.cache_path or 'x').max_calls}"
            f"/{expected_provider_calls(arm)}"
            for arm in EXECUTABLE_ARMS
        )
        + ")",
        flush=True,
    )

    check_partition()

    failures = [entry for entry in RESULTS if entry[1] == "FAIL"]
    print(
        f"PREFLIGHT {'FAILED' if failures else 'PASSED'}: "
        f"{len([e for e in RESULTS if e[1] == 'PASS'])} PASS, "
        f"{len(failures)} FAIL, "
        f"{len([e for e in RESULTS if e[1] == 'INFO'])} INFO",
        flush=True,
    )
    for check, _status, detail in failures:
        print(f"  FAILED: {check} — {detail}", flush=True)
    print("  ZERO LLM generation performed by this script.", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
