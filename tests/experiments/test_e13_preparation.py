"""E13 robustness preparation tests — offline only (no provider, no network).

Covers the prepared experiment defined by
``src/evoagent/experiments/e13_robustness.py`` and the closed driver
``scripts/run_e13.py``: the single fixed target genome (the
reconstructed seed-42 primary evolved elite of E1 — direct/concise/
self_check/0.24) is verified fail-closed against E1's artifact, T18 is
exact, the guardrails are recomputed (57 max / 55 expected, cache OFF),
k=3 matches ``ROBUSTNESS_K_MIN``, output/cache paths are fresh and
disjoint from every protected artifact, the exact confirmation string is
on file in ``docs/authorization.md``, the gate is closed, the metrics
manifest covers every required metric, and failure handling honestly
records ``failure.json`` without ``result.json``.

E1's result.json and all protected artifacts remain unmodified.

Status recorded: **E13 PREPARED / UNPERFORMED**.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    ALL_ARMS,
    B3_PROTECTED_OUTPUT_DIRS,
    CLOUD_FALLBACK,
    ENDPOINT,
    MODEL,
    PAID_FALLBACK,
    PROTECTED_ARTIFACTS,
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
    E13_TASK_COUNT,
    E13_TASK_IDS,
    E13_TASK_SET,
    E13Error,
    E13_TARGET_GENOME_SPEC,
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
    evaluate_robustness,
)
from evoagent.experiments.runner_support import build_llm_guardrails

ROOT = Path(__file__).resolve().parents[2]


def _load_driver():
    path = ROOT / "scripts" / "run_e13.py"
    spec = importlib.util.spec_from_file_location("run_e13_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _StubFailExecutor:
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


# --- Target genome and E1 evidence ------------------------------------------


def test_target_genome_is_the_reconstructed_seed42_elite():
    target = e13_target_genome()
    assert target.model_dump() == E13_TARGET_GENOME_SPEC
    assert target.planning_strategy == "direct"
    assert target.reasoning_strategy == "concise"
    assert target.verification_strategy == "self_check"
    assert target.temperature == 0.24
    assert target.model == MODEL


def test_population_factory_reconstruction_equals_target():
    reconstructed = e13_reconstruct_seed42_elite()
    assert reconstructed.model_dump() == E13_TARGET_GENOME_SPEC


def test_target_evidence_verifies_against_e1_artifact():
    evidence = e13_target_evidence(ROOT)
    assert evidence["evidence_status"] == "RECONSTRUCTED_FROM_E1_LINEAGE"
    assert evidence["target_genome_persisted_in_e1"] is False
    chain = evidence["seed42_elite_chain"]
    assert [g["best_agent_id"] for g in chain] == ["agent_001"] * 3
    assert all(
        g["best_fitness"] == 0.5555555555555556 for g in chain
    )


def test_three_seeds_tie_with_no_documented_tie_break():
    evidence = e13_target_evidence(ROOT)
    tie = evidence["tie"]
    assert tie["seeds"] == [42, 43, 44]
    assert tie["final_evolved_fitness_mean"] == 0.5555555555555556
    assert tie["final_evolved_fitness_stdev"] == 0.0
    assert tie["documented_tie_break_rule"] is None
    assert set(tie["reconstructed_elites"]) == {42, 43, 44}
    baseline = evidence["manual_baseline_not_eligible"]
    assert round(baseline["fitness"], 4) == 0.6111
    assert "evolved" in baseline["reason"]


def test_evidence_is_labeled_as_a_design_clarification():
    evidence = e13_target_evidence(ROOT)
    basis = evidence["selection_basis"]
    assert "clarification 2026-09-29" in basis
    assert "Not an earlier documented rule" in basis
    assert "not a claim seed 42 was empirically superior" in basis


def test_evidence_fails_closed_when_artifact_missing(tmp_path):
    with pytest.raises(E13Error, match="E1 artifact missing"):
        e13_target_evidence(tmp_path)


def test_evidence_fails_closed_when_target_is_tampered(tmp_path):
    real = json.loads(
        (ROOT / "results/final/e1_research_fresh/result.json").read_text(
            encoding="utf-8"
        )
    )
    real["metadata"]["fitness_progression"][0]["generations"][0][
        "best_agent_id"
    ] = "agent_002"
    dest = tmp_path / "results/final/e1_research_fresh"
    dest.mkdir(parents=True)
    (dest / "result.json").write_text(json.dumps(real), encoding="utf-8")
    with pytest.raises(E13Error, match="target evidence check failed"):
        e13_target_evidence(tmp_path)


def test_e1_artifact_is_unmodified():
    expected = PROTECTED_ARTIFACTS[
        "results/final/e1_research_fresh/result.json"
    ]
    actual = hashlib.md5(
        (ROOT / "results/final/e1_research_fresh/result.json").read_bytes()
    ).hexdigest()
    assert actual == expected


def test_protected_artifacts_are_byte_identical():
    problems = []
    for relative, expected_md5 in PROTECTED_ARTIFACTS.items():
        path = ROOT / relative
        if not path.exists():
            problems.append(f"missing {relative}")
            continue
        if hashlib.md5(path.read_bytes()).hexdigest() != expected_md5:
            problems.append(f"changed {relative}")
    assert not problems, problems


# --- Task set, k, formula, budget -------------------------------------------


def test_t18_is_exactly_the_eighteen_tasks():
    tasks = load_t18_tasks()
    assert len(tasks) == E13_TASK_COUNT == 18
    assert tuple(task.id for task in tasks) == E13_TASK_IDS
    assert E13_TASK_SET == "T18"
    assert len({task.category for task in tasks}) == 6


def test_k_equals_three_matches_robustness_k_min():
    assert E13_K == 3 == ROBUSTNESS_K_MIN


def test_robustness_formula_matches_a7():
    assert E13_ROBUSTNESS_FORMULA == "R = max(0, 1 - 2 * SD(f_i))"
    assert compute_robustness([0.5, 0.5, 0.5]) == 1.0
    assert compute_robustness([0.0, 0.5, 1.0]) == 0.0
    assert compute_robustness([0.2, 0.2, 0.3]) == pytest.approx(
        0.8845299461620749
    )


def test_robustness_result_carries_per_task_keys():
    """Regression guard for the additive per-task keys (A7 tests use a
    subset assertion, so new keys are allowed but must stay present)."""

    report = evaluate_robustness(
        e13_target_genome(), load_t18_tasks(), k=E13_K
    )
    required = {
        "raw_fitness", "mean", "stdev", "robustness_R",
        "per_task_consistency", "k", "limitations",
        "per_task_scores", "per_task_correct",
    }
    assert required <= set(report)
    assert len(report["raw_fitness"]) == E13_K
    assert set(report["per_task_scores"]) == set(E13_TASK_IDS)
    assert len(report["limitations"]) == 4
    assert report["robustness_R"] == compute_robustness(report["raw_fitness"])


def test_guardrails_are_recomputed_from_current_source():
    recomputed = build_llm_guardrails(18, 3, 1, cache_path=E13_CACHE_PATH)
    assert recomputed.max_calls == E13_MAX_CALLS == 57
    assert E13_REQUIRED_CALLS == 54
    assert E13_EXPECTED_CALLS == 55

    execution = e13_execution_config()
    assert execution.max_calls == 57
    assert execution.use_cache is False
    assert execution.cache_path is None
    assert execution.max_retries == 2
    assert execution.timeout_seconds == 60.0

    summary = e13_budget_summary()
    assert summary["maximum_calls"] == 57
    assert summary["expected_calls"] == 55
    assert summary["required_evaluations"] == 54
    assert summary["probe_allowance"] == 1
    assert summary["retry_headroom"] == 2


# --- Sheet, confirmation, gate ----------------------------------------------


def test_sheet_is_complete_and_not_granted():
    sheet = e13_sheet()
    for field in (
        "provider", "endpoint", "model", "tasks", "task_set",
        "target_genome", "protocol", "budget", "maximum_calls",
        "expected_calls", "timeout_seconds", "max_retries",
        "cache_policy", "output", "cloud_fallback", "paid_fallback",
        "metrics", "confirmation", "status", "authorization_state",
    ):
        assert field in sheet, field
    assert sheet["status"] == "PREPARED_UNPERFORMED"
    assert sheet["provider"] == "local Ollama only"
    assert sheet["endpoint"] == ENDPOINT
    assert sheet["model"] == MODEL
    assert sheet["tasks"] == list(E13_TASK_IDS)
    assert sheet["maximum_calls"] == 57
    assert sheet["expected_calls"] == 55
    assert sheet["cache_policy"].startswith("OFF")
    assert sheet["cloud_fallback"] == CLOUD_FALLBACK
    assert sheet["paid_fallback"] == PAID_FALLBACK
    assert sheet["target_genome"] == E13_TARGET_GENOME_SPEC
    assert sheet["target_reconstructed"] is True
    assert sheet["confirmation"]["granted"] is False
    assert sheet["confirmation"]["typed_in_session"] is False
    assert sheet["confirmation"]["string"] == E13_CONFIRMATION


def test_confirmation_string_contains_every_required_element():
    required = [
        "local Ollama only",
        "http://localhost:11434/v1",
        "qwen2.5:1.5b",
        "T18 exactly",
        "instr_001", "code_003",
        "planning direct", "reasoning concise",
        "verification self_check", "temperature 0.24",
        "reconstructed seed-42 primary evolved elite",
        "0.5556",
        "no documented tie-break",
        "not an existing earlier rule",
        "not a claim that seed 42 was empirically superior",
        "reconstructed evidence, not a persisted E1 genome artifact",
        "manual baseline 0.6111 is not eligible",
        "k=3",
        "cache OFF",
        "R = max(0, 1 - 2 x SD(f_i))",
        "maximum 57",
        "expected 55",
        "retries 2", "timeout 60",
        "results/final/e13_robustness/",
        "Cloud fallback FORBIDDEN", "paid fallback FORBIDDEN",
        "no model pulls",
        "never modified, overwritten or reused",
        "protected artifacts stay byte-identical",
        "never been typed",
        "E13_AUTHORIZATION_GRANTED stays False",
    ]
    missing = [item for item in required if item not in E13_CONFIRMATION]
    assert not missing, missing
    # Single line: the driver compares it byte-for-byte with .strip().
    assert "\n" not in E13_CONFIRMATION


def test_confirmation_string_is_on_file_in_authorization_doc():
    docs = (ROOT / "docs" / "authorization.md").read_text(encoding="utf-8")
    assert E13_CONFIRMATION in docs
    assert "## 19." in docs


def test_driver_gate_is_closed():
    module = _load_driver()
    assert module.E13_AUTHORIZATION_GRANTED is False
    assert module.E13_USER_CONFIRMATION_RECEIVED == ""
    assert module.E13_CONFIRMATION == E13_CONFIRMATION


def test_driver_refuses_while_gate_is_closed(capsys):
    module = _load_driver()
    paths = e13_run_paths(ROOT)
    code = module.main()
    assert code == 1
    out = capsys.readouterr().out
    assert "NOT EXECUTED" in out
    assert "§19" in out
    # The refusal happens before any write: the executed artifact is
    # untouched and no failure record is produced.
    assert paths.result_path.exists()
    assert not paths.failure_path.exists()


def test_e13_output_is_completed_not_partial():
    """E13 ran once under §19 (2026-09-29): the output directory holds
    a complete validated artifact — never a partial or cached state."""

    paths = e13_run_paths(ROOT)
    assert paths.output_dir.exists()
    assert paths.result_path.exists()
    assert not paths.failure_path.exists()
    assert not paths.cache_path.exists()
    report = json.loads(paths.result_path.read_text(encoding="utf-8"))
    assert report["status"] == "COMPLETED"
    assert report["experiment"] == "E13"
    assert report["authorization"]["granted"] is True
    assert report["authorization"]["confirmation_string"] == (
        report["authorization"]["user_confirmation_received"]
    )
    assert report["llm_execution"]["cache_hits"] == 0
    assert report["llm_execution"]["cache_misses"] == 0


def test_driver_rejects_wrong_confirmation(monkeypatch):
    module = _load_driver()
    monkeypatch.setattr(module, "E13_AUTHORIZATION_GRANTED", True)
    monkeypatch.setattr(
        module, "E13_USER_CONFIRMATION_RECEIVED", "wrong string"
    )
    with pytest.raises(SystemExit, match="confirmation mismatch"):
        module.main()


def test_driver_refuses_a_test_harness_even_if_gate_open(monkeypatch):
    module = _load_driver()
    monkeypatch.setattr(module, "E13_AUTHORIZATION_GRANTED", True)
    monkeypatch.setattr(
        module, "E13_USER_CONFIRMATION_RECEIVED", E13_CONFIRMATION
    )
    # PYTEST_CURRENT_TEST is always set inside pytest.
    assert module.main() == 3


# --- Isolation, failure handling, metrics -----------------------------------


def test_output_and_cache_paths_are_isolated_and_never_cached():
    paths = e13_run_paths(ROOT)
    assert paths.output_dir.name == Path(E13_OUTPUT_DIR).name
    assert paths.cache_path.name == E13_CACHE_NAME
    assert E13_CACHE_PATH == f"{E13_OUTPUT_DIR}/{E13_CACHE_NAME}"
    assert paths.cache_path.parent == paths.output_dir
    # Post-execution state: complete artifact, no cache (cache OFF).
    assert paths.result_path.exists()
    assert not paths.cache_path.exists()
    assert not paths.failure_path.exists()
    for relative in B3_PROTECTED_OUTPUT_DIRS:
        protected = (ROOT / relative).resolve()
        assert protected not in paths.output_dir.resolve().parents
        assert protected != paths.output_dir.resolve()
    arm_dirs = {Path(arm.output_dir).name for arm in ALL_ARMS if arm.output_dir}
    assert paths.output_dir.name not in arm_dirs
    # The isolation logic itself still rejects a protected collision
    # (checked offline against E1's directory).
    clash = b2.RunPaths.build(
        (ROOT / "results/final/e1_research_fresh").resolve(),
        "e13_cache_off.json",
    )
    with pytest.raises(RuntimeError):
        b2.assert_isolated_paths(
            clash, root=ROOT, protected_dirs=B3_PROTECTED_OUTPUT_DIRS
        )


def test_driver_refuses_to_overwrite_existing_artifact(tmp_path):
    paths = e13_run_paths(tmp_path)
    paths.output_dir.mkdir(parents=True)
    paths.result_path.write_text("{}", encoding="utf-8")
    before = sorted(p.name for p in paths.output_dir.iterdir())
    with pytest.raises(E13Error, match="overwrite"):
        run_e13(
            paths=paths,
            executor=_StubOkExecutor(),
            tasks=load_t18_tasks(),
            sheet=e13_sheet(),
            authorization={"batch": "B5", "granted": False},
            root=tmp_path,
        )
    after = sorted(p.name for p in paths.output_dir.iterdir())
    assert before == after == ["result.json"]


def test_failure_handling_writes_failure_json_and_never_result(tmp_path):
    paths = e13_run_paths(tmp_path)
    with pytest.raises((RuntimeError, E13Error)):
        run_e13(
            paths=paths,
            executor=_StubFailExecutor(),
            tasks=load_t18_tasks(),
            sheet=e13_sheet(),
            authorization={
                "batch": "B5",
                "granted": False,
                "requirement": "offline test probe",
            },
            root=tmp_path,
        )
    assert paths.config_path.exists()
    assert paths.result_path.exists() is False
    assert paths.failure_path.exists()
    assert not paths.cache_path.exists()

    failure = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    assert failure["status"] == "INCOMPLETE_NOT_COMPLETED"
    assert failure["result_written"] is False
    assert failure["experiment"] == "E13"
    assert failure["phase"] in ("config", "probe", "execution")

    config = json.loads(paths.config_path.read_text(encoding="utf-8"))
    assert config["experiment"] == "E13"
    assert config["batch"] == "B5"
    assert config["llm_guardrails"]["max_calls"] == 57
    assert config["llm_guardrails"]["use_cache"] is False
    assert config["sheet"]["status"] == "PREPARED_UNPERFORMED"


def test_happy_path_stub_run_writes_complete_result(tmp_path):
    paths = e13_run_paths(tmp_path)
    executor = _StubOkExecutor()
    report = run_e13(
        paths=paths,
        executor=executor,
        tasks=load_t18_tasks(),
        sheet=e13_sheet(),
        authorization={
            "batch": "B5",
            "granted": True,
            "requirement": "offline test probe",
        },
        root=tmp_path,
    )
    assert report["status"] == "COMPLETED"
    assert paths.result_path.exists()
    assert not paths.failure_path.exists()
    assert not paths.cache_path.exists()
    assert executor.calls == E13_EXPECTED_CALLS == 55

    robustness = report["robustness"]
    assert len(robustness["raw_fitness"]) == E13_K
    assert 0.0 <= robustness["robustness_R"] <= 1.0
    assert set(robustness["per_task_scores"]) == set(E13_TASK_IDS)
    assert all(
        len(scores) == E13_K
        for scores in robustness["per_task_scores"].values()
    )

    stats = report["llm_execution"]
    assert stats["failed_calls"] == 0
    assert stats["cache_hits"] == 0
    assert stats["cache_misses"] == 0
    assert stats["budget_used_calls"] <= E13_MAX_CALLS

    assert report["target"]["reconstructed"] is True
    assert report["target"]["genome"] == E13_TARGET_GENOME_SPEC
    assert report["protocol"]["cache"] == "OFF"
    assert report["protocol"]["k"] == E13_K
    assert report["limitations"]
    assert report["authorization"]["batch"] == "B5"


def test_metrics_manifest_covers_every_required_metric():
    required = [
        "each repetition's raw fitness", "per-task fitness", "mean fitness",
        "standard deviation", "robustness_R", "per-task consistency",
        "failures and retries", "latency telemetry",
        "token usage or honest unavailable state", "cache hits/misses",
        "provider calls", "budget usage", "limitations",
    ]
    manifest = e13_metrics_manifest()
    missing = [name for name in required if name not in manifest]
    assert not missing, missing
    for location in manifest.values():
        assert "result.json" in location or "failure.json" in location


def test_loopback_guard_accepts_localhost_rejects_cloud():
    ensure_loopback_provider(ENDPOINT)
    with pytest.raises(Exception):
        ensure_loopback_provider("https://api.openai.com/v1")
