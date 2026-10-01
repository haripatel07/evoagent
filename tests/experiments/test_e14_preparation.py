"""E14 gene-ablation preparation tests — offline only (no provider, no network).

Covers the prepared experiment defined by
``src/evoagent/experiments/e14_ablation.py`` and the closed driver
``scripts/run_e14.py``: the four frozen values are E1's seed-42
selected configuration verified fail-closed against the documented
source (never invented, E13's outcome never consulted), the five arms
diverge from the control only in ``frozen_genes``, T6 is exact, the
guardrails are recomputed (99 max / 78 expected per arm, 495 / 390
batch, stale ≈248 estimate flagged), output/cache paths are disjoint
from every protected artifact, the executor cache is pinned to each
arm's absolute isolated file, the exact §20 confirmation string is on
file in ``docs/authorization.md``, the gate is closed, the metrics
manifest and analysis plan are complete, and failure handling honestly
records ``failure.json`` without ``result.json``. Post-execution
assertions cover the completed §20 batch (five ``result.json``, no
``failure.json``, receipt recorded, budget honored).

E1, E2, E4, E8, E13, E0 and all protected artifacts remain unmodified.

Status recorded: **E14 EXECUTED / COMPLETED (§20, 2026-09-29; 5/5
arms, 240/495 calls, 0 failed); gate closed again, sheet spent**.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    ALL_ARMS,
    B3_PROTECTED_OUTPUT_DIRS,
    CLOUD_FALLBACK,
    ENDPOINT,
    MODEL,
    PAID_FALLBACK,
    PROTECTED_ARTIFACTS,
    control_fingerprint,
    expected_provider_calls,
)
from evoagent.experiments.e14_ablation import (
    E14_ARMS,
    E14_ARM_COUNT,
    E14_ARM_IDS,
    E14_AUTHORIZATION_BATCH,
    E14_BATCH,
    E14_CONFIRMATION,
    E14_EXPECTED_CALLS_PER_ARM,
    E14_EXPECTED_CALLS_TOTAL,
    E14_FROZEN_BY_ARM,
    E14_FROZEN_VALUES,
    E14_GENERATIONS,
    E14_MAX_CALLS_PER_ARM,
    E14_MAX_CALLS_TOTAL,
    E14_NO_CLAIM_NOTE,
    E14_OUTPUT_ROOT,
    E14_POPULATION,
    E14_PROTECTED_OUTPUT_DIRS,
    E14_SEED,
    E14_TASK_COUNT,
    E14_TASK_IDS,
    E14_TASK_SET,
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
from evoagent.evolution.mutation import validate_frozen_genes
from evoagent.llm.client import LLMClient
from evoagent.llm.config import LLMSettings

ROOT = Path(__file__).resolve().parents[2]

EXPECTED_FROZEN_VALUES = {
    "planning_strategy": "direct",
    "reasoning_strategy": "concise",
    "verification_strategy": "self_check",
    "temperature": 0.24,
}


def _load_driver():
    path = ROOT / "scripts" / "run_e14.py"
    spec = importlib.util.spec_from_file_location("run_e14_test", path)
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


# --- Frozen values and evidence ----------------------------------------------


def test_frozen_values_are_e1_seed42_selected_configuration():
    assert E14_FROZEN_VALUES == EXPECTED_FROZEN_VALUES
    assert set(E14_FROZEN_VALUES) == {
        "planning_strategy",
        "reasoning_strategy",
        "verification_strategy",
        "temperature",
    }


def test_frozen_values_evidence_verifies_offline():
    evidence = e14_frozen_values_evidence(ROOT)
    assert evidence["evidence_status"] == "E1_SEED42_SELECTED_CONFIGURATION"
    assert evidence["frozen_values"] == EXPECTED_FROZEN_VALUES
    assert evidence["invented_or_tuned"] is False
    assert evidence["reconstruction"]["genes"] == EXPECTED_FROZEN_VALUES
    assert "none" in evidence["e13_outcome_influence"]
    assert "E1" in evidence["source"]
    assert "§19" in evidence["source"]


def test_evidence_fails_closed_when_docs_missing(tmp_path):
    with pytest.raises(E14Error, match="evidence check failed"):
        e14_frozen_values_evidence(tmp_path)


def test_evidence_fails_closed_when_values_are_tampered(tmp_path):
    docs = tmp_path / "docs"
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
    with pytest.raises(E14Error, match="evidence check failed"):
        e14_frozen_values_evidence(tmp_path)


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
    assert len(PROTECTED_ARTIFACTS) == 24


# --- Arms, frozen treatments, only-field divergence --------------------------


def test_five_arms_with_expected_frozen_treatments():
    assert E14_ARM_IDS == (
        "control",
        "freeze_planning",
        "freeze_reasoning",
        "freeze_verification",
        "freeze_temperature",
    )
    assert len(E14_ARMS) == E14_ARM_COUNT == 5
    assert E14_ARMS[0].arm_id == "control"
    assert E14_ARMS[0].role == "control"
    assert E14_ARMS[0].frozen_genes is None
    assert E14_ARMS[0].frozen_gene is None
    for arm in E14_ARMS[1:]:
        assert arm.role == "ablation"
        assert set(arm.frozen_genes) == {arm.frozen_gene}
        assert arm.frozen_gene in E14_FROZEN_VALUES
        assert arm.frozen_genes[arm.frozen_gene] == E14_FROZEN_VALUES[
            arm.frozen_gene
        ]
        validate_frozen_genes(arm.frozen_genes)
    assert E14_FROZEN_BY_ARM["freeze_planning"] == {
        "planning_strategy": "direct"
    }
    assert E14_FROZEN_BY_ARM["freeze_reasoning"] == {
        "reasoning_strategy": "concise"
    }
    assert E14_FROZEN_BY_ARM["freeze_verification"] == {
        "verification_strategy": "self_check"
    }
    assert E14_FROZEN_BY_ARM["freeze_temperature"] == {"temperature": 0.24}


def test_only_field_divergence_control_vs_ablation_arms():
    verified = e14_assert_only_field_divergence()
    fingerprints = e14_fingerprints()
    assert verified == fingerprints
    control = fingerprints["control"]
    assert control["frozen_genes"] is None
    base = {k: v for k, v in control.items() if k != "frozen_genes"}
    for arm_id, fp in fingerprints.items():
        assert {k: v for k, v in fp.items() if k != "frozen_genes"} == base
        assert fp["frozen_genes"] == E14_FROZEN_BY_ARM[arm_id]
        # Paths are never part of the scientific fingerprint.
        assert "output_dir" not in fp
        assert "cache_path" not in fp
    # The shared fields match the B3 control fingerprint exactly.
    b3_fingerprint = control_fingerprint(E14_ARMS[0].spec)
    assert all(
        control[k] == v for k, v in b3_fingerprint.items() if k in control
    )


def test_protected_output_dirs_cover_b3_e8_e13_and_all_arms():
    for relative in B3_PROTECTED_OUTPUT_DIRS:
        assert relative in E14_PROTECTED_OUTPUT_DIRS
    for relative in (
        "results/final/e8_preservation",
        "results/final/e8_preservation_followup",
        "results/final/e13_robustness",
    ):
        assert relative in E14_PROTECTED_OUTPUT_DIRS
    for arm in ALL_ARMS:
        if arm.output_dir:
            assert arm.output_dir in E14_PROTECTED_OUTPUT_DIRS
    assert E14_OUTPUT_ROOT not in E14_PROTECTED_OUTPUT_DIRS


# --- Tasks and budgets (recomputed from source) ------------------------------


def test_t6_is_exactly_the_six_tasks():
    tasks = load_e14_tasks()
    assert len(tasks) == E14_TASK_COUNT == 6
    assert tuple(task.id for task in tasks) == E14_TASK_IDS
    assert E14_TASK_SET == "T6"
    assert len({task.category for task in tasks}) == 6


def test_budgets_recomputed_from_current_source():
    recomputed = build_llm_guardrails(6, 4, 4, cache_path="unused.json")
    assert recomputed.max_calls == E14_MAX_CALLS_PER_ARM == 99
    assert E14_EXPECTED_CALLS_PER_ARM == 78
    assert E14_MAX_CALLS_TOTAL == 495
    assert E14_EXPECTED_CALLS_TOTAL == 390

    for arm in E14_ARMS:
        guardrails = e14_execution_config(arm)
        assert guardrails.max_calls == 99
        assert guardrails.use_cache is True
        assert guardrails.cache_path == arm.cache_path
        assert guardrails.max_retries == 2
        assert guardrails.timeout_seconds == 60.0
        assert expected_provider_calls(arm.spec) == 78

    summary = e14_budget_summary()
    assert summary["arm_count"] == 5
    assert summary["maximum_calls_per_arm"] == 99
    assert summary["expected_calls_per_arm"] == 78
    assert summary["batch_maximum_calls"] == 495
    assert summary["batch_expected_calls"] == 390
    assert all(
        entry == {"maximum_calls": 99, "expected_calls": 78}
        for entry in summary["per_arm"].values()
    )
    assert "STALE" in summary["stale_plan_estimate"].upper()
    assert "generations 4" in summary["stale_plan_estimate"]
    assert summary["cache"].startswith("ON")


def test_executor_guardrails_pin_the_absolute_isolated_cache(tmp_path):
    arm = e14_arm("freeze_verification")
    paths = e14_run_paths(tmp_path, arm)
    guardrails = e14_executor_guardrails(arm, paths)
    assert guardrails.cache_path == str(paths.cache_path)
    assert Path(guardrails.cache_path).is_absolute()
    assert guardrails.max_calls == 99
    assert guardrails.use_cache is True


# --- Sheet, confirmation, gate -----------------------------------------------


def test_batch_sheet_is_complete_and_not_granted():
    sheet = e14_sheet()
    for field in (
        "provider", "endpoint", "model", "tasks", "task_set", "population",
        "generations", "seed", "mutation_strategy", "mutation_rate",
        "crossover", "elite_count", "cache", "cache_policy", "arms",
        "arm_count", "maximum_calls", "expected_calls", "batch_maximum_calls",
        "batch_expected_calls", "cloud_fallback", "paid_fallback",
        "metrics", "analysis_plan", "design_record", "confirmation",
        "status", "authorization_state", "no_claim_rule",
        "frozen_values_source", "budget",
    ):
        assert field in sheet, field
    assert sheet["batch"] == E14_BATCH == "E14"
    assert sheet["authorization_batch"] == E14_AUTHORIZATION_BATCH == "B5"
    assert sheet["status"] == "PREPARED_UNPERFORMED"
    assert sheet["provider"] == "local Ollama only"
    assert sheet["endpoint"] == ENDPOINT
    assert sheet["model"] == MODEL
    assert sheet["tasks"] == list(E14_TASK_IDS)
    assert sheet["task_count"] == 6
    assert sheet["population"] == E14_POPULATION == 4
    assert sheet["generations"] == E14_GENERATIONS == 4
    assert sheet["seed"] == E14_SEED == 42
    assert sheet["maximum_calls"] == 495
    assert sheet["expected_calls"] == 390
    assert sheet["arm_count"] == 5
    assert len(sheet["arms"]) == 5
    assert sheet["cache"] is True
    assert sheet["cloud_fallback"] == CLOUD_FALLBACK
    assert sheet["paid_fallback"] == PAID_FALLBACK
    assert sheet["confirmation"]["granted"] is False
    assert sheet["confirmation"]["typed_in_session"] is False
    assert sheet["confirmation"]["string"] == E14_CONFIRMATION
    assert sheet["design_record"]["frozen_values"] == EXPECTED_FROZEN_VALUES
    assert sheet["design_record"]["e13_outcome_influence"].startswith("none")
    assert sheet["no_claim_rule"] == E14_NO_CLAIM_NOTE


def test_arm_sheet_describes_that_arm_only():
    arm = e14_arm("freeze_temperature")
    sheet = e14_sheet(arm)
    assert sheet["arm_id"] == "freeze_temperature"
    assert sheet["role"] == "ablation"
    assert sheet["frozen_genes"] == {"temperature": 0.24}
    assert sheet["frozen_gene"] == "temperature"
    assert sheet["maximum_calls"] == 99
    assert sheet["expected_calls"] == 78
    assert sheet["output"] == "results/final/e14_ablation/freeze_temperature/"
    assert sheet["cache_path"].endswith("freeze_temperature_cache.json")
    assert sheet["batch_maximum_calls"] == 495
    assert sheet["fingerprint"]["frozen_genes"] == {"temperature": 0.24}
    assert sheet["confirmation"]["granted"] is False

    control_sheet = e14_sheet(e14_arm("control"))
    assert control_sheet["frozen_genes"] is None
    assert control_sheet["role"] == "control"
    assert control_sheet["maximum_calls"] == 99


def test_confirmation_string_contains_every_required_element():
    required = [
        "local Ollama only",
        "http://localhost:11434/v1",
        "qwen2.5:1.5b",
        "T6 exactly",
        "instr_001", "code_001",
        "population 4, generations 4, seed 42",
        "mutation strategy independent at rate 0.2",
        "crossover OFF", "elitism 1", "tournament size 3",
        "diversity preservation OFF", "lineage recording ON",
        "cache ON with one isolated cache file per arm",
        "never shared across arms or seeds",
        "control - all four mutable genes unfrozen",
        "freeze_planning", "planning_strategy frozen to direct",
        "freeze_reasoning", "reasoning_strategy frozen to concise",
        "freeze_verification", "verification_strategy frozen to self_check",
        "freeze_temperature", "temperature frozen to 0.24",
        "E1's seed-42 selected configuration",
        "direct/concise/self_check/0.24",
        "docs/experiment.md and docs/authorization.md §19 before any E14 run",
        "each ablation arm differs from the control only in its single "
        "frozen gene",
        "never ablatable (A13)",
        "each arm maximum 99",
        "4 x 6 x 4 = 96 evaluations + 1 probe + 2 retry headroom",
        "expected 78 per arm",
        "batch maximum 495", "expected 390",
        "stale", "fresh control",
        "results/final/e14_ablation/",
        "failure.json only for an incomplete arm",
        "never resumed under this sheet",
        "descriptive only, single seed 42, no significance claims",
        "no gene may be described as important, best, or worst until after "
        "execution",
        "E13's outcome did not influence this design",
        "Cloud fallback FORBIDDEN; paid fallback FORBIDDEN; no model pulls",
        "never modified, overwritten or reused",
        "protected artifacts stay byte-identical",
        "never been typed",
        "E14_AUTHORIZATION_GRANTED stays False",
    ]
    missing = [item for item in required if item not in E14_CONFIRMATION]
    assert not missing, missing
    # Single line: the driver compares it byte-for-byte with .strip().
    assert "\n" not in E14_CONFIRMATION
    assert len(E14_CONFIRMATION) == 3011
    assert hashlib.sha256(E14_CONFIRMATION.encode("utf-8")).hexdigest() == (
        "c9247ddd6b2b2947f3b6b69bb78efb3df1049d49799eff2b32180675749f4d85"
    )


def test_confirmation_string_is_on_file_in_authorization_doc():
    docs = (ROOT / "docs" / "authorization.md").read_text(encoding="utf-8")
    assert E14_CONFIRMATION in docs
    assert "## 20." in docs


def test_driver_gate_is_closed():
    module = _load_driver()
    assert module.E14_AUTHORIZATION_GRANTED is False
    assert module.E14_USER_CONFIRMATION_RECEIVED == ""
    assert module.E14_CONFIRMATION == E14_CONFIRMATION


def test_driver_refuses_while_gate_is_closed(capsys):
    module = _load_driver()
    code = module.main()
    assert code == 1
    out = capsys.readouterr().out
    assert "NOT EXECUTED" in out
    assert "§20" in out
    # The refusal happens before any write: the completed batch
    # artifacts are untouched and no failure record is produced.
    for arm in E14_ARMS:
        arm_paths = e14_run_paths(ROOT, arm)
        assert arm_paths.result_path.exists()
        assert not arm_paths.failure_path.exists()


def test_driver_rejects_wrong_confirmation(monkeypatch):
    module = _load_driver()
    monkeypatch.setattr(module, "E14_AUTHORIZATION_GRANTED", True)
    monkeypatch.setattr(
        module, "E14_USER_CONFIRMATION_RECEIVED", "wrong string"
    )
    with pytest.raises(SystemExit, match="confirmation mismatch"):
        module.main()


def test_driver_refuses_a_test_harness_even_if_gate_open(monkeypatch):
    module = _load_driver()
    monkeypatch.setattr(module, "E14_AUTHORIZATION_GRANTED", True)
    monkeypatch.setattr(
        module, "E14_USER_CONFIRMATION_RECEIVED", E14_CONFIRMATION
    )
    # PYTEST_CURRENT_TEST is always set inside pytest.
    assert module.main() == 3


# --- Isolation, executor cache pinning, overwrite protection -----------------


def test_output_paths_are_isolated_and_completed(tmp_path):
    # The pre-run guards still pass on a fresh (temp) root …
    e14_assert_isolation(tmp_path)
    e14_assert_no_overwrite(tmp_path)
    # … and now fail closed on the real, populated batch root.
    with pytest.raises(E14Error):
        e14_assert_isolation(ROOT)
    with pytest.raises(E14Error):
        e14_assert_no_overwrite(ROOT)
    assert (ROOT / E14_OUTPUT_ROOT).exists()
    paths = [e14_run_paths(ROOT, arm) for arm in E14_ARMS]
    assert len({p.output_dir for p in paths}) == 5
    assert len({p.cache_path for p in paths}) == 5
    for arm, paths_for_arm in zip(E14_ARMS, paths):
        assert paths_for_arm.cache_path.parent == paths_for_arm.output_dir
        assert paths_for_arm.output_dir.name == arm.arm_id
        assert E14_OUTPUT_ROOT in str(paths_for_arm.output_dir)
        assert paths_for_arm.output_dir.exists()
        assert paths_for_arm.cache_path.exists()
    for relative in B3_PROTECTED_OUTPUT_DIRS:
        protected = (ROOT / relative).resolve()
        for paths_for_arm in paths:
            assert protected != paths_for_arm.output_dir.resolve()
            assert protected not in paths_for_arm.output_dir.resolve().parents
    # The isolation logic still rejects a protected collision.
    clash = b2.RunPaths.build(
        (ROOT / "results/final/e1_research_fresh").resolve(),
        "e14_cache.json",
    )
    with pytest.raises(RuntimeError):
        b2.assert_isolated_paths(
            clash, root=ROOT, protected_dirs=E14_PROTECTED_OUTPUT_DIRS
        )


def test_run_rejects_an_executor_with_a_foreign_cache_path(tmp_path):
    """Regression guard: a relative (CWD-dependent) executor cache path
    must never execute — it would write outside the arm's directory."""

    arm = e14_arm("control")
    paths = e14_run_paths(tmp_path, arm)
    executor = make_executor(StubLLMClient(), e14_execution_config(arm))
    with pytest.raises(E14Error, match="resolves to"):
        run_e14_arm(
            arm=arm,
            paths=paths,
            executor=executor,
            tasks=load_e14_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )
    assert not paths.result_path.exists()
    assert not paths.config_path.exists()


def test_run_rejects_an_executor_with_a_wrong_ceiling(tmp_path):
    arm = e14_arm("control")
    paths = e14_run_paths(tmp_path, arm)
    guardrails = e14_executor_guardrails(arm, paths).model_copy(
        update={"max_calls": 5}
    )
    executor = make_executor(StubLLMClient(), guardrails)
    with pytest.raises(E14Error, match="ceiling"):
        run_e14_arm(
            arm=arm,
            paths=paths,
            executor=executor,
            tasks=load_e14_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )


def test_run_rejects_paths_belonging_to_another_arm(tmp_path):
    control = e14_arm("control")
    frozen = e14_arm("freeze_planning")
    paths = e14_run_paths(tmp_path, frozen)
    with pytest.raises(E14Error, match="output dir"):
        run_e14_arm(
            arm=control,
            paths=paths,
            executor=make_executor(
                StubLLMClient(), e14_executor_guardrails(control, paths)
            ),
            tasks=load_e14_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )


def test_driver_refuses_to_overwrite_existing_artifact(tmp_path):
    arm = e14_arm("control")
    paths = e14_run_paths(tmp_path, arm)
    paths.output_dir.mkdir(parents=True)
    original = json.dumps({"experiment": "E14", "status": "COMPLETED"})
    paths.result_path.write_text(original, encoding="utf-8")
    with pytest.raises(FileExistsError):
        run_e14_arm(
            arm=arm,
            paths=paths,
            executor=make_executor(
                StubLLMClient(), e14_executor_guardrails(arm, paths)
            ),
            tasks=load_e14_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )
    assert paths.result_path.read_text(encoding="utf-8") == original
    assert not paths.config_path.exists()


# --- Failure handling and happy-path stub runs -------------------------------


def test_failure_handling_writes_failure_json_and_never_result(tmp_path):
    arm = e14_arm("control")
    paths = e14_run_paths(tmp_path, arm)
    with pytest.raises((RuntimeError, E14Error)):
        run_e14_arm(
            arm=arm,
            paths=paths,
            executor=make_executor(
                FailingLLMClient(succeed_for=5),
                e14_executor_guardrails(arm, paths),
            ),
            tasks=load_e14_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )
    assert paths.config_path.exists()
    assert not paths.result_path.exists()
    assert paths.failure_path.exists()

    failure = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    assert failure["status"] == "INCOMPLETE_NOT_COMPLETED"
    assert failure["result_written"] is False
    assert failure["experiment"] == "E14"
    assert failure["phase"] in ("config", "probe", "execution", "validation")
    assert failure["llm_execution"]["failed_calls"] > 0

    config = json.loads(paths.config_path.read_text(encoding="utf-8"))
    assert config["experiment"] == "E14"
    assert config["batch"] == "B5"
    assert config["frozen_genes"] is None
    assert config["llm_guardrails"]["max_calls"] == 99
    assert config["llm_guardrails"]["use_cache"] is True
    assert config["sheet"]["status"] == "PREPARED_UNPERFORMED"


def test_happy_path_control_and_frozen_arm_stubs(tmp_path):
    observed: dict[str, str] = {}
    for arm_id in ("control", "freeze_reasoning"):
        arm = e14_arm(arm_id)
        paths = e14_run_paths(tmp_path, arm)
        client = StubLLMClient()
        report = run_e14_arm(
            arm=arm,
            paths=paths,
            executor=make_executor(client, e14_executor_guardrails(arm, paths)),
            tasks=load_e14_tasks(),
            authorization=_authorization(arm_id=arm_id),
            root=tmp_path,
        )
        assert report["status"] == "COMPLETED"
        assert paths.result_path.exists()
        assert not paths.failure_path.exists()

        payload = json.loads(paths.result_path.read_text(encoding="utf-8"))
        assert payload["batch"] == "B5"
        assert payload["arm_id"] == arm_id
        assert payload["configuration"]["frozen_genes"] == arm.frozen_genes
        assert payload["configuration"]["task_set"] == "T6"
        assert payload["configuration"]["population"] == 4
        assert payload["configuration"]["generations"] == 4
        assert payload["configuration"]["seed"] == 42
        assert len(payload["fitness_progression"]) == 4
        assert payload["fitness"]["best"] >= 0.0

        stats = payload["llm_execution"]
        assert stats["failed_calls"] == 0
        assert stats["budget_exhausted"] is False
        assert 24 <= stats["budget_used_calls"] <= E14_MAX_CALLS_PER_ARM
        assert stats["cache_hits"] > 0
        assert client.calls == stats["budget_used_calls"]

        assert paths.cache_path.exists()
        cache = json.loads(paths.cache_path.read_text(encoding="utf-8"))
        assert cache
        observed[arm_id] = str(paths.cache_path)

        config = json.loads(paths.config_path.read_text(encoding="utf-8"))
        assert config["frozen_genes"] == arm.frozen_genes

    assert len(set(observed.values())) == 2


def test_e14_output_is_completed_not_partial():
    """E14 ran once under §20 (2026-09-29): five complete validated
    artifacts — never a partial, failed, or overwritten state."""

    total_used = 0
    for arm in E14_ARMS:
        paths = e14_run_paths(ROOT, arm)
        assert paths.output_dir.exists()
        assert paths.result_path.exists()
        assert not paths.failure_path.exists()
        assert paths.cache_path.exists()
        report = json.loads(paths.result_path.read_text(encoding="utf-8"))
        assert report["status"] == "COMPLETED"
        assert report["experiment"] == "E14"
        assert report["batch"] == "B5"
        assert report["arm_id"] == arm.arm_id
        assert report["configuration"]["frozen_genes"] == arm.frozen_genes
        assert report["authorization"]["granted"] is True
        assert report["authorization"]["confirmation_string"] == (
            E14_CONFIRMATION
        )
        assert report["authorization"]["user_confirmation_received"] == (
            E14_CONFIRMATION
        )
        stats = report["llm_execution"]
        assert stats["failed_calls"] == 0
        assert stats["budget_used_calls"] <= E14_MAX_CALLS_PER_ARM
        total_used += stats["budget_used_calls"]
        cache = json.loads(paths.cache_path.read_text(encoding="utf-8"))
        assert cache
    assert total_used <= E14_MAX_CALLS_TOTAL
    assert not list((ROOT / E14_OUTPUT_ROOT).rglob("failure.json"))
    # state.json per arm confirms the runner saw completion
    for arm in E14_ARMS:
        state = json.loads(
            (ROOT / E14_OUTPUT_ROOT / arm.arm_id / "state.json").read_text(
                encoding="utf-8"
            )
        )
        assert state["status"] == "COMPLETED"


# --- Metrics and analysis plan ------------------------------------------------


def test_metrics_manifest_covers_every_required_metric():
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
    assert not missing, missing
    assert len(manifest) == 13
    for name, location in manifest.items():
        if name == "per-task results where available":
            assert "NOT RECORDED" in location
        else:
            assert "result.json" in location or "failure.json" in location


def test_analysis_plan_is_six_items_with_the_no_claim_rule():
    plan = e14_analysis_plan()
    assert len(plan) == 6
    assert plan[0].startswith("Per-arm raw fitness")
    assert "fitness.best" in plan[1]
    assert "fitness_progression" in plan[2]
    assert "unavailable in E14 artifacts" in plan[3]
    assert "compared against the control" in plan[4]
    assert "descriptive only, single seed 42" in plan[4]
    assert plan[5] == E14_NO_CLAIM_NOTE


# --- Loopback and documentation ----------------------------------------------


def test_loopback_guard_accepts_localhost_rejects_cloud():
    ensure_loopback_provider(ENDPOINT)
    with pytest.raises(Exception):
        ensure_loopback_provider("https://api.openai.com/v1")


def test_docs_state_e14_executed():
    checks = {
        "docs/experiment.md": ["E14 EXECUTED", "§20", "STALE", "240/495"],
        "context.md": ["E14 EXECUTED", "§20"],
        "README.md": ["E14 (gene ablation)", "EXECUTED / COMPLETED"],
        "docs/architecture.md": ["A13", "E14 EXECUTED"],
        "docs/authorization.md": [
            "## 20.",
            "gene ablation: control + 4 frozen-gene arms",
            "EXECUTED / COMPLETED",
            "typed **once**",
            E14_CONFIRMATION,
        ],
    }
    for relative, needles in checks.items():
        text = (ROOT / relative).read_text(encoding="utf-8")
        for needle in needles:
            assert needle in text, f"{relative}: {needle!r} not found"
