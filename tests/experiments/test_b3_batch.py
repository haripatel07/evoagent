"""Offline (no LLM) tests for batch B3: experiments E5–E11.

Covers the arm inventory (runnable / reused / blocked), guardrail and
expected-call arithmetic recomputed from source, the combined ceiling,
configuration validation, path and cache isolation, the closed driver
gate, the reuse control-fingerprint contract, the crash-safety contract
(config before execution, honest failure records, never COMPLETED when
incomplete, no overwrites), the E6 LLM-guided budget split, and the
protected-artifact manifest.

Nothing here contacts a provider: every run uses a stub LLMClient.
"""

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments import b3_batch as b3
from evoagent.experiments.b3_batch import (
    ALL_ARMS,
    B3A_CONFIRMATION,
    B3A_CONTINGENCY_MAX_CALLS,
    B3A_EXCLUDED_ARM_IDS,
    B3A_GROUP_A_ARM_IDS,
    B3A_GROUP_B_ARM_IDS,
    B3A_GROUP_B_FRESH_MAX_CALLS,
    B3A_MAX_CALLS,
    B3A_EXPECTED_CALLS,
    B3_CONFIRMATION,
    B3_EXPECTED_CALLS,
    B3BatchError,
    B3ArmNotExecutable,
    COMBINED_B3_MAX_CALLS,
    EXECUTABLE_ARMS,
    PROTECTED_ARTIFACTS,
    REUSED_ARMS,
    T6_TASK_IDS,
    arm_experiment_config,
    arm_guardrails,
    arm_group,
    arm_sheet,
    assert_b3_isolation,
    batch_ceiling,
    b3a_ceiling,
    control_fingerprint,
    expected_provider_calls,
    get_arm,
    load_t6_tasks,
    reuse_source_result_path,
    reuse_status,
    run_b3_arm,
    validate_all_arms,
    validate_reuse_artifact,
)
from evoagent.experiments.runner import ExperimentRunner
from evoagent.experiments.runner_support import build_llm_guardrails
from evoagent.llm.client import LLMClient
from evoagent.llm.config import LLMExecutionConfig, LLMSettings

ROOT = Path(__file__).resolve().parents[2]
MODEL = "qwen2.5:1.5b"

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
    """Returns a genome JSON for mutation prompts, plain text otherwise.

    Every mutation response is a *distinct* genome (as a real stochastic
    model produces), so mutated offspring miss the cache exactly as they
    would in a live run instead of collapsing onto one cache key.
    """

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
            raise RuntimeError("simulated provider outage")
        return "42"


def make_executor(client, guardrails: LLMExecutionConfig) -> LLMExecutor:
    return LLMExecutor(
        client=client,
        settings=LLMSettings(
            base_url="http://localhost:11434/v1",
            default_max_tokens=64,
        ),
        execution=guardrails,
        sleep_fn=lambda _seconds: None,
    )


def paths_for(root: Path, arm) -> b2.RunPaths:
    return b2.RunPaths.build(root / arm.output_dir, arm.cache_name)


def sheet_for(arm, paths: b2.RunPaths) -> dict:
    """The arm sheet as the runner sees it (cache path from RunPaths)."""

    sheet = arm_sheet(arm)
    sheet["cache_path"] = str(paths.cache_path)
    return sheet


def authorization() -> dict:
    return {
        "granted": True,
        "session_date": "2026-09-28T00:00:00+00:00",
        "confirmation_string": "offline-test-authorization",
    }


# ---------------------------------------------------------------------------
# Inventory and arithmetic recomputed from source
# ---------------------------------------------------------------------------


def test_arm_inventory():
    assert len(ALL_ARMS) == 16
    assert len(EXECUTABLE_ARMS) == 9
    assert len(REUSED_ARMS) == 6
    assert [arm.arm_id for arm in b3.BLOCKED_ARMS] == ["e8_arm_b"]

    experiments = {arm.experiment for arm in ALL_ARMS}
    assert experiments == {"E5", "E6", "E7", "E8", "E9", "E10", "E11"}


def test_guardrails_recomputed_from_source():
    expected = {
        "e5_arm_a": 75,
        "e5_arm_b": 75,
        "e6_llm_guided": 85,
        "e7_arm_b": 75,
        "e9_rate_0_4": 75,
        "e10_elite_0": 75,
        "e10_elite_2": 75,
        "e11_pop_2": 39,
        "e11_pop_6": 111,
    }
    for arm in EXECUTABLE_ARMS:
        guardrails = arm_guardrails(arm, arm.cache_path)
        assert guardrails.max_calls == expected[arm.arm_id], arm.arm_id
        # pop x T x G + probe 1 + headroom 2, plus guided allowance + 1
        base = arm.population * 6 * arm.generations + 1 + 2
        allowance = arm.guided_mutation_allowance
        extra = 1 if allowance else 0
        assert guardrails.max_calls == base + allowance + extra
        assert guardrails.max_retries == 2
        assert guardrails.use_cache is True
        assert guardrails.timeout_seconds == 60.0
        assert guardrails.cache_path == arm.cache_path


def test_non_guided_guardrails_share_the_e1_builder():
    for arm in EXECUTABLE_ARMS:
        if arm.guided_mutation_allowance:
            continue
        guardrails = arm_guardrails(arm, arm.cache_path)
        reference = build_llm_guardrails(
            6, arm.population, arm.generations, cache_path=arm.cache_path
        )
        assert guardrails.model_dump() == reference.model_dump()


def test_e6_guardrail_includes_guided_allowance():
    arm = get_arm("e6_llm_guided")
    guardrails = arm_guardrails(arm, arm.cache_path)
    # 4 x 6 x 3 + probe 1 + headroom 3 + 9 guided-mutation calls
    assert guardrails.max_calls == 72 + 1 + 3 + 9 == 85
    # the engine mutates after every generation, including the last
    assert arm.guided_mutation_allowance == 3 * (4 - 1) == 9


def test_expected_provider_calls():
    expected = {
        "e5_arm_a": 24,
        "e5_arm_b": 60,
        "e6_llm_guided": 69,
        "e7_arm_b": 60,
        "e9_rate_0_4": 60,
        "e10_elite_0": 72,
        "e10_elite_2": 48,
        "e11_pop_2": 24,
        "e11_pop_6": 96,
    }
    for arm in EXECUTABLE_ARMS:
        assert expected_provider_calls(arm) == expected[arm.arm_id], arm.arm_id
        evaluations = arm.population * 6
        immutable = (
            arm.mutation_strategy == "independent" and arm.mutation_rate == 0.0
        )
        if not immutable:
            evaluations += (
                (arm.generations - 1)
                * (arm.population - arm.elite_count)
                * 6
            )
        assert expected_provider_calls(arm) == (
            evaluations + arm.guided_mutation_allowance
        )
    # genomes that never change are served from cache after generation 0
    assert expected_provider_calls(get_arm("e5_arm_a")) == 4 * 6 == 24


def test_combined_ceiling_is_the_sum_of_arm_ceilings():
    assert COMBINED_B3_MAX_CALLS == 685
    assert B3_EXPECTED_CALLS == 513
    assert COMBINED_B3_MAX_CALLS == sum(
        arm_guardrails(arm, arm.cache_path).max_calls
        for arm in EXECUTABLE_ARMS
    )
    assert B3_EXPECTED_CALLS == sum(
        expected_provider_calls(arm) for arm in EXECUTABLE_ARMS
    )
    ceiling = batch_ceiling()
    assert ceiling["combined_max_calls"] == COMBINED_B3_MAX_CALLS
    assert ceiling["executable_arms"] == 9
    assert ceiling["reused_arms"] == 6
    assert ceiling["blocked_arms"] == 1
    assert ceiling["contingency_max_calls_if_reuse_fails"] == 1060
    assert ceiling["cloud_fallback"] == "FORBIDDEN"
    assert ceiling["paid_fallback"] == "FORBIDDEN"


# ---------------------------------------------------------------------------
# Configuration validation
# ---------------------------------------------------------------------------


def test_every_runnable_arm_config_validates():
    configs = validate_all_arms()

    assert len(configs) == 15  # 9 executable + 6 reuse arms

    for arm_id, config in configs.items():
        arm = get_arm(arm_id)
        assert config.population_size == arm.population
        assert config.generations == arm.generations
        assert config.seed == arm.seed
        assert config.elite_count == arm.elite_count
        assert config.mutation_rate == arm.mutation_rate
        assert config.mutation_strategy == arm.mutation_strategy
        assert config.crossover_enabled is arm.crossover
        assert config.record_diversity is arm.record_diversity
        assert config.record_lineage is arm.record_lineage
        assert arm.diversity_preservation is False
        assert config.task_ids == list(T6_TASK_IDS)
        assert config.executor_name == "llm"
        assert config.model == MODEL
        assert config.llm.max_calls == arm_guardrails(
            arm, arm.cache_path or "unused.json"
        ).max_calls
        assert config.llm.use_cache is True


def test_blocked_arm_fails_closed():
    arm = get_arm("e8_arm_b")

    assert arm.diversity_preservation is True
    assert arm.diversity_threshold == 0.5
    assert arm.immigrant_rate == 0.25
    assert arm.output_dir == ""
    assert arm.cache_name is None
    # The mechanism exists now, but it has never run against a provider:
    # the arm stays blocked (no sheet) and fails closed.
    assert "IMPLEMENTED + TESTED" in (arm.blocked_reason or "")
    assert "EMPIRICALLY UNVERIFIED" in (arm.blocked_reason or "").upper()
    assert "fails closed" in (arm.blocked_reason or "").lower()

    with pytest.raises(B3ArmNotExecutable):
        arm_experiment_config(arm)

    sheet = arm_sheet(arm)
    assert sheet["maximum_calls"] == 0
    assert sheet["runs_new_provider_calls"] is False
    assert sheet["diversity_preservation"] is True
    assert "EMPIRICALLY UNVERIFIED" in sheet["blocked_reason"]
    assert "fails closed" in sheet["blocked_reason"].lower()
    assert "no authorization sheet" in sheet["blocked_reason"].lower()


def test_t6_task_set_is_exact():
    tasks = load_t6_tasks()
    assert [task.id for task in tasks] == list(T6_TASK_IDS)
    assert len(tasks) == 6 == b3.TASK_COUNT


# ---------------------------------------------------------------------------
# Sheets carry every §13 field
# ---------------------------------------------------------------------------

REQUIRED_SHEET_FIELDS = (
    "model",
    "endpoint",
    "tasks",
    "population",
    "generations",
    "seed",
    "temperature_min",
    "temperature_max",
    "mutation_strategy",
    "mutation_rate",
    "crossover",
    "diversity_recording",
    "diversity_preservation",
    "lineage_recording",
    "elite_count",
    "timeout_seconds",
    "max_retries",
    "cache",
    "cache_path",
    "output",
    "b3a_group",
    "maximum_calls",
    "cloud_fallback",
    "paid_fallback",
)


def test_every_sheet_has_the_authorization_fields():
    for arm in ALL_ARMS:
        sheet = arm_sheet(arm)
        for field in REQUIRED_SHEET_FIELDS:
            assert field in sheet, f"{arm.arm_id} missing {field}"
        assert sheet["model"] == MODEL
        assert sheet["endpoint"] == "http://localhost:11434/v1"
        assert sheet["tasks"] == list(T6_TASK_IDS)
        assert sheet["cloud_fallback"] == "FORBIDDEN"
        assert sheet["paid_fallback"] == "FORBIDDEN"


def test_reuse_sheets_authorize_zero_new_calls():
    for arm in REUSED_ARMS:
        sheet = arm_sheet(arm)
        assert sheet["maximum_calls"] == 0
        assert sheet["expected_calls"] == 0
        assert sheet["runs_new_provider_calls"] is False
        assert sheet["reuses"] == reuse_source_result_path(arm)


def test_e6_sheet_declares_the_extra_llm_guided_calls():
    sheet = arm_sheet(get_arm("e6_llm_guided"))
    guided = sheet["llm_guided_mutation"]

    assert guided["calls_included_in_execution_budget"] is True
    assert guided["mutation_allowance_calls"] == 9
    assert guided["expected_mutation_calls"] == 9
    assert guided["mutation_cache"].startswith("OFF")
    assert "same per-session B3 authorization" in guided["authorization_gate"]
    for field in (
        "llm_guided_mutation_calls",
        "llm_guided_mutation_fallbacks",
        "random_mutation_calls",
        "budget_usage",
    ):
        assert field in guided["recorded_separately"]
    assert sheet["maximum_calls"] == 85
    assert sheet["expected_calls"] == 69


def test_confirmation_string_is_documented():
    docs = (ROOT / "docs" / "authorization.md").read_text(encoding="utf-8")
    assert B3_CONFIRMATION in docs
    assert len(B3_CONFIRMATION) > 1000


# ---------------------------------------------------------------------------
# Isolation
# ---------------------------------------------------------------------------


def test_b3_isolation_passes_for_the_batch():
    assert_b3_isolation(ROOT)


def test_output_directories_match_execution_state():
    """Post-execution honesty: only Group A ran, each arm cleanly terminal.

    Every Group A output directory must hold config.json plus at least
    one terminal record — result.json and/or failure.json — never a
    half-written run with neither. Eight arms have exactly one record;
    the recovered ``e11_pop_6`` legitimately holds both (its attempt-1
    ``failure.json`` is preserved next to the recovered ``result.json``).
    Group B and E8 must have no output directory at all: they were never
    part of the executed batch.
    """
    completed, both, incomplete = [], [], []
    for arm in EXECUTABLE_ARMS:
        out = ROOT / arm.output_dir
        assert out.exists(), arm.arm_id
        names = {p.name for p in out.iterdir()}
        assert "config.json" in names, (arm.arm_id, names)
        has_result = "result.json" in names
        has_failure = "failure.json" in names
        assert has_result or has_failure, (arm.arm_id, names)
        if has_result and has_failure:
            both.append(arm.arm_id)
        elif has_result:
            completed.append(arm.arm_id)
        else:
            incomplete.append(arm.arm_id)

    # exactly e11_pop_6 holds both (preserved attempt-1 failure + the
    # §15-recovered result); no arm is missing a terminal record
    assert both == ["e11_pop_6"]
    assert incomplete == []
    assert sorted(completed + both) == sorted(B3A_GROUP_A_ARM_IDS)
    # the recovered result must be explicitly labelled
    payload = json.loads(
        (ROOT / get_arm("e11_pop_6").output_dir / "result.json").read_text()
    )
    assert payload["status"] == "COMPLETED_VIA_RECOVERY"

    for arm_id in list(B3A_GROUP_B_ARM_IDS) + list(B3A_EXCLUDED_ARM_IDS):
        arm = get_arm(arm_id)
        if arm.output_dir:
            assert not (ROOT / arm.output_dir).exists(), arm.arm_id


def test_protected_output_directory_is_refused(tmp_path):
    arm = get_arm("e5_arm_a")
    paths = b2.RunPaths.build(
        tmp_path / "results/final/e1_research_fresh", arm.cache_name
    )
    with pytest.raises(RuntimeError):
        b2.assert_isolated_paths(
            paths,
            root=tmp_path,
            protected_dirs=b3.B3_PROTECTED_OUTPUT_DIRS,
        )


def test_e1_cache_names_are_refused(tmp_path):
    for name in sorted(b2.E1_CACHE_NAMES):
        paths = b2.RunPaths.build(tmp_path / "e5_arm_a", name)
        with pytest.raises(RuntimeError):
            b2.assert_isolated_paths(
                paths,
                root=tmp_path,
                protected_dirs=b3.B3_PROTECTED_OUTPUT_DIRS,
            )


def test_cache_must_live_inside_its_own_output_directory(tmp_path):
    paths = b2.RunPaths.build(tmp_path / "e5_arm_a", "../shared_cache.json")
    with pytest.raises(RuntimeError):
        b2.assert_isolated_paths(
            paths,
            root=tmp_path,
            protected_dirs=b3.B3_PROTECTED_OUTPUT_DIRS,
        )


def test_reuse_arms_declare_no_output_or_cache():
    for arm in REUSED_ARMS + tuple(b3.BLOCKED_ARMS):
        assert arm.output_dir == ""
        assert arm.cache_name is None
        assert arm.cache_path is None
        assert arm.result_path is None


def test_cache_paths_are_unique_per_arm():
    caches = [arm.cache_path for arm in EXECUTABLE_ARMS]
    assert len(caches) == len(set(caches))
    for cache in caches:
        assert cache is not None
        assert not any(cache.endswith(f"/{name}") for name in b2.E1_CACHE_NAMES)


# ---------------------------------------------------------------------------
# Reuse contract
# ---------------------------------------------------------------------------


def test_reuse_without_a_source_artifact_is_refused(tmp_path):
    arm = get_arm("e7_arm_a")
    with pytest.raises(B3ArmNotExecutable):
        validate_reuse_artifact(arm, tmp_path)


def test_reuse_requires_an_exact_control_fingerprint(tmp_path):
    arm = get_arm("e7_arm_a")
    source_rel = reuse_source_result_path(arm)
    source_path = tmp_path / source_rel
    source_path.parent.mkdir(parents=True, exist_ok=True)

    control = get_arm(arm.reuse_of)
    payload = {
        "status": "COMPLETED",
        "control_fingerprint": control_fingerprint(control),
        "llm_execution": {"failed_calls": 0, "budget_exhausted": False},
    }
    source_path.write_text(json.dumps(payload), encoding="utf-8")

    assert validate_reuse_artifact(arm, tmp_path)["status"] == "COMPLETED"

    # A different mutation rate is a different experiment: reuse refused.
    payload["control_fingerprint"] = {
        **control_fingerprint(control),
        "mutation_rate": 0.4,
    }
    source_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(B3ArmNotExecutable):
        validate_reuse_artifact(arm, tmp_path)

    # An incomplete source is never reused.
    payload["control_fingerprint"] = control_fingerprint(control)
    payload["status"] = "INCOMPLETE"
    source_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(B3ArmNotExecutable):
        validate_reuse_artifact(arm, tmp_path)

    # A source with a failed provider call is never reused.
    payload["status"] = "COMPLETED"
    payload["llm_execution"] = {"failed_calls": 1}
    source_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(B3ArmNotExecutable):
        validate_reuse_artifact(arm, tmp_path)


def test_control_fingerprint_ignores_cache_and_output_paths():
    arm = get_arm("e5_arm_b")
    fingerprint = control_fingerprint(arm)

    assert "cache_path" not in fingerprint
    assert "output_dir" not in fingerprint
    assert "cache_name" not in fingerprint
    assert fingerprint == control_fingerprint(get_arm("e5_arm_b"))
    # ...but every scientific control field is in there.
    for field in (
        "model",
        "endpoint",
        "task_ids",
        "population",
        "generations",
        "seed",
        "mutation_strategy",
        "mutation_rate",
        "crossover",
        "record_diversity",
        "diversity_preservation",
        "record_lineage",
        "elite_count",
        "max_calls",
    ):
        assert field in fingerprint


# ---------------------------------------------------------------------------
# Crash-safe runner (stub executor, zero network)
# ---------------------------------------------------------------------------


def test_runner_persists_a_validated_result(tmp_path):
    arm = get_arm("e5_arm_a")
    paths = paths_for(tmp_path, arm)
    guardrails = arm_guardrails(arm, str(paths.cache_path))
    executor = make_executor(StubLLMClient(), guardrails)

    report = run_b3_arm(
        paths=paths,
        arm=arm,
        executor=executor,
        tasks=load_t6_tasks(),
        sheet=sheet_for(arm, paths),
        authorization=authorization(),
        root=tmp_path,
    )

    assert report["status"] == "COMPLETED"
    assert paths.result_path.exists()
    assert not paths.failure_path.exists()

    payload = json.loads(paths.result_path.read_text(encoding="utf-8"))
    assert payload["batch"] == "B3"
    assert payload["arm_id"] == "e5_arm_a"
    assert payload["control_fingerprint"] == control_fingerprint(arm)
    assert len(payload["fitness_progression"]) == 3
    assert len(payload["diversity"]) == 3
    assert payload["lineage"]["recorded"] is True
    assert payload["lineage"]["total_records"] == 4 * 3

    stats = payload["llm_execution"]
    assert stats["failed_calls"] == 0
    assert stats["budget_exhausted"] is False
    # rate 0.0: generation 0 costs pop x T (probe absorbed), and every later
    # generation re-evaluates exact copies of genomes already in the cache.
    assert stats["budget_used_calls"] == 24
    assert stats["budget_used_calls"] <= guardrails.max_calls == 75
    assert stats["cache_hits"] > 0
    assert stats["failure_events"] == []
    assert "latency" in stats and "tokens" in stats
    assert payload["llm_guided_mutation"] is None

    # config persisted before the result, and never rewritten
    config = json.loads(paths.config_path.read_text(encoding="utf-8"))
    assert config["status"] == "PREPARED_NOT_EXECUTED"
    assert config["persisted_at"] <= payload["timestamp"]
    assert config["arm"]["arm_id"] == "e5_arm_a"

    state = json.loads(paths.state_path.read_text(encoding="utf-8"))
    assert state["status"] == "COMPLETED"


def test_runner_never_overwrites_a_completed_result(tmp_path):
    arm = get_arm("e5_arm_a")
    paths = paths_for(tmp_path, arm)
    guardrails = arm_guardrails(arm, str(paths.cache_path))
    executor = make_executor(StubLLMClient(), guardrails)

    run_b3_arm(
        paths=paths,
        arm=arm,
        executor=executor,
        tasks=load_t6_tasks(),
        sheet=sheet_for(arm, paths),
        authorization=authorization(),
        root=tmp_path,
    )
    before = paths.result_path.read_bytes()

    with pytest.raises(FileExistsError):
        run_b3_arm(
            paths=paths,
            arm=arm,
            executor=make_executor(StubLLMClient(), guardrails),
            tasks=load_t6_tasks(),
            sheet=sheet_for(arm, paths),
            authorization=authorization(),
            root=tmp_path,
        )

    assert paths.result_path.read_bytes() == before


def test_runner_records_an_honest_failure(tmp_path):
    arm = get_arm("e5_arm_a")
    paths = paths_for(tmp_path, arm)
    guardrails = arm_guardrails(arm, str(paths.cache_path))
    executor = make_executor(FailingLLMClient(succeed_for=5), guardrails)

    with pytest.raises(B3BatchError):
        run_b3_arm(
            paths=paths,
            arm=arm,
            executor=executor,
            tasks=load_t6_tasks(),
            sheet=sheet_for(arm, paths),
            authorization=authorization(),
            root=tmp_path,
        )

    assert not paths.result_path.exists()
    failure = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    assert failure["status"] == "INCOMPLETE_NOT_COMPLETED"
    assert failure["result_written"] is False
    assert failure["phase"] == "validation"
    stats = failure["llm_execution"]
    assert stats["failed_calls"] > 0
    assert stats["budget_used_calls"] == (
        stats["successful_calls"] + stats["failed_calls"]
    )
    assert failure["partial"]["generations_completed"] == 3

    config = json.loads(paths.config_path.read_text(encoding="utf-8"))
    assert config["status"] == "PREPARED_NOT_EXECUTED"

    state = json.loads(paths.state_path.read_text(encoding="utf-8"))
    assert state["status"] == "IN_PROGRESS"
    assert state["phase"] == "failed"


def test_runner_refuses_non_executable_arms(tmp_path):
    for arm_id in ("e7_arm_a", "e8_arm_b"):
        arm = get_arm(arm_id)
        with pytest.raises(B3ArmNotExecutable):
            run_b3_arm(
                paths=b2.RunPaths.build(tmp_path / arm_id, "cache.json"),
                arm=arm,
                executor=make_executor(
                    StubLLMClient(),
                    LLMExecutionConfig(max_calls=5),
                ),
                tasks=load_t6_tasks(),
                sheet=arm_sheet(arm),
                authorization=authorization(),
                root=tmp_path,
            )


def test_runner_rejects_a_ceiling_mismatch(tmp_path):
    arm = get_arm("e5_arm_a")
    paths = paths_for(tmp_path, arm)
    sheet = sheet_for(arm, paths)
    sheet["maximum_calls"] = 1

    with pytest.raises(B3BatchError):
        run_b3_arm(
            paths=paths,
            arm=arm,
            executor=make_executor(
                StubLLMClient(),
                arm_guardrails(arm, str(paths.cache_path)),
            ),
            tasks=load_t6_tasks(),
            sheet=sheet,
            authorization=authorization(),
            root=tmp_path,
        )


def test_e6_runner_splits_the_budget_honestly(tmp_path):
    arm = get_arm("e6_llm_guided")
    paths = paths_for(tmp_path, arm)
    guardrails = arm_guardrails(arm, str(paths.cache_path))
    executor = make_executor(StubLLMClient(), guardrails)

    report = run_b3_arm(
        paths=paths,
        arm=arm,
        executor=executor,
        tasks=load_t6_tasks(),
        sheet=sheet_for(arm, paths),
        authorization=authorization(),
        root=tmp_path,
    )

    guided = report["llm_guided_mutation"]
    assert guided["llm_guided_mutation_calls"] == 9
    assert guided["llm_guided_mutation_fallbacks"] == 0
    assert guided["random_mutation_calls"] == 0
    assert guided["mutation_provider_calls"] == 9
    assert guided["mutation_failed_calls"] == 0
    assert guided["evaluation_provider_calls"] == 60
    assert guided["total_provider_calls"] == 69

    stats = report["llm_execution"]
    assert stats["budget_used_calls"] == 69 == (
        guided["evaluation_provider_calls"] + guided["mutation_provider_calls"]
    )
    assert stats["budget_used_calls"] <= guardrails.max_calls == 85
    assert stats["failed_calls"] == 0


def test_e6_runner_fails_closed_without_authorization(tmp_path):
    arm = get_arm("e6_llm_guided")
    paths = paths_for(tmp_path, arm)
    guardrails = arm_guardrails(arm, str(paths.cache_path))

    with pytest.raises(B3ArmNotExecutable):
        run_b3_arm(
            paths=paths,
            arm=arm,
            executor=make_executor(StubLLMClient(), guardrails),
            tasks=load_t6_tasks(),
            sheet=sheet_for(arm, paths),
            authorization={"granted": False},
            root=tmp_path,
        )

    assert not paths.result_path.exists()
    assert paths.failure_path.exists()


def test_reuse_arm_artifact_is_accepted_after_a_control_run(tmp_path):
    control = get_arm("e5_arm_b")
    paths = paths_for(tmp_path, control)
    guardrails = arm_guardrails(control, str(paths.cache_path))

    run_b3_arm(
        paths=paths,
        arm=control,
        executor=make_executor(StubLLMClient(), guardrails),
        tasks=load_t6_tasks(),
        sheet=sheet_for(control, paths),
        authorization=authorization(),
        root=tmp_path,
    )

    for arm_id in ("e7_arm_a", "e8_arm_a", "e9_rate_0_2",
                   "e10_elite_1", "e11_pop_4"):
        payload = validate_reuse_artifact(get_arm(arm_id), tmp_path)
        assert payload["status"] == "COMPLETED"
        assert payload["arm_id"] == "e5_arm_b"

    # E9 rate 0.0 reuses the *other* executable arm.
    rate_zero = get_arm("e9_rate_0_0")
    with pytest.raises(B3ArmNotExecutable):
        validate_reuse_artifact(rate_zero, tmp_path)


def test_engine_path_matches_the_shared_runner(tmp_path):
    """The B3 engine path must not drift from ExperimentRunner."""

    arm = get_arm("e5_arm_a")
    config = arm_experiment_config(arm, cache_path=str(tmp_path / "c.json"))
    tasks = load_benchmark(config.benchmark_path)
    by_id = {task.id: task for task in tasks}
    selected = [by_id[task_id] for task_id in config.task_ids]

    reference = ExperimentRunner(config, executor=MockExecutor()).run()

    population = b3.PopulationFactory(
        seed=config.seed,
        model=config.model,
        temperature_min=config.temperature_min,
        temperature_max=config.temperature_max,
        fixed_genes=config.frozen_genes,
    ).create(size=config.population_size)
    engine = b3._build_engine(
        arm,
        config,
        MockExecutor(),
    )
    actual = engine.run(population, selected, config.generations)

    assert [g.best_fitness for g in actual.generations] == [
        g.best_fitness for g in reference.generations
    ]
    assert [g.average_fitness for g in actual.generations] == [
        g.average_fitness for g in reference.generations
    ]


def test_engine_reports_progress_through_the_callback():
    arm = get_arm("e11_pop_2")
    config = arm_experiment_config(arm, cache_path="unused.json")
    tasks = load_t6_tasks()

    population = b3.PopulationFactory(
        seed=config.seed,
        model=config.model,
        temperature_min=config.temperature_min,
        temperature_max=config.temperature_max,
    ).create(size=config.population_size)
    engine = b3._build_engine(arm, config, MockExecutor())

    seen: list[int] = []
    result = engine.run(
        population,
        tasks,
        config.generations,
        on_generation=lambda generation: seen.append(generation.generation),
    )

    assert seen == [0, 1, 2]
    assert len(result.generations) == 3


# ---------------------------------------------------------------------------
# Driver gate stays closed
# ---------------------------------------------------------------------------


def _load_driver():
    path = ROOT / "scripts" / "run_b3_arm.py"
    spec = importlib.util.spec_from_file_location("run_b3_arm_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_driver_gate_is_closed():
    driver = _load_driver()

    assert driver.B3A_AUTHORIZATION_GRANTED is False
    assert driver.B3A_USER_CONFIRMATION_RECEIVED == ""
    assert driver.B3A_CONFIRMATION == B3A_CONFIRMATION
    # the superseded §13 gate names must be gone, not silently still open
    assert not hasattr(driver, "B3_AUTHORIZATION_GRANTED")
    assert not hasattr(driver, "B3_USER_CONFIRMATION_RECEIVED")


def test_driver_executes_only_group_a_and_refuses_everything_else(capsys):
    driver = _load_driver()

    # Group A: gate is closed, so exit 1 and nothing is written.
    for arm_id in B3A_GROUP_A_ARM_IDS:
        assert driver.main(["--arm", arm_id]) == 1

    # Group B (missing controls) and E8 (excluded/blocked): exit 2 —
    # they are outside B3A entirely, whatever the gate says.
    for arm_id in B3A_GROUP_B_ARM_IDS:
        assert driver.main(["--arm", arm_id]) == 2
    for arm_id in B3A_EXCLUDED_ARM_IDS:
        assert driver.main(["--arm", arm_id]) == 2

    captured = capsys.readouterr()
    assert "NOT EXECUTED" in captured.out
    assert "GROUP B — NOT authorized by the B3A sheet" in captured.out
    assert "excluded from B3A" in captured.out
    assert "BLOCKED and excluded from B3A" in captured.out

    # A closed-gate refusal exits before any file write: Group B and E8
    # must still have no output directory at all, and Group A directories
    # are only the pre-existing artifacts of the authorized 2026-09-28
    # session (the refusals above added nothing to them).
    for arm_id in list(B3A_GROUP_B_ARM_IDS) + list(B3A_EXCLUDED_ARM_IDS):
        arm = get_arm(arm_id)
        if arm.output_dir:
            assert not (ROOT / arm.output_dir).exists(), arm.arm_id
    for arm_id in B3A_GROUP_A_ARM_IDS:
        names = {q.name for q in (ROOT / get_arm(arm_id).output_dir).iterdir()}
        assert names <= {
            "config.json", "state.json", "result.json", "failure.json",
            get_arm(arm_id).cache_name,
        }, (arm_id, names)


def test_driver_refuses_execution_under_a_test_harness(monkeypatch, capsys):
    """Regression: pytest must never reach arm execution (2026-09-28 incident).

    During the authorized §14 session the driver test invoked main()
    while the gate was open and started e5_arm_a. The PYTEST_CURRENT_TEST
    guard sits after the gate/confirmation checks and refuses with exit
    code 3 before any file or provider access.
    """
    driver = _load_driver()
    driver.B3A_AUTHORIZATION_GRANTED = True
    driver.B3A_USER_CONFIRMATION_RECEIVED = driver.B3A_CONFIRMATION

    executed = []

    def _forbid_execution(*args, **kwargs):
        executed.append(args)
        raise AssertionError("run_b3_arm must never be called")

    monkeypatch.setattr(driver, "run_b3_arm", _forbid_execution)
    # PYTEST_CURRENT_TEST is set by pytest for this running test.
    assert os.environ.get("PYTEST_CURRENT_TEST")

    arm_dir = ROOT / get_arm("e5_arm_b").output_dir
    before = {
        q.name: (q.stat().st_size, q.stat().st_mtime_ns)
        for q in arm_dir.iterdir()
    }
    assert driver.main(["--arm", "e5_arm_b"]) == 3
    after = {
        q.name: (q.stat().st_size, q.stat().st_mtime_ns)
        for q in arm_dir.iterdir()
    }
    assert before == after
    assert executed == []
    captured = capsys.readouterr()
    assert "PYTEST_CURRENT_TEST is set" in captured.out
    assert "NOT EXECUTED" in captured.out


def test_driver_control_flow_reaches_the_result_refusal(monkeypatch):
    """Without the harness env, the guarded path flows to the old checks."""
    driver = _load_driver()
    driver.B3A_AUTHORIZATION_GRANTED = True
    driver.B3A_USER_CONFIRMATION_RECEIVED = driver.B3A_CONFIRMATION
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)

    # e5_arm_a already has a result.json: the pre-existing
    # refuse_if_result_exists behavior still fires, proving the guard
    # changed nothing on the non-harness path.
    with pytest.raises(FileExistsError):
        driver.main(["--arm", "e5_arm_a"])


# ---------------------------------------------------------------------------
# Protected artifacts
# ---------------------------------------------------------------------------


def test_protected_artifacts_are_unchanged():
    assert len(PROTECTED_ARTIFACTS) >= 24

    for relative, expected in PROTECTED_ARTIFACTS.items():
        path = ROOT / relative
        assert path.exists(), f"missing protected artifact: {relative}"
        actual = hashlib.md5(path.read_bytes()).hexdigest()
        assert actual == expected, f"protected artifact changed: {relative}"


# ---------------------------------------------------------------------------
# B3A split — execution-safety correction
# ---------------------------------------------------------------------------


def test_b3a_partition_is_exhaustive_and_disjoint():
    groups = {arm.arm_id: arm_group(arm) for arm in ALL_ARMS}

    assert sorted(groups.values()) == sorted(
        ["A"] * 9 + ["B"] * 5 + ["excluded"] * 2
    )
    assert set(B3A_GROUP_A_ARM_IDS) | set(B3A_GROUP_B_ARM_IDS) | set(
        B3A_EXCLUDED_ARM_IDS
    ) == {arm.arm_id for arm in ALL_ARMS}
    assert not (
        set(B3A_GROUP_A_ARM_IDS)
        & set(B3A_GROUP_B_ARM_IDS)
        & set(B3A_EXCLUDED_ARM_IDS)
    )

    # Group A is exactly the executable arms: no reuse arm, no blocked arm.
    assert set(B3A_GROUP_A_ARM_IDS) == {arm.arm_id for arm in EXECUTABLE_ARMS}
    assert set(B3A_GROUP_B_ARM_IDS) <= {arm.arm_id for arm in REUSED_ARMS}
    assert set(B3A_EXCLUDED_ARM_IDS) == {"e8_arm_a", "e8_arm_b"}

    # E8 is out of the batch entirely: both of its arms.
    assert groups["e8_arm_a"] == groups["e8_arm_b"] == "excluded"


def test_b3a_ceiling_is_the_worst_case_of_authorized_work():
    group_a_max = sum(
        arm_guardrails(arm, arm.cache_path or "unused.json").max_calls
        for arm in EXECUTABLE_ARMS
    )
    group_b_max = sum(
        arm_guardrails(arm, arm.cache_path or "unused.json").max_calls
        for arm in REUSED_ARMS
        if arm_group(arm) == "B"
    )

    assert B3A_MAX_CALLS == 685 == group_a_max
    assert B3A_EXPECTED_CALLS == 513 == sum(
        expected_provider_calls(arm) for arm in EXECUTABLE_ARMS
    )
    assert B3A_GROUP_B_FRESH_MAX_CALLS == 375 == group_b_max
    assert B3A_CONTINGENCY_MAX_CALLS == 1060 == B3A_MAX_CALLS + group_b_max

    ceiling = b3a_ceiling()
    # The authorized ceiling must cover everything B3A can do, and nothing
    # else may be folded into it.
    assert ceiling["worst_case_of_authorized_work"] == B3A_MAX_CALLS
    assert ceiling["max_calls"] == B3A_MAX_CALLS
    assert ceiling["group_b_fresh_max_calls_not_authorized"] == 375
    assert ceiling["cumulative_if_group_b_ran_fresh_not_authorized"] == 1060
    assert ceiling["group_a_arm_ids"] == list(B3A_GROUP_A_ARM_IDS)
    assert ceiling["group_b_arm_ids"] == list(B3A_GROUP_B_ARM_IDS)
    assert ceiling["excluded_arm_ids"] == list(B3A_EXCLUDED_ARM_IDS)
    assert ceiling["cloud_fallback"] == "FORBIDDEN"
    assert ceiling["paid_fallback"] == "FORBIDDEN"
    assert "BLOCKED" in ceiling["e8"]
    assert "OFF-vs-OFF" in ceiling["e8"]
    assert "engineering prerequisite" in ceiling["e8"]
    # §13 (unsplit) is retained but explicitly superseded by §14.
    assert batch_ceiling()["superseded_by"].startswith("§14")


def test_reuse_controls_are_now_completed_and_reusable():
    """Post-execution: the E5 controls completed inside B3A, so all six
    reuse arms now classify REUSABLE — and Group B still stays outside
    the B3A ceiling (reuse readiness is not authorization)."""

    verdicts = {}
    for arm in REUSED_ARMS:
        entry = reuse_status(arm, ROOT)
        verdicts[arm.arm_id] = entry["status"]
        assert entry["status"] == "REUSABLE", arm.arm_id
        assert entry["source"] == reuse_source_result_path(arm)
        assert entry["control_fingerprint"] == control_fingerprint(
            get_arm(arm.reuse_of)
        )
        # the same verdict the runtime contract reaches: payload returned
        payload = validate_reuse_artifact(arm, ROOT)
        assert payload["status"] == "COMPLETED"
        assert payload["batch"] == "B3"

    assert verdicts == {
        "e7_arm_a": "REUSABLE",
        "e8_arm_a": "REUSABLE",
        "e9_rate_0_0": "REUSABLE",
        "e9_rate_0_2": "REUSABLE",
        "e10_elite_1": "REUSABLE",
        "e11_pop_4": "REUSABLE",
    }
    # reuse readiness never moves an arm out of its group
    assert all(arm_group(arm) == "B" for arm in REUSED_ARMS
               if arm.arm_id != "e8_arm_a")
    assert arm_group(get_arm("e8_arm_a")) == "excluded"


def test_batch_execution_stays_within_the_authorized_ceiling():
    """The authorized §14 ceiling bounds what the executed batch spent."""

    spent = 0
    for arm in EXECUTABLE_ARMS:
        result = ROOT / arm.output_dir / "result.json"
        failure = ROOT / arm.output_dir / "failure.json"
        source = result if result.exists() else failure
        if not source:
            continue
        payload = json.loads(source.read_text(encoding="utf-8"))
        stats = payload.get("llm_execution", {})
        ceiling = arm_guardrails(
            arm, arm.cache_path or "unused.json"
        ).max_calls
        assert stats["budget_used_calls"] <= ceiling, arm.arm_id
        assert stats["budget_max_calls"] == ceiling, arm.arm_id
        spent += stats["budget_used_calls"]

    assert spent == 388  # 387 attempt-1 calls + 1 authorized §15 recovery
    assert spent <= B3A_MAX_CALLS

    # completed arms must be clean (no failed calls); the recovered arm
    # carries its one historical failure openly and never claims a plain
    # COMPLETED status
    for arm in EXECUTABLE_ARMS:
        result = ROOT / arm.output_dir / "result.json"
        failure = ROOT / arm.output_dir / "failure.json"
        if result.exists():
            payload = json.loads(result.read_text(encoding="utf-8"))
            assert payload["status"] in (
                "COMPLETED", "COMPLETED_VIA_RECOVERY"
            ), arm.arm_id
            assert payload["llm_execution"]["failed_calls"] == 0, arm.arm_id
            assert payload["authorization"]["batch"] == "B3A"
            assert (
                payload["authorization"]["user_confirmation_received"]
                == payload["authorization"]["confirmation_string"]
            )
            if payload["status"] == "COMPLETED_VIA_RECOVERY":
                assert arm.arm_id == "e11_pop_6"
                combined = payload["llm_execution_combined"]
                assert combined["budget_used_calls"] == 73
                assert combined["failed_calls"] == 1  # historical, attempt 1
                assert combined["this_run_failed_calls"] == 0
                assert combined["recovery_run_successful_calls"] == 1
        else:
            payload = json.loads(failure.read_text(encoding="utf-8"))
            assert payload["status"] == "INCOMPLETE_NOT_COMPLETED"
            assert payload["result_written"] is False


def test_sheets_declare_the_b3a_group():
    for arm in ALL_ARMS:
        sheet = arm_sheet(arm)
        assert sheet["b3a_group"] == arm_group(arm)
    for arm_id in B3A_GROUP_A_ARM_IDS:
        assert arm_sheet(get_arm(arm_id))["b3a_group"] == "A"
    for arm_id in B3A_GROUP_B_ARM_IDS:
        assert arm_sheet(get_arm(arm_id))["b3a_group"] == "B"
    for arm_id in B3A_EXCLUDED_ARM_IDS:
        assert arm_sheet(get_arm(arm_id))["b3a_group"] == "excluded"


def test_group_a_sheets_carry_every_execution_field():
    """Rule 5: every included arm lists its full run contract."""

    for arm_id in B3A_GROUP_A_ARM_IDS:
        sheet = arm_sheet(get_arm(arm_id))
        assert sheet["model"] == MODEL
        assert sheet["tasks"] == list(T6_TASK_IDS)
        assert sheet["population"] == get_arm(arm_id).population
        assert sheet["generations"] == 3
        assert sheet["seed"] == 42
        assert sheet["mutation_strategy"] == get_arm(arm_id).mutation_strategy
        assert sheet["crossover"] == get_arm(arm_id).crossover
        assert sheet["diversity_recording"] is True
        assert sheet["diversity_preservation"] is False
        assert sheet["lineage_recording"] is True
        assert sheet["elite_count"] == get_arm(arm_id).elite_count
        assert sheet["timeout_seconds"] == 60
        assert sheet["max_retries"] == 2
        assert sheet["cache"] is True
        assert sheet["output"].startswith("results/final/")
        assert sheet["maximum_calls"] == arm_guardrails(
            get_arm(arm_id), get_arm(arm_id).cache_path or "x"
        ).max_calls
        assert sheet["maximum_calls"] <= B3A_MAX_CALLS


def test_b3_never_reuses_e1_e2_e4_artifacts():
    """Rule 6: the only reuse targets are B3's own E5 controls."""

    protected_dirs = {d.rstrip("/") for d in b3.B3_PROTECTED_OUTPUT_DIRS}
    targets = {reuse_source_result_path(arm) for arm in REUSED_ARMS}

    assert targets == {
        "results/final/e5_mutation_arms/arm_a_rate_0_0/result.json",
        "results/final/e5_mutation_arms/arm_b_rate_0_2/result.json",
    }
    for target in targets:
        assert not any(
            target.startswith(f"{d}/") for d in protected_dirs
        ), target
        assert "/e0_" not in target and "/e1_" not in target
        assert "/e2_" not in target and "/e4_" not in target
    # the protected results themselves are never a reuse source
    for relative in b3.PROTECTED_ARTIFACTS:
        assert relative not in targets


def test_e8_is_excluded_and_stays_blocked():
    """Rule 1: E8 keeps its gap visible; no substitution of any kind."""

    off_arm = get_arm("e8_arm_a")
    on_arm = get_arm("e8_arm_b")

    assert on_arm.is_blocked and on_arm.status == "blocked"
    assert on_arm.diversity_preservation is True
    assert on_arm.diversity_threshold == 0.5
    assert on_arm.immigrant_rate == 0.25
    assert arm_group(on_arm) == "excluded"

    # the OFF arm leaves the batch with E8 — it is not a spare control
    assert arm_group(off_arm) == "excluded"
    assert off_arm.output_dir == "" and off_arm.cache_name is None

    # it can never be built or executed as an OFF-vs-OFF comparison
    with pytest.raises(B3ArmNotExecutable):
        arm_experiment_config(on_arm)
    with pytest.raises((B3ArmNotExecutable, B3BatchError)):
        arm_experiment_config(off_arm)

    # E8 remains in the research plan and in the arm inventory
    assert any(arm.experiment == "E8" for arm in ALL_ARMS)
    docs = (ROOT / "docs" / "experiment.md").read_text(encoding="utf-8")
    # E8 keeps its gap visible: blocked, unperformed, empirically
    # unverified — even though the mechanism now exists.
    assert "engineering prerequisite" in docs
    assert "EMPIRICALLY UNVERIFIED" in docs
    assert "UNPERFORMED" in docs
    assert "BLOCKED" in docs
    assert "No OFF-vs-OFF substitution" in docs
    assert "RQ-S4 / EXP-D cannot be answered by the other arms" in docs


def test_b3a_confirmation_is_documented():
    docs = (ROOT / "docs" / "authorization.md").read_text(encoding="utf-8")

    assert B3A_CONFIRMATION in docs
    assert len(B3A_CONFIRMATION) > 1000
    assert "Combined enforced B3A maximum: 685 provider calls" in (
        B3A_CONFIRMATION
    )
    assert "expected 513" in B3A_CONFIRMATION
    assert "Group B is NOT authorized by this sheet" in B3A_CONFIRMATION
    assert "E8 is excluded entirely and stays BLOCKED" in B3A_CONFIRMATION
    assert "No E1, E2 or E4 result or cache is reused" in B3A_CONFIRMATION
    # §14 is the executable sheet; §13 is retained but superseded
    assert "## 14. Batch B3A" in docs
    assert "SUPERSEDED (2026-09-28" in docs
    # the driver must gate on the §14 string only
    driver = _load_driver()
    assert driver.B3A_CONFIRMATION == B3A_CONFIRMATION


# ---------------------------------------------------------------------------
# Case-study extension: additive benchmark_path / task_ids / llm_config
# parameters on arm_experiment_config (historical defaults unchanged)
# ---------------------------------------------------------------------------


def test_arm_config_defaults_are_historical(tmp_path):
    from evoagent.experiments.b3_batch import (
        BENCHMARK_PATH,
        T6_TASK_IDS,
        get_arm,
    )

    arm = get_arm("e5_arm_b")
    config = arm_experiment_config(
        arm, cache_path=str(tmp_path / "cache.json")
    )
    assert config.benchmark_path == BENCHMARK_PATH
    assert config.task_ids == list(T6_TASK_IDS)


def test_arm_config_accepts_alternate_benchmark_and_tasks(tmp_path):
    from evoagent.experiments.b3_batch import get_arm

    arm = get_arm("e5_arm_b")
    config = arm_experiment_config(
        arm,
        cache_path=str(tmp_path / "c.json"),
        benchmark_path="benchmarks/ifeval_train.yaml",
        task_ids=["ifeval_0", "ifeval_1"],
    )
    assert config.benchmark_path == "benchmarks/ifeval_train.yaml"
    assert config.task_ids == ["ifeval_0", "ifeval_1"]


def test_arm_config_accepts_llm_config_override(tmp_path):
    from evoagent.experiments.b3_batch import get_arm
    from evoagent.llm.config import LLMExecutionConfig

    arm = get_arm("e5_arm_b")
    override = LLMExecutionConfig(
        max_calls=200,
        max_retries=1,
        retry_delay_seconds=1.0,
        use_cache=True,
        cache_path=str(tmp_path / "c.json"),
    )
    config = arm_experiment_config(
        arm, cache_path=str(tmp_path / "c.json"), llm_config=override
    )
    assert config.llm.max_calls == 200
    assert config.llm.max_retries == 1


def test_arm_config_llm_default_still_recomputed(tmp_path):
    from evoagent.experiments.b3_batch import arm_guardrails, get_arm

    arm = get_arm("e5_arm_b")
    path = str(tmp_path / "c.json")
    config = arm_experiment_config(arm, cache_path=path)
    expected = arm_guardrails(arm, path)
    assert config.llm.max_calls == expected.max_calls
    assert config.llm.timeout_seconds == expected.timeout_seconds
