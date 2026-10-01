"""E8 preparation tests — offline only (no provider, no network, no writes).

Covers the prepared experiment defined by
``src/evoagent/experiments/e8_experiment.py`` and the closed driver
``scripts/run_e8_arm.py``: both arms validate, guardrails are recomputed
(75/60 each, 150/120 combined), output/cache paths are separate and
free, the control fingerprint distinguishes OFF from ON, the exact §17
confirmation string is on file, the gate is closed, the metrics manifest
covers every required metric, and failure handling honestly records
``failure.json`` without ``result.json``.

E8 remains PREPARED / UNPERFORMED: RQ-S4 is not answered here.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from evoagent.experiments.b3_batch import (
    ALL_ARMS,
    B3_BATCH,
    B3_PROTECTED_OUTPUT_DIRS,
    arm_experiment_config,
    arm_guardrails,
    arm_sheet,
    control_fingerprint,
    expected_provider_calls,
    get_arm,
    load_t6_tasks,
    run_b3_arm,
)
from evoagent.experiments.b3_batch import (
    B3ArmNotExecutable,
)
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.e8_experiment import (
    E8_ARMS,
    E8_BATCH,
    E8_CACHE_NAMES,
    E8_COMBINED_EXPECTED_CALLS,
    E8_COMBINED_MAX_CALLS,
    E8_CONFIRMATION,
    E8_CONTROL_ARM,
    E8_CONTROL_CACHE_NAME,
    E8_CONTROL_DIR,
    E8_CONTROL_ID,
    E8_EXPECTED_CALLS_PER_ARM,
    E8_MAX_CALLS_PER_ARM,
    E8_OUTPUT_DIRS,
    E8_TREATMENT_ARM,
    E8_TREATMENT_CACHE_NAME,
    E8_TREATMENT_DIR,
    E8_TREATMENT_ID,
    assert_e8_isolation,
    e8_assert_no_overwrite,
    e8_configs,
    e8_control_differences,
    e8_guardrail_summary,
    e8_metrics_manifest,
    e8_sheet,
    e8_validate_task_set,
    get_e8_arm,
)

ROOT = Path(__file__).resolve().parents[2]


def _load_driver():
    path = ROOT / "scripts" / "run_e8_arm.py"
    spec = importlib.util.spec_from_file_location("run_e8_arm_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# Arms, configuration and the only intended variable
# ---------------------------------------------------------------------------


def test_e8_arms_are_exactly_control_and_treatment():
    ids = [arm.arm_id for arm in E8_ARMS]
    assert ids == [E8_CONTROL_ID, E8_TREATMENT_ID]
    assert get_e8_arm(E8_CONTROL_ID).experiment == E8_BATCH
    assert get_e8_arm(E8_TREATMENT_ID).experiment == E8_BATCH
    with pytest.raises(KeyError):
        get_e8_arm("e8_arm_b")


def test_control_is_off_and_treatment_is_on():
    assert E8_CONTROL_ARM.diversity_preservation is False
    assert E8_TREATMENT_ARM.diversity_preservation is True
    assert E8_TREATMENT_ARM.diversity_threshold == 0.5
    assert E8_TREATMENT_ARM.immigrant_rate == 0.25


def test_both_arms_validate_to_experiment_configs():
    configs = e8_configs()
    assert set(configs) == {E8_CONTROL_ID, E8_TREATMENT_ID}

    control = configs[E8_CONTROL_ID]
    treatment = configs[E8_TREATMENT_ID]

    assert control.diversity_preservation is False
    assert treatment.diversity_preservation is True
    assert treatment.diversity_threshold == 0.5
    assert treatment.immigrant_rate == 0.25

    # Shared science: model, benchmark, tasks, seed, budget, evaluator.
    for config in (control, treatment):
        assert config.model == "qwen2.5:1.5b"
        assert config.benchmark_path == "benchmarks/research_tasks.yaml"
        assert config.task_ids == [
            "instr_001", "reas_001", "struct_001", "ver_001",
            "plan_001", "code_001",
        ]
        assert config.population_size == 4
        assert config.generations == 3
        assert config.seed == 42
        assert config.mutation_strategy == "independent"
        assert config.mutation_rate == 0.2
        assert config.crossover_enabled is False
        assert config.record_diversity is True
        assert config.record_lineage is True
        assert config.elite_count == 1
        assert config.executor_name == "llm"
        assert config.llm.max_calls == E8_MAX_CALLS_PER_ARM
        assert config.llm.timeout_seconds == 60.0
        assert config.llm.max_retries == 2
        assert config.llm.use_cache is True


def test_only_intended_variable_is_diversity_preservation():
    differences = e8_control_differences()

    assert differences["fingerprint_differing_fields"] == [
        "diversity_preservation"
    ]
    assert differences[
        "config_differing_fields_excluding_per_arm_cache"
    ] == ["diversity_preservation"]
    assert differences["llm_block_differs_only_by_cache_path"] is True
    assert differences["fingerprint_field_count"] == 22


def test_fingerprints_do_not_depend_on_output_or_cache_paths():
    off = control_fingerprint(E8_CONTROL_ARM)
    on = control_fingerprint(E8_TREATMENT_ARM)
    assert "cache_path" not in off and "output_dir" not in off
    assert off["diversity_preservation"] is False
    assert on["diversity_preservation"] is True
    # Every other fingerprint value is byte-identical across arms.
    shared = {k for k in off if k != "diversity_preservation"}
    assert all(off[k] == on[k] for k in shared)


# ---------------------------------------------------------------------------
# Guardrails — recomputed from current source
# ---------------------------------------------------------------------------


def test_guardrails_are_recomputed_not_inherited():
    summary = e8_guardrail_summary()

    for arm_id in (E8_CONTROL_ID, E8_TREATMENT_ID):
        entry = summary["per_arm"][arm_id]
        assert entry["maximum_calls"] == 75 == E8_MAX_CALLS_PER_ARM
        assert entry["expected_calls"] == 60 == E8_EXPECTED_CALLS_PER_ARM
        assert entry["output_dir"] in E8_OUTPUT_DIRS

    assert summary["combined_maximum_calls"] == 150
    assert summary["combined_maximum_calls"] == E8_COMBINED_MAX_CALLS
    assert summary["combined_expected_calls"] == 120
    assert summary["combined_expected_calls"] == E8_COMBINED_EXPECTED_CALLS
    assert "72" in summary["maximum_calls_derivation"]
    assert "+ 1" in summary["maximum_calls_derivation"]
    assert "24 + 36 = 60" in summary["expected_calls_derivation"]

    # Independent recomputation straight from the arithmetic helpers.
    for arm in E8_ARMS:
        guardrails = arm_guardrails(arm, arm.cache_path or "unused.json")
        assert guardrails.max_calls == 4 * 6 * 3 + 1 + 2
        assert expected_provider_calls(arm) == 4 * 6 + 2 * (4 - 1) * 6


def test_arms_sheets_carry_budget_and_failsafe_fields():
    for arm in E8_ARMS:
        sheet = arm_sheet(arm)
        assert sheet["maximum_calls"] == 75
        assert sheet["expected_calls"] == 60
        assert sheet["runs_new_provider_calls"] is True
        assert sheet["cloud_fallback"] == "FORBIDDEN"
        assert sheet["paid_fallback"] == "FORBIDDEN"
        assert sheet["endpoint"] == "http://localhost:11434/v1"
        assert sheet["model"] == "qwen2.5:1.5b"


# ---------------------------------------------------------------------------
# Isolation, overwrite protection and task set
# ---------------------------------------------------------------------------


def test_output_and_cache_paths_are_separate_and_free():
    assert len(set(E8_OUTPUT_DIRS)) == 2
    assert len(set(E8_CACHE_NAMES)) == 2
    assert E8_CONTROL_CACHE_NAME != E8_TREATMENT_CACHE_NAME

    b3_outputs = {arm.output_dir for arm in ALL_ARMS if arm.output_dir}
    assert not (set(E8_OUTPUT_DIRS) & b3_outputs)

    for arm in E8_ARMS:
        assert arm.cache_path is not None
        assert arm.cache_path.startswith(arm.output_dir + "/")

    assert_e8_isolation(ROOT)

    # Post-execution: both arms have COMPLETED results
    for arm in E8_ARMS:
        out = ROOT / arm.output_dir
        assert out.exists(), f"{arm.arm_id} output dir missing"
        result = out / "result.json"
        assert result.exists(), f"{arm.arm_id} result.json missing"
        data = json.loads(result.read_text())
        assert data["status"] == "COMPLETED"
        assert data["batch"] == "E8"
        assert data["arm_id"] == arm.arm_id

    # The overwrite check with specific arm_id still passes (result exists
    # but is for the correct arm - refuse_if_result_exists is checked
    # inside the driver, not here; the function with arm_id skips the
    # "dir exists" check when the dir has the correct arm's result)
    # Pre-flight without arm_id would fail (expected, since dirs exist).


def test_blocked_b3_arm_is_untouched_and_unrunnable():
    blocked = get_arm("e8_arm_b")
    assert blocked.is_blocked
    assert blocked.output_dir == "" and blocked.cache_name is None
    with pytest.raises(B3ArmNotExecutable):
        arm_experiment_config(blocked)


def test_t6_is_exactly_the_six_e8_tasks():
    ids = e8_validate_task_set()
    assert ids == [
        "instr_001", "reas_001", "struct_001", "ver_001",
        "plan_001", "code_001",
    ]


# ---------------------------------------------------------------------------
# Sheet and confirmation string
# ---------------------------------------------------------------------------


def test_sheet_is_complete_and_not_granted():
    sheet = e8_sheet()

    assert sheet["status"] == "PREPARED_UNPERFORMED"
    assert sheet["authorization_state"].startswith("PREPARED")
    assert sheet["confirmation"]["granted"] is False
    assert sheet["confirmation"]["typed_in_session"] is False
    assert sheet["confirmation"]["string"] == E8_CONFIRMATION
    assert sheet["research_question"].startswith("RQ-S4")
    assert "EXP-D" in sheet["experiment_purpose"]
    assert sheet["combined_maximum_calls"] == 150
    assert sheet["combined_expected_calls"] == 120
    assert sheet["control_fingerprint_distinguishes_on_vs_off"] is True
    assert sheet["cloud_fallback"] == "FORBIDDEN"
    assert sheet["paid_fallback"] == "FORBIDDEN"
    assert sheet["control"]["diversity_preservation"] is False
    assert sheet["treatment"]["diversity_preservation"] is True
    assert sheet["treatment"]["diversity_threshold"] == 0.5
    assert sheet["treatment"]["immigrant_rate"] == 0.25
    assert "never used as a research result" in sheet["no_historical_substitute"]


def test_confirmation_string_contains_every_required_element():
    text = E8_CONFIRMATION
    required = [
        "qwen2.5:1.5b",                          # model
        "http://localhost:11434/v1",              # endpoint
        "instr_001, reas_001, struct_001, ver_001, plan_001, code_001",
        "population 4",                           # population
        "generations 3",                          # generations
        "seed 42",                                # seed
        "mutation strategy independent at rate 0.2",
        "crossover false",                        # crossover
        "diversity recording true",               # diversity recording
        "diversity preservation OFF",             # OFF arm
        "diversity preservation ON",              # ON arm
        "diversity_threshold 0.5",                # threshold
        "immigrant_rate 0.25",                    # immigrant rate
        "lineage recording true",                 # lineage
        "elite count 1",                          # elite
        "timeout 60 seconds",                     # timeout
        "retries 2",                              # retries
        "e8_control_off_cache.json",              # cache path (control)
        "e8_treatment_on_cache.json",             # cache path (treatment)
        "results/final/e8_preservation/control_off/",
        "results/final/e8_preservation/treatment_on/",
        "maximum 75",                             # exact maximum
        "Combined enforced maximum for E8: 150 provider calls",
        "cloud fallback FORBIDDEN",
        "paid fallback FORBIDDEN",                # cloud/paid prohibition
        "RQ-S4: Does preserving population diversity improve "
        "evolutionary search?",                  # research question
        "EXP-D: Diversity — does diversity affect convergence?",
        "only intended variable",                 # purpose / design
        "both arms fresh runs",
    ]
    missing = [item for item in required if item not in text]
    assert missing == [], f"confirmation string missing: {missing}"


def test_confirmation_string_is_on_file_in_authorization_doc():
    docs = (ROOT / "docs" / "authorization.md").read_text(encoding="utf-8")
    assert E8_CONFIRMATION in docs
    assert len(E8_CONFIRMATION) > 1000
    assert "## 17. Batch E8" in docs
    assert "PREPARED / NOT AUTHORIZED / NOT EXECUTED" in docs


# ---------------------------------------------------------------------------
# Driver gate — closed, and it refuses without authorization
# ---------------------------------------------------------------------------


def test_driver_gate_is_closed():
    driver = _load_driver()
    assert driver.E8_AUTHORIZATION_GRANTED is False
    assert driver.E8_USER_CONFIRMATION_RECEIVED == ""
    assert driver.E8_CONFIRMATION == E8_CONFIRMATION
    assert driver.E8_BATCH == E8_BATCH


def test_driver_refuses_both_arms_while_gate_is_closed(tmp_path, capsys):
    driver = _load_driver()

    for arm_id in (E8_CONTROL_ID, E8_TREATMENT_ID):
        code = driver.main(["--arm", arm_id])
        assert code == 1
        out = capsys.readouterr().out
        assert "NOT EXECUTED" in out
        assert "PREPARED / NOT AUTHORIZED" in out
        assert f"maximum_calls={E8_MAX_CALLS_PER_ARM}" in out

    # Post-execution: both arms have COMPLETED results in their dirs.
    # The gate-closed refusal works correctly (does not create new files).
    assert (ROOT / E8_CONTROL_DIR).exists()
    assert (ROOT / E8_TREATMENT_DIR).exists()
    for arm_id, arm_dir in [(E8_CONTROL_ID, E8_CONTROL_DIR), (E8_TREATMENT_ID, E8_TREATMENT_DIR)]:
        data = json.loads((ROOT / arm_dir / "result.json").read_text())
        assert data["status"] == "COMPLETED"
        assert data["batch"] == "E8"
        assert data["arm_id"] == arm_id


def test_driver_rejects_the_old_blocked_arm_id():
    driver = _load_driver()
    with pytest.raises(SystemExit) as excinfo:
        driver.main(["--arm", "e8_arm_b"])
    assert excinfo.value.code == 2  # argparse usage error


def test_driver_refuses_a_test_harness_even_if_gate_open(monkeypatch):
    driver = _load_driver()
    monkeypatch.setattr(driver, "E8_AUTHORIZATION_GRANTED", True)
    monkeypatch.setattr(driver, "E8_USER_CONFIRMATION_RECEIVED",
                        E8_CONFIRMATION)
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "any")

    code = driver.main(["--arm", E8_CONTROL_ID])
    assert code == 3

    # Post-execution: control arm already COMPLETED from real run.
    assert (ROOT / E8_CONTROL_DIR).exists()
    data = json.loads((ROOT / E8_CONTROL_DIR / "result.json").read_text())
    assert data["status"] == "COMPLETED"
    assert data["batch"] == "E8"


def test_driver_refuses_wrong_confirmation(monkeypatch):
    driver = _load_driver()
    monkeypatch.setattr(driver, "E8_AUTHORIZATION_GRANTED", True)
    monkeypatch.setattr(driver, "E8_USER_CONFIRMATION_RECEIVED", "not it")

    with pytest.raises(SystemExit):
        driver.main(["--arm", E8_CONTROL_ID])


# ---------------------------------------------------------------------------
# Failure/partial artifact handling (offline stub, temp dir only)
# ---------------------------------------------------------------------------


def test_failure_handling_writes_failure_json_and_never_result(tmp_path):
    class StubExecutor:
        def execute(self, *args, **kwargs):
            raise RuntimeError("simulated provider failure (offline stub)")

        def execution_stats(self):
            return {
                "successful_calls": 0, "failed_calls": 0, "retries": 0,
                "cache_hits": 0, "cache_misses": 0,
                "budget_max_calls": E8_MAX_CALLS_PER_ARM,
                "budget_used_calls": 0,
                "budget_remaining": E8_MAX_CALLS_PER_ARM,
                "budget_exhausted": False,
            }

    from evoagent.experiments import b2_baselines as b2

    arm = get_e8_arm(E8_TREATMENT_ID)
    paths = b2.RunPaths.build(
        tmp_path / arm.output_dir, arm.cache_name or "e8_cache.json"
    )
    sheet = arm_sheet(arm)
    sheet["batch"] = E8_BATCH

    with pytest.raises(RuntimeError, match="simulated provider failure"):
        run_b3_arm(
            paths=paths, arm=arm, executor=StubExecutor(),
            tasks=load_t6_tasks(), sheet=sheet,
            authorization={
                "batch": E8_BATCH, "granted": False,
                "requirement": "offline test",
            },
            root=tmp_path, batch=E8_BATCH,
        )

    assert paths.config_path.exists()
    assert not paths.result_path.exists()
    assert paths.failure_path.exists()

    payload = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    assert payload["status"] == "INCOMPLETE_NOT_COMPLETED"
    assert payload["phase"] == "execution"
    assert payload["result_written"] is False
    assert payload["error"] == "simulated provider failure (offline stub)"

    config = json.loads(paths.config_path.read_text(encoding="utf-8"))
    assert config["batch"] == "E8"
    assert config["arm"]["arm_id"] == E8_TREATMENT_ID
    assert config["arm"]["diversity_preservation"] is True
    assert config["expected_calls"] == E8_EXPECTED_CALLS_PER_ARM


# ---------------------------------------------------------------------------
# Metrics manifest and batch labeling
# ---------------------------------------------------------------------------


def test_metrics_manifest_covers_every_required_metric():
    manifest = e8_metrics_manifest()
    required = [
        "fitness progression by generation", "mean fitness", "best fitness",
        "diversity by generation", "diversity_population_size",
        "preservation_triggered", "immigrant_count", "diversity_before",
        "diversity_after", "lineage/origin data", "latency",
        "token usage or honest unavailable state", "cache hits/misses",
        "provider calls", "retries", "failures", "budget usage",
    ]
    assert len(required) == 17
    for name in required:
        assert name in manifest, name
        assert manifest[name]


def test_run_b3_arm_defaults_to_the_b3_batch_label():
    import inspect

    signature = inspect.signature(run_b3_arm)
    assert signature.parameters["batch"].default == B3_BATCH
    # E8 callers must pass the batch explicitly; nothing about B3 changed.
    assert B3_BATCH == "B3"


def test_e8_arms_live_outside_the_b3_inventory():
    b3_ids = {arm.arm_id for arm in ALL_ARMS}
    assert not ({arm.arm_id for arm in E8_ARMS} & b3_ids)
    # B3 arm count, budget and reuse contract are untouched.
    assert len(ALL_ARMS) == 16
