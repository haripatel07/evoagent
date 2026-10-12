"""Offline tests for the e11_pop_6 recovery audit (no provider calls).

Fixture attempt-1 artifacts are produced by running the real
``run_b3_arm`` library path against a scripted client in a temporary
directory: one all-success pass to learn the raw-call sequence, then one
pass that raises a bare ``TimeoutError`` at the second-to-last call
(inside the final generation), which reproduces the real attempt-1
shape — completed generations, validation rejection, ``failure.json``,
no ``result.json``. The attempt-1 builder runs with ``max_retries=0``
so the injected timeout fails hard exactly as it did historically
(timeouts were then non-retryable; the retryable-TimeoutError fix means
a configured retry allowance would now retry them). Everything runs
offline; no Ollama call is made.
"""

from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    B3BatchError,
    arm_guardrails,
    arm_sheet,
    get_arm,
    load_t6_tasks,
    run_b3_arm,
)
from evoagent.experiments.e11_pop6_recovery import (
    E11_POP6_ARM_ID,
    E11_POP6_RECOVERY_CONFIRMATION,
    RECOVERY_FAILURE_NAME,
    RECOVERY_STATUS,
    RecoveryRefused,
    audit_answers,
    check_recovery_safety,
    load_e11_pop6_evidence,
    offline_replay_audit,
    run_e11_pop6_recovery,
    seed_recovery_executor,
)
from evoagent.experiments.runner_support import validate_execution_stats
from evoagent.llm.cache import cache_key
from evoagent.llm.client import LLMClient, LLMError
from evoagent.llm.config import LLMExecutionConfig, LLMSettings

ROOT = Path(__file__).resolve().parents[2]
ARM = get_arm(E11_POP6_ARM_ID)

# Documented in docs/authorization.md §15.1 — attempt-1 evidence must
# never change.
REAL_FAILURE_MD5 = "47a466aa7bad3cb3d554bb42058e8b69"
REAL_CONFIG_MD5 = "8d22bc1b096a61735e8a84c5c6580e10"
REAL_CACHE_MD5 = "07ec616b1f138696a3889bb412a804b4"
REAL_MISSING_KEY = (
    "222e492bd3292bbe359eb9c84219b8d23ce1a06b37944b45efe48d186777de75"
)

DEFAULT_OUTPUT = "def solution():\n    return 0\n"
RECOVERED_OUTPUT = "def solution():\n    return 42\n"


class ScriptedClient(LLMClient):
    """Deterministic offline client keyed by the exact cache key."""

    def __init__(
        self,
        *,
        default_output: str = DEFAULT_OUTPUT,
        responses: dict[str, str] | None = None,
        fail_at: int | None = None,
        fail_keys: set[str] | None = None,
        fail_error: Exception | None = None,
    ) -> None:
        self.default_output = default_output
        self.responses = dict(responses or {})
        self.fail_at = fail_at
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
        if self.fail_at is not None and len(self.raw_calls) == self.fail_at:
            raise self.fail_error
        if key in self.fail_keys:
            raise self.fail_error
        if key in self.responses:
            return self.responses[key]
        return self.default_output


def make_executor(
    client: LLMClient,
    *,
    max_calls: int,
    cache_path: Path,
    default_max_tokens: int = 64,
    max_retries: int = 2,
) -> LLMExecutor:
    return LLMExecutor(
        client=client,
        settings=LLMSettings(
            base_url="http://127.0.0.1:11434/v1",
            default_max_tokens=default_max_tokens,
        ),
        execution=LLMExecutionConfig(
            max_calls=max_calls,
            max_retries=max_retries,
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
        "confirmation_string": E11_POP6_RECOVERY_CONFIRMATION,
        "user_confirmation_received": E11_POP6_RECOVERY_CONFIRMATION,
        "sheet": "docs/authorization.md §15",
    }
    payload.update(overrides)
    return payload


@dataclass
class Attempt1Fixture:
    root: Path
    failed_key: str
    ordered_raw_keys: list[str]
    responses: dict[str, str]
    phase1_progression: list[dict]
    prior_successful: int
    prior_failed: int
    prior_used: int
    cache_before: dict[str, str]
    failure_md5: str
    config_md5: str
    paths: b2.RunPaths = field(init=False)

    def __post_init__(self) -> None:
        self.paths = b2.RunPaths.build(
            self.root / ARM.output_dir, ARM.cache_name or "x"
        )


def _attempt1_paths(root: Path) -> b2.RunPaths:
    return b2.RunPaths.build(root / ARM.output_dir, ARM.cache_name or "x")


def _run_attempt1(root: Path, client: ScriptedClient) -> dict:
    paths = _attempt1_paths(root)
    executor = make_executor(
        client, max_calls=arm_guardrails(ARM, str(paths.cache_path)).max_calls,
        cache_path=paths.cache_path,
        # Historical equivalence: attempt-1's timeouts were effectively
        # non-retryable, so the fixture builder must not retry them.
        max_retries=0,
    )
    return run_b3_arm(
        paths=paths,
        arm=ARM,
        executor=executor,
        tasks=load_t6_tasks(),
        sheet=arm_sheet(ARM),
        authorization={"granted": True, "batch": "fixture"},
        root=root,
    )


def build_attempt1(tmp_path: Path) -> Attempt1Fixture:
    # Pass 1: all-success recording run (throwaway directory).
    probe_dir = tmp_path / "_pass1"
    recorder = ScriptedClient()
    report = _run_attempt1(probe_dir, recorder)
    assert report["status"] == "COMPLETED"
    ordered_keys = list(recorder.raw_calls)
    assert len(ordered_keys) >= 4, "not enough raw calls recorded"
    responses = dict(recorder.responses)
    phase1_progression = list(report["fitness_progression"])
    shutil.rmtree(probe_dir)

    # Pass 2: fail at the second-to-last raw call (inside the final
    # generation). Trajectory is identical up to that call.
    fail_at = len(ordered_keys) - 1
    failing = ScriptedClient(
        fail_at=fail_at,
        fail_error=TimeoutError("timed out"),
    )
    with pytest.raises(B3BatchError, match="failed provider calls"):
        _run_attempt1(tmp_path, failing)

    paths = _attempt1_paths(tmp_path)
    assert paths.failure_path.exists()
    assert not paths.result_path.exists()
    failure = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    stats = failure["llm_execution"]
    failed_key = ordered_keys[fail_at - 1]
    cache = json.loads(paths.cache_path.read_text(encoding="utf-8"))
    assert stats["failed_calls"] == 1
    assert stats["successful_calls"] == len(ordered_keys) - 1
    assert stats["budget_used_calls"] == len(ordered_keys)
    assert failed_key not in cache, "the failed key must not be cached"

    return Attempt1Fixture(
        root=tmp_path,
        failed_key=failed_key,
        ordered_raw_keys=ordered_keys,
        responses=responses,
        phase1_progression=phase1_progression,
        prior_successful=stats["successful_calls"],
        prior_failed=stats["failed_calls"],
        prior_used=stats["budget_used_calls"],
        cache_before=cache,
        failure_md5=hashlib.md5(paths.failure_path.read_bytes()).hexdigest(),
        config_md5=hashlib.md5(paths.config_path.read_bytes()).hexdigest(),
    )


@pytest.fixture(scope="module")
def attempt1(tmp_path_factory: pytest.TempPathFactory) -> Attempt1Fixture:
    return build_attempt1(tmp_path_factory.mktemp("e11_attempt1"))


def copy_fixture(attempt1: Attempt1Fixture, tmp_path: Path) -> Attempt1Fixture:
    shutil.copytree(attempt1.root, tmp_path / "run")
    root = tmp_path / "run"
    paths = _attempt1_paths(root)
    # config.json records the absolute cache path of the directory the
    # fixture was built in; retarget it to the copied directory so the
    # loader's cache-path cross-check still holds. Snapshots below are
    # taken after this adjustment.
    config = json.loads(paths.config_path.read_text(encoding="utf-8"))
    config["llm_guardrails"]["cache_path"] = str(paths.cache_path)
    paths.config_path.write_text(
        json.dumps(config, indent=2), encoding="utf-8"
    )
    failure = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    cache = json.loads(paths.cache_path.read_text(encoding="utf-8"))
    stats = failure["llm_execution"]
    return Attempt1Fixture(
        root=root,
        failed_key=attempt1.failed_key,
        ordered_raw_keys=list(attempt1.ordered_raw_keys),
        responses=dict(attempt1.responses),
        phase1_progression=list(attempt1.phase1_progression),
        prior_successful=stats["successful_calls"],
        prior_failed=stats["failed_calls"],
        prior_used=stats["budget_used_calls"],
        cache_before=cache,
        failure_md5=hashlib.md5(paths.failure_path.read_bytes()).hexdigest(),
        config_md5=hashlib.md5(paths.config_path.read_bytes()).hexdigest(),
    )


def test_attempt1_fixture_is_honest(attempt1: Attempt1Fixture) -> None:
    evidence = load_e11_pop6_evidence(attempt1.root)
    assert evidence.prior.successful_calls == attempt1.prior_successful
    assert evidence.prior.failed_calls == 1
    assert evidence.prior.budget_used_calls == attempt1.prior_used
    assert evidence.prior.budget_max_calls == 111
    assert evidence.prior.budget_used_calls == (
        evidence.prior.successful_calls + evidence.prior.failed_calls
    )
    assert len(evidence.cache_entries) == evidence.prior.successful_calls
    assert not evidence.paths.result_path.exists()
    stats = evidence.failure_payload["llm_execution"]
    assert stats["failure_events"][0]["error_class"] == "TimeoutError"
    assert stats["retries"] == 0
    assert evidence.failure_payload["phase"] == "validation"
    assert evidence.failure_payload["partial"]["generations_completed"] == 3


def test_replay_of_fixture_pins_the_failed_final_generation(
    attempt1: Attempt1Fixture,
) -> None:
    evidence = load_e11_pop6_evidence(attempt1.root)
    settings = LLMSettings(
        base_url="http://127.0.0.1:11434/v1", default_max_tokens=64
    )
    audit = offline_replay_audit(evidence, settings=settings)
    assert audit.progression_exact_match is True
    assert audit.engine_lookups == audit.expected_engine_lookups == 108
    assert audit.engine_hits == 107
    assert len(audit.misses) == 1
    miss = audit.misses[0]
    assert miss.generation == ARM.generations - 1
    assert miss.cache_key == attempt1.failed_key
    assert audit.probe_cached is True
    assert audit.probe_equals_first_engine_key is True

    plan = check_recovery_safety(evidence, audit)
    assert plan.missing_evaluations == 1
    assert plan.planned_new_calls == 3
    assert plan.budget_remaining_before == 111 - attempt1.prior_used
    assert plan.expected_budget_used_after == attempt1.prior_used + 1


def test_recovery_end_to_end_writes_completed_via_recovery(
    attempt1: Attempt1Fixture, tmp_path: Path
) -> None:
    fixture = copy_fixture(attempt1, tmp_path)
    client = ScriptedClient(responses={fixture.failed_key: RECOVERED_OUTPUT})
    executor = make_executor(
        client,
        max_calls=111,
        cache_path=fixture.paths.cache_path,
    )
    report = run_e11_pop6_recovery(
        root=fixture.root,
        executor=executor,
        authorization=recovery_authorization(),
    )

    assert report["status"] == RECOVERY_STATUS
    stats = report["llm_execution"]
    assert stats["recovery_run_successful_calls"] == 1
    assert stats["failed_calls"] == 0
    assert stats["cache_misses"] == 1
    assert stats["cache_hits"] == 108  # 107 engine + probe
    assert stats["successful_calls"] == fixture.prior_successful + 1
    assert stats["budget_used_calls"] == fixture.prior_used + 1
    assert stats["budget_used_calls"] <= 111
    assert stats["historical_failed_calls"] == 1
    assert stats["prior_usage_seeded"] is True

    # raw provider work: exactly the missing evaluation
    assert client.raw_calls == [fixture.failed_key]

    # preserved artifacts
    assert hashlib.md5(
        fixture.paths.failure_path.read_bytes()
    ).hexdigest() == fixture.failure_md5
    assert hashlib.md5(
        fixture.paths.config_path.read_bytes()
    ).hexdigest() == fixture.config_md5
    cache_after = json.loads(fixture.paths.cache_path.read_text("utf-8"))
    for key, value in fixture.cache_before.items():
        assert cache_after[key] == value
    assert set(cache_after) - set(fixture.cache_before) == {
        fixture.failed_key
    }

    # honest finalization
    result = json.loads(fixture.paths.result_path.read_text("utf-8"))
    assert result["status"] == RECOVERY_STATUS
    assert result["recovery"]["attempt_1"]["preserved_unchanged"] is True
    assert result["recovery"]["recovery_run"]["failed_calls"] == 0
    state = json.loads(fixture.paths.state_path.read_text("utf-8"))
    assert state["phase"] == "completed"

    # combined accounting: history never hidden, ceiling never exceeded
    combined = report["llm_execution_combined"]
    assert combined["failed_calls"] == 1
    assert combined["this_run_failed_calls"] == 0
    assert combined["budget_used_calls"] == fixture.prior_used + 1
    assert combined["budget_used_calls"] <= 111
    assert combined["successful_calls"] + combined["failed_calls"] == (
        combined["budget_used_calls"]
    )

    # cache-served generations replayed bit-exactly; only the final
    # generation's scores may change
    historical = _load_failure(fixture)["partial"]["fitness_progression"]
    comparable = [
        {key: entry[key] for key in (
            "generation", "best_fitness", "average_fitness", "diversity"
        )}
        for entry in report["fitness_progression"]
    ]
    assert comparable[:2] == historical[:2]
    assert comparable[-1]["generation"] == historical[-1]["generation"]
    assert report["diversity"][-1]["diversity"] == historical[-1]["diversity"]


def _load_failure(fixture: Attempt1Fixture) -> dict:
    return json.loads(fixture.paths.failure_path.read_text("utf-8"))


def test_recovery_refuses_without_granted_authorization(
    attempt1: Attempt1Fixture, tmp_path: Path
) -> None:
    fixture = copy_fixture(attempt1, tmp_path)
    client = ScriptedClient()
    executor = make_executor(client, max_calls=111,
                             cache_path=fixture.paths.cache_path)
    before = {p.name for p in fixture.paths.output_dir.iterdir()}
    with pytest.raises(RecoveryRefused, match="granted"):
        run_e11_pop6_recovery(
            root=fixture.root,
            executor=executor,
            authorization=recovery_authorization(granted=False),
        )
    assert client.raw_calls == []
    assert {p.name for p in fixture.paths.output_dir.iterdir()} == before


def test_recovery_refuses_wrong_confirmation_string(
    attempt1: Attempt1Fixture, tmp_path: Path
) -> None:
    fixture = copy_fixture(attempt1, tmp_path)
    executor = make_executor(
        ScriptedClient(), max_calls=111,
        cache_path=fixture.paths.cache_path,
    )
    with pytest.raises(RecoveryRefused, match="confirmation_string"):
        run_e11_pop6_recovery(
            root=fixture.root,
            executor=executor,
            authorization=recovery_authorization(
                confirmation_string="not the string",
                user_confirmation_received="not the string",
            ),
        )


def test_recovery_refuses_when_replay_does_not_match_history(
    attempt1: Attempt1Fixture, tmp_path: Path
) -> None:
    fixture = copy_fixture(attempt1, tmp_path)
    failure = _load_failure(fixture)
    failure["partial"]["fitness_progression"][0]["average_fitness"] = 0.5
    fixture.paths.failure_path.write_text(
        json.dumps(failure), encoding="utf-8"
    )
    client = ScriptedClient()
    executor = make_executor(client, max_calls=111,
                             cache_path=fixture.paths.cache_path)
    with pytest.raises(RecoveryRefused, match="did not reproduce"):
        run_e11_pop6_recovery(
            root=fixture.root,
            executor=executor,
            authorization=recovery_authorization(),
        )
    assert client.raw_calls == []
    assert not fixture.paths.result_path.exists()
    assert not (fixture.paths.output_dir / RECOVERY_FAILURE_NAME).exists()


def test_recovery_refuses_when_the_miss_is_not_in_the_final_generation(
    attempt1: Attempt1Fixture,
) -> None:
    """A miss outside the final generation breaks exact accounting."""
    from evoagent.experiments.e11_pop6_recovery import ReplayMiss

    evidence = load_e11_pop6_evidence(attempt1.root)
    settings = LLMSettings(
        base_url="http://127.0.0.1:11434/v1", default_max_tokens=64
    )
    audit = offline_replay_audit(evidence, settings=settings)
    assert audit.misses[0].generation == ARM.generations - 1

    earlier = audit.model_copy(
        update={
            "misses": [
                ReplayMiss(
                    generation=0,
                    agent_id=audit.misses[0].agent_id,
                    task_id=audit.misses[0].task_id,
                    cache_key=audit.misses[0].cache_key,
                )
            ]
        }
    )
    with pytest.raises(RecoveryRefused, match="final generation"):
        check_recovery_safety(evidence, earlier)


def test_recovery_refuses_when_more_than_one_evaluation_is_missing(
    attempt1: Attempt1Fixture, tmp_path: Path
) -> None:
    fixture = copy_fixture(attempt1, tmp_path)
    evidence = load_e11_pop6_evidence(fixture.root)
    settings = LLMSettings(
        base_url="http://127.0.0.1:11434/v1", default_max_tokens=64
    )
    audit = offline_replay_audit(evidence, settings=settings)
    # Swap one in-trajectory key out of the cache (entry count unchanged,
    # so the loader's arithmetic still holds) -> two missing evaluations.
    removable = sorted(set(fixture.cache_before) - {audit.probe_key})[0]
    cache = json.loads(fixture.paths.cache_path.read_text("utf-8"))
    del cache[removable]
    cache["0" * 64] = "orphan entry: same count, different key"
    fixture.paths.cache_path.write_text(json.dumps(cache), encoding="utf-8")

    evidence = load_e11_pop6_evidence(fixture.root)
    audit = offline_replay_audit(evidence, settings=settings)
    assert len(audit.misses) == 2
    with pytest.raises(RecoveryRefused, match="exactly one missing"):
        check_recovery_safety(evidence, audit)


def test_recovery_refuses_when_planned_calls_exceed_remaining_budget(
    attempt1: Attempt1Fixture, tmp_path: Path
) -> None:
    fixture = copy_fixture(attempt1, tmp_path)
    evidence = load_e11_pop6_evidence(fixture.root)
    settings = LLMSettings(
        base_url="http://127.0.0.1:11434/v1", default_max_tokens=64
    )
    audit = offline_replay_audit(evidence, settings=settings)

    maxed = dataclasses.replace(
        evidence.prior,
        successful_calls=109,
        budget_used_calls=110,
        cache_entries=109,
    )
    tightened = dataclasses.replace(evidence, prior=maxed)
    with pytest.raises(RecoveryRefused, match="exceed remaining budget"):
        check_recovery_safety(tightened, audit)


def test_seed_recovery_executor_charges_prior_without_resetting(
    attempt1: Attempt1Fixture, tmp_path: Path
) -> None:
    fixture = copy_fixture(attempt1, tmp_path)
    evidence = load_e11_pop6_evidence(fixture.root)
    settings = LLMSettings(
        base_url="http://127.0.0.1:11434/v1", default_max_tokens=64
    )
    audit = offline_replay_audit(evidence, settings=settings)
    plan = check_recovery_safety(evidence, audit)

    executor = make_executor(
        ScriptedClient(), max_calls=111,
        cache_path=fixture.paths.cache_path,
    )
    block = seed_recovery_executor(executor, evidence, plan)
    stats = executor.execution_stats()
    assert stats["budget_used_calls"] == attempt1.prior_used
    assert stats["budget_remaining"] == 111 - attempt1.prior_used
    assert stats["successful_calls"] == attempt1.prior_successful
    assert stats["failed_calls"] == 0
    assert stats["historical_failed_calls"] == 1
    assert block["historical_failure_file"] == "failure.json"

    # seeding twice (after usage) is refused
    with pytest.raises(RuntimeError, match="before any provider call"):
        executor.seed_prior_usage(
            prior_successful_calls=1,
            prior_failed_calls=0,
            prior_budget_used=1,
        )

    # a larger-than-ceiling prior is refused: budget is never extended
    with pytest.raises(ValueError, match="exceeds"):
        make_executor(
            ScriptedClient(), max_calls=111,
            cache_path=fixture.paths.cache_path,
        ).seed_prior_usage(
            prior_successful_calls=111,
            prior_failed_calls=1,
            prior_budget_used=112,
        )

    # wrong executor ceiling is refused before seeding
    other = make_executor(
        ScriptedClient(), max_calls=75,
        cache_path=fixture.paths.cache_path,
    )
    with pytest.raises(RecoveryRefused, match="ceiling"):
        seed_recovery_executor(other, evidence, plan)


def test_failed_recovery_writes_recovery_failure_not_failure(
    attempt1: Attempt1Fixture, tmp_path: Path
) -> None:
    fixture = copy_fixture(attempt1, tmp_path)
    client = ScriptedClient(fail_keys={fixture.failed_key})
    executor = make_executor(client, max_calls=111,
                             cache_path=fixture.paths.cache_path)
    with pytest.raises(RecoveryRefused, match="failed provider calls"):
        run_e11_pop6_recovery(
            root=fixture.root,
            executor=executor,
            authorization=recovery_authorization(),
        )

    assert not fixture.paths.result_path.exists()
    assert hashlib.md5(
        fixture.paths.failure_path.read_bytes()
    ).hexdigest() == fixture.failure_md5
    assert hashlib.md5(
        fixture.paths.config_path.read_bytes()
    ).hexdigest() == fixture.config_md5
    cache_after = json.loads(fixture.paths.cache_path.read_text("utf-8"))
    assert cache_after == fixture.cache_before

    recovery_failure = fixture.paths.output_dir / RECOVERY_FAILURE_NAME
    assert recovery_failure.exists()
    payload = json.loads(recovery_failure.read_text("utf-8"))
    assert payload["status"] == "RECOVERY_INCOMPLETE_NOT_COMPLETED"
    assert payload["result_written"] is False
    assert payload["recovery_failure_record"] is True
    assert payload["prior_attempt"] == _load_failure(fixture)
    state = json.loads(fixture.paths.state_path.read_text("utf-8"))
    assert state["phase"] == "failed"
    assert state["recovery_failure"] is True


def test_validate_execution_stats_is_not_weakened() -> None:
    with pytest.raises(RuntimeError, match="failed provider calls"):
        validate_execution_stats({"failed_calls": 1, "budget_exhausted": False})
    with pytest.raises(RuntimeError, match="budget was exhausted"):
        validate_execution_stats(
            {"failed_calls": 0, "budget_exhausted": True,
             "budget_used_calls": 3, "budget_max_calls": 3}
        )
    with pytest.raises(RecoveryRefused, match="failed provider calls"):
        validate_execution_stats(
            {"failed_calls": 1, "budget_exhausted": False},
            error_type=RecoveryRefused,
        )


def test_confirmed_string_is_documented_and_gates_are_closed() -> None:
    docs = (ROOT / "docs" / "authorization.md").read_text(encoding="utf-8")
    assert E11_POP6_RECOVERY_CONFIRMATION in docs
    assert len(E11_POP6_RECOVERY_CONFIRMATION) > 1000
    assert "## 15. e11_pop_6 recovery" in docs
    # §15 records the authorized execution and its STOP boundary
    assert (
        "EXECUTED 2026-09-28: COMPLETED_VIA_RECOVERY" in docs
    )
    assert "15.5 Execution record" in docs
    assert REAL_MISSING_KEY in E11_POP6_RECOVERY_CONFIRMATION

    spec = importlib.util.spec_from_file_location(
        "run_e11_pop6_recovery_test",
        ROOT / "scripts" / "run_e11_pop6_recovery.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.E11_RECOVERY_AUTHORIZATION_GRANTED is False
    assert module.E11_RECOVERY_USER_CONFIRMATION_RECEIVED == ""
    assert module.E11_POP6_RECOVERY_CONFIRMATION == (
        E11_POP6_RECOVERY_CONFIRMATION
    )
    assert module.main() == 1  # gate closed: refused, nothing written


def test_recovery_driver_refuses_under_a_test_harness(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    spec = importlib.util.spec_from_file_location(
        "run_e11_pop6_recovery_harness_test",
        ROOT / "scripts" / "run_e11_pop6_recovery.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.E11_RECOVERY_AUTHORIZATION_GRANTED = True
    module.E11_RECOVERY_USER_CONFIRMATION_RECEIVED = (
        E11_POP6_RECOVERY_CONFIRMATION
    )

    calls: list[dict] = []

    def _record(**kwargs):
        calls.append(kwargs)
        raise AssertionError("must never reach execution")

    monkeypatch.setattr(module, "run_e11_pop6_recovery", _record)
    # PYTEST_CURRENT_TEST is set by pytest itself during this test.
    assert module.main() == 3
    assert calls == []
    captured = capsys.readouterr()
    assert "PYTEST_CURRENT_TEST is set" in captured.out


def test_recovery_driver_confirmation_mismatch_fails_closed() -> None:
    spec = importlib.util.spec_from_file_location(
        "run_e11_pop6_recovery_mismatch_test",
        ROOT / "scripts" / "run_e11_pop6_recovery.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.E11_RECOVERY_AUTHORIZATION_GRANTED = True
    module.E11_RECOVERY_USER_CONFIRMATION_RECEIVED = "continue"
    with pytest.raises(SystemExit, match="confirmation mismatch"):
        module.main()


def test_real_attempt1_evidence_is_unchanged_and_labelled() -> None:
    """Attempt-1 artifacts stay byte-identical after the §15 recovery.

    The recovered arm now holds result.json too, so the fail-closed
    evidence loader must refuse (nothing to recover, results never
    overwritten) while failure.json/config.json keep their attempt-1
    md5 baseline and the cache grows by exactly the one recovered key.
    """
    paths = b2.RunPaths.build(
        ROOT / get_arm("e11_pop_6").output_dir,
        get_arm("e11_pop_6").cache_name or "x",
    )

    # attempt-1 artifacts byte-identical to the pre-recovery baseline
    assert hashlib.md5(paths.failure_path.read_bytes()).hexdigest() == (
        REAL_FAILURE_MD5
    )
    assert hashlib.md5(paths.config_path.read_bytes()).hexdigest() == (
        REAL_CONFIG_MD5
    )

    # the evidence loader refuses post-recovery: results never overwrite
    with pytest.raises(RecoveryRefused, match="nothing to recover"):
        load_e11_pop6_evidence(ROOT)

    # attempt-1 accounting preserved verbatim inside failure.json
    failure = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    stats = failure["llm_execution"]
    assert stats["successful_calls"] == 71
    assert stats["failed_calls"] == 1
    assert stats["budget_used_calls"] == 72
    assert stats["budget_max_calls"] == 111
    assert stats["retries"] == 0
    assert failure["status"] == "INCOMPLETE_NOT_COMPLETED"
    assert failure["result_written"] is False
    event = stats["failure_events"][0]
    assert event["error_class"] == "TimeoutError"
    assert event["message"] == "timed out"
    assert event["attempt"] == 1
    assert event["timestamp"] == "2026-09-28T07:00:40.470156+00:00"

    # cache: additive only — 71 preserved entries + the recovered key
    cache = json.loads(paths.cache_path.read_text(encoding="utf-8"))
    assert len(cache) == 72
    assert REAL_MISSING_KEY in cache

    # recovered result: exact authorized accounting
    result = json.loads(paths.result_path.read_text(encoding="utf-8"))
    assert result["status"] == "COMPLETED_VIA_RECOVERY"
    combined = result["llm_execution_combined"]
    assert combined["successful_calls"] == 72
    assert combined["failed_calls"] == 1
    assert combined["historical_failed_calls"] == 1
    assert combined["this_run_failed_calls"] == 0
    assert combined["budget_used_calls"] == 73
    assert combined["budget_max_calls"] == 111
    assert combined["recovery_run_successful_calls"] == 1
    assert result["llm_execution"]["cache_hits"] == 108
    assert result["llm_execution"]["cache_misses"] == 1

    # gen0/gen1 replayed bit-exactly; gen2 aggregates match attempt-1
    keys = ("generation", "best_fitness", "average_fitness", "diversity")
    replayed = [
        {key: entry[key] for key in keys}
        for entry in result["fitness_progression"]
    ]
    historical = failure["partial"]["fitness_progression"]
    assert replayed == historical

    # provenance labels remain documented on file (frozen by §15.1/§15.2)
    docs = (ROOT / "docs" / "authorization.md").read_text(encoding="utf-8")
    assert REAL_MISSING_KEY in docs
    assert "PROVEN, read-only from disk" in docs
    assert "Offline replay audit (zero provider calls)" in docs
    assert "sha256" in docs  # confirmation hash recorded in §15
