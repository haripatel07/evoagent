"""Offline tests for the E16 llama3_2 recovery audit (no provider calls).

Two layers of coverage:

1. **Real attempt-1 evidence** — the preserved artifacts under
   ``results/final/e16_crossmodel/llama3_2/`` are loaded read-only and
   cross-checked against the §25 sheet: 51/3/54 accounting, the three
   documented missing cache keys, the offline replay audit, the safety
   plan, and the selection-invariance requirement. Zero provider calls.

2. **Synthetic end-to-end** — a temp copy of the real attempt-1
   (cache paths retargeted to the copy) is driven through
   ``run_e16_recovery`` with a scripted client. The positive case
   recovers the three missing evaluations with responses that score 0
   (the same score the failed calls contributed to attempt 1), so the
   trajectory is provably unchanged and the arm completes as
   ``COMPLETED_VIA_RECOVERY``. The negative case recovers them with
   responses that score 1.0, which changes selection, so the
   selection-invariance audit refuses and only
   ``recovery_failure.json`` is written. Attempt-1 artifacts stay
   byte-identical in both cases.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    B3BatchError,
    arm_guardrails,
    get_arm,
    load_t6_tasks,
)
from evoagent.experiments.e16_crossmodel import (
    E16_ARMS,
    E16_OUTPUT_ROOT,
    e16_arm,
    e16_run_paths,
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
    selection_invariance_audit,
)
from evoagent.experiments.runner_support import validate_execution_stats
from evoagent.llm.cache import cache_key
from evoagent.llm.client import LLMClient, LLMError
from evoagent.llm.config import LLMExecutionConfig, LLMSettings

ROOT = Path(__file__).resolve().parents[2]
ARM = e16_arm(E16_RECOVERY_ARM_ID)
REAL_ARM_DIR = ROOT / ARM.output_dir

# Documented in docs/authorization.md §24.8/§25.1 — attempt-1 evidence
# must never change.
REAL_FAILURE_MD5 = "a8e000e2e0f8af9f5eff740ae2351dfc"
REAL_CONFIG_MD5 = "2c4abb7bf56a9861fd246b1094109c23"
REAL_CACHE_MD5 = "83bd693f7ea75db2f365e740ed285ca0"
REAL_QWEN_RESULT_MD5 = "9c2bcba333e9013704506518d73e334e"

REAL_MISSING_KEYS = [
    # generation 0, agent_001, struct_001
    "ebe2dbe05159d2031c720ba06807e3268a6cbc8c302ee93645eca431423938ca",
    # generation 1, agent_002, struct_001
    "bd08574d6d3f644103ef4c5bf995d52e75ae8cac9d16431f332851ced2f4e62d",
    # generation 2, agent_004, struct_001
    "c160df9752d399baa75c5d084dc53bd11658aa6709148f7273082e776718b301",
]

# Attempt 1 used LLMSettings.from_env defaults; default_max_tokens=512
# is a cache-key component and must match exactly or every lookup misses.
ATTEMPT1_SETTINGS = LLMSettings(
    base_url="http://127.0.0.1:11434/v1",
    default_max_tokens=512,
)

# struct_001's expected output: scoring it 1.0 raises the recovering
# agent's fitness by 1/6, which changes selection and is guaranteed to
# break invariance.
STRUCT_001_EXPECTED = '{"name": "ada", "role": "programmer"}'

# Scores 0 for every T6 task — the same contribution the three failed
# calls made to attempt 1's recorded trajectory.
DEFAULT_OUTPUT = "def solution():\n    return 0\n"


class ScriptedClient(LLMClient):
    """Deterministic offline client keyed by the exact cache key."""

    def __init__(
        self,
        *,
        default_output: str = DEFAULT_OUTPUT,
        responses: dict[str, str] | None = None,
        fail_keys: set[str] | None = None,
        fail_error: Exception | None = None,
    ) -> None:
        self.default_output = default_output
        self.responses = dict(responses or {})
        self.fail_keys = set(fail_keys or ())
        # Non-retryable stand-in for the historical hard timeout: a bare
        # TimeoutError is now retried (retryable-TimeoutError fix), so a
        # permanent LLMError with a "timed out" message reproduces the
        # attempt-1 failure shape and the TIMEOUT failure category.
        self.fail_error = fail_error or LLMError(
            "timed out", retryable=False
        )
        self.raw_calls: list[str] = []

    def complete(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        key = cache_key(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        self.raw_calls.append(key)
        if key in self.fail_keys:
            raise self.fail_error
        if key in self.responses:
            return self.responses[key]
        return self.default_output


def make_executor(
    client: LLMClient,
    *,
    cache_path: Path,
    max_calls: int = 99,
) -> LLMExecutor:
    return LLMExecutor(
        client=client,
        settings=ATTEMPT1_SETTINGS,
        execution=LLMExecutionConfig(
            max_calls=max_calls,
            max_retries=2,
            retry_delay_seconds=0.0,
            use_cache=True,
            cache_path=str(cache_path),
            timeout_seconds=60.0,
        ),
        sleep_fn=lambda _seconds: None,
    )


def recovery_authorization(**overrides) -> dict:
    payload = {
        "granted": True,
        "confirmation_string": E16_RECOVERY_CONFIRMATION,
        "user_confirmation_received": E16_RECOVERY_CONFIRMATION,
        "sheet": RECOVERY_SHEET,
    }
    payload.update(overrides)
    return payload


def _attempt1_paths(root: Path) -> b2.RunPaths:
    return b2.RunPaths.build(
        (root / ARM.output_dir).resolve(), ARM.cache_name or "x"
    )


def _copy_attempt1(tmp: Path) -> Path:
    """Copy the real llama3_2 attempt-1 into a temp run layout.

    config.json and failure.json record the absolute cache path of the
    real directory; both are retargeted to the copy so the loader's
    cache-path cross-check still holds. Snapshots below are taken after
    this adjustment.
    """

    src = REAL_ARM_DIR
    dst = tmp / ARM.output_dir
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dst)
    paths = _attempt1_paths(tmp)
    config = json.loads(paths.config_path.read_text(encoding="utf-8"))
    config["llm_guardrails"]["cache_path"] = str(paths.cache_path)
    paths.config_path.write_text(json.dumps(config), encoding="utf-8")
    failure = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    failure["cache_path"] = str(paths.cache_path)
    paths.failure_path.write_text(json.dumps(failure), encoding="utf-8")
    return tmp


def _load_failure(paths: b2.RunPaths) -> dict:
    return json.loads(paths.failure_path.read_text(encoding="utf-8"))


# --- Real attempt-1 evidence (read-only, zero provider calls) -----------------


def test_real_attempt1_artifacts_are_pinned_and_unchanged():
    assert hashlib.md5(
        (REAL_ARM_DIR / "failure.json").read_bytes()
    ).hexdigest() == REAL_FAILURE_MD5
    assert hashlib.md5(
        (REAL_ARM_DIR / "config.json").read_bytes()
    ).hexdigest() == REAL_CONFIG_MD5
    assert hashlib.md5(
        (REAL_ARM_DIR / "llama3_2_cache.json").read_bytes()
    ).hexdigest() == REAL_CACHE_MD5
    qwen = ROOT / "results/final/e16_crossmodel/qwen1_5b/result.json"
    assert hashlib.md5(qwen.read_bytes()).hexdigest() == REAL_QWEN_RESULT_MD5
    assert not (REAL_ARM_DIR / "result.json").exists()
    assert not (REAL_ARM_DIR / RECOVERY_FAILURE_NAME).exists()


def test_real_attempt1_evidence_cross_checks():
    evidence = load_e16_recovery_evidence(ROOT)
    assert evidence.prior.successful_calls == 51
    assert evidence.prior.failed_calls == 3
    assert evidence.failure_payload["llm_execution"]["retries"] == 0
    assert evidence.prior.budget_used_calls == 54
    assert evidence.prior.budget_max_calls == 99
    assert evidence.prior.budget_used_calls == (
        evidence.prior.successful_calls + evidence.prior.failed_calls
    )
    assert len(evidence.cache_entries) == evidence.prior.successful_calls
    assert not evidence.paths.result_path.exists()
    assert evidence.arm.model == "llama3.2:latest"
    stats = evidence.failure_payload["llm_execution"]
    assert stats["cache_hits"] == 43
    assert stats["cache_misses"] == 54
    events = stats["failure_events"]
    assert len(events) == 3
    for event in events:
        assert event["error_class"] == "TimeoutError"
        assert event["message"] == "timed out"
        assert event["retryable"] is False
        assert event["attempt"] == 1
    assert evidence.failure_payload["phase"] == "validation"
    assert evidence.failure_payload["result_written"] is False
    assert evidence.failure_payload["partial"]["generations_completed"] == 4


def test_real_offline_replay_pins_three_misses_and_reproduces_history():
    evidence = load_e16_recovery_evidence(ROOT)
    audit = offline_replay_audit(evidence, settings=ATTEMPT1_SETTINGS)
    assert audit.progression_exact_match is True
    assert audit.engine_lookups == audit.expected_engine_lookups == 96
    assert audit.engine_hits == 93
    assert len(audit.misses) == 3
    assert audit.probe_cached is True
    assert audit.probe_equals_first_engine_key is True
    assert [m.cache_key for m in audit.misses] == REAL_MISSING_KEYS
    assert [m.generation for m in audit.misses] == [0, 1, 2]
    assert [m.agent_id for m in audit.misses] == [
        "agent_001",
        "agent_002",
        "agent_004",
    ]
    assert all(m.task_id == "struct_001" for m in audit.misses)

    plan = check_recovery_safety(evidence, audit)
    assert plan.missing_evaluations == 3
    assert plan.planned_new_calls == 3
    assert plan.planned_maximum_calls == 5
    assert plan.budget_remaining_before == 45
    assert plan.expected_budget_used_after == 57
    assert plan.generations_with_misses == [0, 1, 2]
    assert plan.misses_in_final_generation == 0


def test_real_seeding_charges_prior_usage_without_resetting():
    evidence = load_e16_recovery_evidence(ROOT)
    audit = offline_replay_audit(evidence, settings=ATTEMPT1_SETTINGS)
    plan = check_recovery_safety(evidence, audit)
    executor = make_executor(
        ScriptedClient(), cache_path=evidence.paths.cache_path
    )
    block = seed_recovery_executor(executor, evidence, plan)
    stats = executor.execution_stats()
    assert stats["budget_used_calls"] == 54
    assert stats["budget_remaining"] == 45
    assert stats["successful_calls"] == 51
    assert stats["failed_calls"] == 0
    assert stats["budget_max_calls"] == 99
    assert stats.get("prior_usage_seeded") is True
    assert stats.get("recovery_run_successful_calls") == 0
    assert block["prior_budget_used"] == 54
    assert block["prior_failed_calls"] == 3
    # seeding twice after usage is refused
    with pytest.raises(RuntimeError, match="before any provider call"):
        executor.seed_prior_usage(
            prior_successful_calls=1,
            prior_failed_calls=0,
            prior_budget_used=1,
        )


def test_real_evidence_loader_refuses_a_completed_arm():
    """Post-recovery (or any arm holding result.json) has nothing to recover."""
    # The completed qwen arm directory is not a recovery target.
    with pytest.raises(RecoveryRefused):
        load_e16_recovery_evidence(
            ROOT / "results/final/e16_crossmodel"
        )


def test_validate_execution_stats_is_not_weakened():
    with pytest.raises(RuntimeError, match="failed provider calls"):
        validate_execution_stats(
            {"failed_calls": 1, "budget_exhausted": False}
        )
    with pytest.raises(RuntimeError, match="budget was exhausted"):
        validate_execution_stats(
            {
                "failed_calls": 0,
                "budget_exhausted": True,
                "budget_used_calls": 3,
                "budget_max_calls": 3,
            }
        )
    with pytest.raises(RecoveryRefused, match="failed provider calls"):
        validate_execution_stats(
            {"failed_calls": 1, "budget_exhausted": False},
            error_type=RecoveryRefused,
        )


# --- Synthetic end-to-end (temp copies; real artifacts untouched) -------------


def test_recovery_end_to_end_writes_completed_via_recovery(tmp_path: Path):
    root = _copy_attempt1(tmp_path)
    paths = _attempt1_paths(root)
    evidence = load_e16_recovery_evidence(root)
    audit = offline_replay_audit(evidence, settings=ATTEMPT1_SETTINGS)
    miss_keys = [m.cache_key for m in audit.misses]
    assert miss_keys == REAL_MISSING_KEYS
    cache_before = json.loads(paths.cache_path.read_text(encoding="utf-8"))
    failure_md5 = hashlib.md5(
        paths.failure_path.read_bytes()
    ).hexdigest()
    config_md5 = hashlib.md5(paths.config_path.read_bytes()).hexdigest()

    # Recover with responses that score 0 — identical to the failed
    # calls' contribution — so selection cannot change.
    client = ScriptedClient()
    executor = make_executor(client, cache_path=paths.cache_path)
    report = run_e16_recovery(
        root=root,
        executor=executor,
        authorization=recovery_authorization(),
    )

    assert report["status"] == RECOVERY_STATUS
    stats = report["llm_execution"]
    assert stats["recovery_run_successful_calls"] == 3
    assert stats["failed_calls"] == 0
    assert stats["cache_misses"] == 3
    assert stats["cache_hits"] == 1  # the preserved probe
    assert stats["successful_calls"] == 54
    assert stats["budget_used_calls"] == 57
    assert stats["budget_used_calls"] <= 99
    assert stats["historical_failed_calls"] == 3
    assert stats["prior_usage_seeded"] is True

    # raw provider work: exactly the three missing evaluations
    assert client.raw_calls == REAL_MISSING_KEYS

    # preserved attempt-1 artifacts byte-identical
    assert hashlib.md5(
        paths.failure_path.read_bytes()
    ).hexdigest() == failure_md5
    assert hashlib.md5(
        paths.config_path.read_bytes()
    ).hexdigest() == config_md5
    cache_after = json.loads(paths.cache_path.read_text(encoding="utf-8"))
    for key, value in cache_before.items():
        assert cache_after[key] == value
    assert set(cache_after) - set(cache_before) == set(REAL_MISSING_KEYS)

    # honest finalization
    result = json.loads(paths.result_path.read_text(encoding="utf-8"))
    assert result["status"] == RECOVERY_STATUS
    assert result["recovery"]["attempt_1"]["preserved_unchanged"] is True
    assert result["recovery"]["recovery_run"]["failed_calls"] == 0
    assert not (paths.output_dir / RECOVERY_FAILURE_NAME).exists()
    state = json.loads(paths.state_path.read_text(encoding="utf-8"))
    assert state["phase"] == "completed"

    # combined accounting: history never hidden, ceiling never exceeded
    combined = report["llm_execution_combined"]
    assert combined["failed_calls"] == 3
    assert combined["this_run_failed_calls"] == 0
    assert combined["budget_used_calls"] == 57
    assert combined["budget_used_calls"] <= 99
    assert combined["successful_calls"] + combined["failed_calls"] == (
        combined["budget_used_calls"]
    )
    assert combined["recovery_run_successful_calls"] == 3

    # selection-invariance audit recorded on the result
    invariance = report["recovery"]["selection_invariance"]
    assert invariance["invariant"] is True
    assert invariance["population_fingerprints_equal"] is True
    assert invariance["best_agent_ids_equal"] is True
    assert invariance["diversities_equal"] is True


def test_recovery_refuses_without_granted_authorization(tmp_path: Path):
    root = _copy_attempt1(tmp_path)
    paths = _attempt1_paths(root)
    client = ScriptedClient()
    executor = make_executor(client, cache_path=paths.cache_path)
    before = {p.name for p in paths.output_dir.iterdir()}
    with pytest.raises(RecoveryRefused, match="granted"):
        run_e16_recovery(
            root=root,
            executor=executor,
            authorization=recovery_authorization(granted=False),
        )
    assert client.raw_calls == []
    assert {p.name for p in paths.output_dir.iterdir()} == before


def test_recovery_refuses_wrong_confirmation_string(tmp_path: Path):
    root = _copy_attempt1(tmp_path)
    paths = _attempt1_paths(root)
    executor = make_executor(
        ScriptedClient(), cache_path=paths.cache_path
    )
    with pytest.raises(RecoveryRefused, match="confirmation"):
        run_e16_recovery(
            root=root,
            executor=executor,
            authorization=recovery_authorization(
                confirmation_string="not the string",
                user_confirmation_received="not the string",
            ),
        )


def test_recovery_refuses_when_selection_invariance_breaks(tmp_path: Path):
    """Correcting the misses with score-1.0 responses changes selection.

    Every missed evaluation is struct_001; scoring it 1.0 raises the
    recovering agent's fitness by 1/6, which flips elites/tournaments,
    so the corrected replay diverges from attempt 1's recorded
    trajectory. The recovery is refused and only recovery_failure.json
    is written — attempt 1 is never marked COMPLETED.
    """
    root = _copy_attempt1(tmp_path)
    paths = _attempt1_paths(root)
    evidence = load_e16_recovery_evidence(root)
    audit = offline_replay_audit(evidence, settings=ATTEMPT1_SETTINGS)
    miss_keys = [m.cache_key for m in audit.misses]
    cache_before = json.loads(paths.cache_path.read_text(encoding="utf-8"))
    failure_md5 = hashlib.md5(
        paths.failure_path.read_bytes()
    ).hexdigest()

    client = ScriptedClient(
        responses={key: STRUCT_001_EXPECTED for key in miss_keys}
    )
    executor = make_executor(client, cache_path=paths.cache_path)
    with pytest.raises(RecoveryRefused, match="Selection invariance failed"):
        run_e16_recovery(
            root=root,
            executor=executor,
            authorization=recovery_authorization(),
        )

    # the three provider calls did happen, then the audit refused
    assert client.raw_calls == miss_keys
    assert not paths.result_path.exists()
    recovery_failure = paths.output_dir / RECOVERY_FAILURE_NAME
    assert recovery_failure.exists()
    payload = json.loads(recovery_failure.read_text(encoding="utf-8"))
    assert payload["status"] == "RECOVERY_INCOMPLETE_NOT_COMPLETED"
    assert payload["result_written"] is False
    assert payload["recovery_failure_record"] is True
    assert payload["prior_attempt"]["llm_execution"]["failed_calls"] == 3
    assert hashlib.md5(
        paths.failure_path.read_bytes()
    ).hexdigest() == failure_md5
    cache_after = json.loads(paths.cache_path.read_text(encoding="utf-8"))
    for key, value in cache_before.items():
        assert cache_after[key] == value
    assert set(cache_after) - set(cache_before) == set(miss_keys)
    state = json.loads(paths.state_path.read_text(encoding="utf-8"))
    assert state["phase"] == "failed"
    assert state["recovery_failure"] is True


def test_recovery_refuses_when_the_replay_breaks_on_a_corrupted_cache(
    tmp_path: Path,
):
    root = _copy_attempt1(tmp_path)
    paths = _attempt1_paths(root)
    failure = _load_failure(paths)
    failure["partial"]["fitness_progression"][0]["average_fitness"] = 0.5
    paths.failure_path.write_text(
        json.dumps(failure), encoding="utf-8"
    )
    client = ScriptedClient()
    executor = make_executor(client, cache_path=paths.cache_path)
    with pytest.raises(RecoveryRefused, match="did not reproduce"):
        run_e16_recovery(
            root=root,
            executor=executor,
            authorization=recovery_authorization(),
        )
    assert client.raw_calls == []
    assert not paths.result_path.exists()
    assert not (paths.output_dir / RECOVERY_FAILURE_NAME).exists()


def test_recovery_refuses_when_an_existing_result_blocks_the_run(
    tmp_path: Path,
):
    root = _copy_attempt1(tmp_path)
    paths = _attempt1_paths(root)
    paths.result_path.write_text("{}", encoding="utf-8")
    client = ScriptedClient()
    executor = make_executor(client, cache_path=paths.cache_path)
    with pytest.raises(RecoveryRefused, match="nothing to recover"):
        run_e16_recovery(
            root=root,
            executor=executor,
            authorization=recovery_authorization(),
        )
    assert client.raw_calls == []


def test_recovery_refuses_a_terminal_recovery_failure(tmp_path: Path):
    root = _copy_attempt1(tmp_path)
    paths = _attempt1_paths(root)
    (paths.output_dir / RECOVERY_FAILURE_NAME).write_text(
        "{}", encoding="utf-8"
    )
    client = ScriptedClient()
    executor = make_executor(client, cache_path=paths.cache_path)
    with pytest.raises(RecoveryRefused, match="terminal"):
        run_e16_recovery(
            root=root,
            executor=executor,
            authorization=recovery_authorization(),
        )
    assert client.raw_calls == []


def test_failed_phase_a_writes_recovery_failure_not_failure(tmp_path: Path):
    root = _copy_attempt1(tmp_path)
    paths = _attempt1_paths(root)
    evidence = load_e16_recovery_evidence(root)
    audit = offline_replay_audit(evidence, settings=ATTEMPT1_SETTINGS)
    miss_keys = [m.cache_key for m in audit.misses]
    client = ScriptedClient(fail_keys={miss_keys[1]})
    executor = make_executor(client, cache_path=paths.cache_path)
    with pytest.raises(RecoveryRefused, match="failed recovery"):
        run_e16_recovery(
            root=root,
            executor=executor,
            authorization=recovery_authorization(),
        )
    assert not paths.result_path.exists()
    recovery_failure = paths.output_dir / RECOVERY_FAILURE_NAME
    assert recovery_failure.exists()
    payload = json.loads(recovery_failure.read_text(encoding="utf-8"))
    assert payload["result_written"] is False
    assert payload["prior_attempt"]["llm_execution"]["failed_calls"] == 3


# --- Confirmation string, driver gates ----------------------------------------


def test_confirmed_string_is_documented_and_gates_are_closed() -> None:
    docs = (ROOT / "docs" / "authorization.md").read_text(encoding="utf-8")
    assert E16_RECOVERY_CONFIRMATION in docs
    facts = recovery_confirmation_facts()
    assert facts["length"] == 3574
    assert facts["sha256"] == (
        "61756730e1adab05512914facdda195f051fc6584df2e62f6db09ff89649faeb"
    )
    assert str(facts["length"]) in docs
    assert facts["sha256"] in docs
    assert "## 25." in docs
    assert "NEVER BEEN TYPED" in docs
    assert "selection invariance" in docs
    assert RECOVERY_STATUS in docs
    # §24 is recorded as spent/partial
    assert "§24 SPENT" in docs or "SPENT — EXECUTED PARTIALLY" in docs
    # the three documented keys appear in the sheet
    for key in REAL_MISSING_KEYS:
        assert key in docs

    spec = importlib.util.spec_from_file_location(
        "run_e16_llama3_recovery_test",
        ROOT / "scripts" / "run_e16_llama3_recovery.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.E16_RECOVERY_AUTHORIZATION_GRANTED is False
    assert module.E16_RECOVERY_USER_CONFIRMATION_RECEIVED == ""
    assert module.E16_RECOVERY_CONFIRMATION == E16_RECOVERY_CONFIRMATION
    assert module.ATTEMPT1_DEFAULT_MAX_TOKENS == 512
    assert module.main() == 1  # gate closed: refused, nothing written


def test_recovery_driver_refuses_under_a_test_harness(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    spec = importlib.util.spec_from_file_location(
        "run_e16_llama3_recovery_harness_test",
        ROOT / "scripts" / "run_e16_llama3_recovery.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.E16_RECOVERY_AUTHORIZATION_GRANTED = True
    module.E16_RECOVERY_USER_CONFIRMATION_RECEIVED = (
        E16_RECOVERY_CONFIRMATION
    )

    calls: list[dict] = []

    def _record(**kwargs):
        calls.append(kwargs)
        raise AssertionError("must never reach execution")

    monkeypatch.setattr(module, "run_e16_recovery", _record)
    # PYTEST_CURRENT_TEST is set by pytest itself during this test.
    assert module.main() == 3
    assert calls == []
    captured = capsys.readouterr()
    assert "PYTEST_CURRENT_TEST is set" in captured.out


def test_recovery_driver_confirmation_mismatch_fails_closed() -> None:
    spec = importlib.util.spec_from_file_location(
        "run_e16_llama3_recovery_mismatch_test",
        ROOT / "scripts" / "run_e16_llama3_recovery.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.E16_RECOVERY_AUTHORIZATION_GRANTED = True
    module.E16_RECOVERY_USER_CONFIRMATION_RECEIVED = "continue"
    with pytest.raises(SystemExit, match="confirmation mismatch"):
        module.main()


# --- Arm sheet + preservation of the wider batch ------------------------------


def test_recovery_arm_sheet_and_preservation() -> None:
    assert ARM.arm_id == "llama3_2"
    assert ARM.model == "llama3.2:latest"
    assert ARM.spec.population == 4
    assert ARM.spec.generations == 4
    assert ARM.spec.seed == 42
    guardrails = arm_guardrails(ARM.spec, str(REAL_ARM_DIR / ARM.cache_name))
    assert guardrails.max_calls == 99
    assert guardrails.use_cache is True

    # both E16 arm directories still exist under the batch root
    assert (ROOT / E16_OUTPUT_ROOT).exists()
    assert (ROOT / E16_OUTPUT_ROOT / "qwen1_5b" / "result.json").exists()
    assert (ROOT / E16_OUTPUT_ROOT / "llama3_2" / "failure.json").exists()
    assert not (ROOT / E16_OUTPUT_ROOT / "llama3_2" / "result.json").exists()
    # the completed arm is never touched by these tests
    qwen = ROOT / E16_OUTPUT_ROOT / "qwen1_5b" / "result.json"
    assert hashlib.md5(qwen.read_bytes()).hexdigest() == REAL_QWEN_RESULT_MD5

    # the two arms never share a cache file
    caches = {e16_run_paths(ROOT, arm).cache_path for arm in E16_ARMS}
    assert len(caches) == 2
