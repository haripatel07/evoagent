"""E8 readiness: preservation config surface + engine wiring — offline only.

Covers the configuration half of diversity preservation:
ExperimentConfig / ResearchExperimentConfig fields and validation, the
representation of the future E8 arm-B configuration, its budget against
the B3 planning assumptions, and the fact that every existing B3 arm stays
preservation-OFF with an unchanged control fingerprint.

E8 status here: IMPLEMENTED + TESTED / EMPIRICALLY UNVERIFIED.
Nothing in this file executes an experiment: no provider, no network,
no model pulls.
"""

import json
from pathlib import Path

import pytest

from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.experiments import b3_batch as b3
from evoagent.experiments.b3_batch import (
    B3A_EXCLUDED_ARM_IDS,
    B3A_GROUP_A_ARM_IDS,
    B3A_GROUP_B_ARM_IDS,
    B3ArmNotExecutable,
    BENCHMARK_PATH,
    T6_TASK_IDS,
    _build_engine,
    arm_experiment_config,
    arm_guardrails,
    arm_group,
    arm_sheet,
    control_fingerprint,
    expected_provider_calls,
    get_arm,
    validate_all_arms,
)
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.research import ResearchExperimentConfig
from evoagent.experiments.runner import ExperimentRunner

ROOT = Path(__file__).resolve().parents[2]

# The exact future E8 arm-B configuration from the B3 plan.
E8_ARM_B = {
    "population_size": 4,
    "generations": 3,
    "seed": 42,
    "mutation_strategy": "independent",
    "mutation_rate": 0.2,
    "crossover_enabled": False,
    "record_diversity": True,
    "diversity_preservation": True,
    "diversity_threshold": 0.5,
    "immigrant_rate": 0.25,
    "record_lineage": True,
    "elite_count": 1,
    "tournament_size": 3,
    "temperature_min": 0.0,
    "temperature_max": 1.0,
    "model": b3.MODEL,
    "executor_name": "llm",
    "benchmark_path": BENCHMARK_PATH,
    "task_ids": list(T6_TASK_IDS),
}

FIXED_GENES = {
    "planning_strategy": "direct",
    "reasoning_strategy": "structured",
    "verification_strategy": "none",
    "temperature": 0.5,
}


# ---------------------------------------------------------------------------
# Configuration fields and validation
# ---------------------------------------------------------------------------


def test_experiment_config_defaults_keep_preservation_off():
    config = ExperimentConfig()

    assert config.diversity_preservation is False
    assert config.diversity_threshold == 0.5
    assert config.immigrant_rate == 0.25


def test_research_config_defaults_keep_preservation_off():
    config = ResearchExperimentConfig()

    assert config.diversity_preservation is False
    assert config.diversity_threshold == 0.5
    assert config.immigrant_rate == 0.25


def test_invalid_threshold_and_rate_are_rejected_by_config():
    with pytest.raises(ValueError):
        ExperimentConfig(diversity_threshold=1.5)
    with pytest.raises(ValueError):
        ExperimentConfig(diversity_threshold=-0.01)
    with pytest.raises(ValueError):
        ExperimentConfig(immigrant_rate=1.5)
    with pytest.raises(ValueError):
        ExperimentConfig(immigrant_rate=-0.01)
    with pytest.raises(ValueError):
        ResearchExperimentConfig(diversity_threshold=2.0)
    with pytest.raises(ValueError):
        ResearchExperimentConfig(immigrant_rate=-0.2)


def test_configuration_metadata_is_recordable():
    config = ExperimentConfig(**{
        key: value for key, value in E8_ARM_B.items()
        if key != "executor_name"
    })

    dump = config.model_dump()
    assert dump["diversity_preservation"] is True
    assert dump["diversity_threshold"] == 0.5
    assert dump["immigrant_rate"] == 0.25


# ---------------------------------------------------------------------------
# The future E8 configuration can be represented (but never executed here)
# ---------------------------------------------------------------------------


def test_e8_arm_b_configuration_is_representable():
    arm = get_arm("e8_arm_b")

    config = ExperimentConfig(
        **E8_ARM_B,
        llm=arm_guardrails(arm, "results/final/e8_preservation/arm_b/x.json"),
    )

    assert config.diversity_preservation is True
    assert config.diversity_threshold == 0.5
    assert config.immigrant_rate == 0.25
    assert config.population_size == 4
    assert config.generations == 3
    assert config.seed == 42
    assert config.task_ids == list(T6_TASK_IDS)
    assert config.record_diversity is True
    assert config.record_lineage is True
    assert config.elite_count == 1
    assert config.llm.max_calls == 75


def test_e8_arm_b_engine_wiring_carries_preservation():
    """Construction only: no evaluation, no provider, no file writes."""

    arm = get_arm("e8_arm_b")
    config = ExperimentConfig(
        **E8_ARM_B,
        llm=arm_guardrails(arm, "results/final/e8_preservation/arm_b/x.json"),
    )

    engine = _build_engine(arm, config, MockExecutor())

    assert engine.diversity_preservation is True
    assert engine.diversity_threshold == 0.5
    assert engine.immigrant_rate == 0.25
    assert engine.immigrant_factory_builder is not None


def test_e8_arm_b_still_fails_closed_for_execution():
    arm = get_arm("e8_arm_b")

    # The arm may not be built or run without a fresh authorization.
    with pytest.raises(B3ArmNotExecutable):
        arm_experiment_config(arm)

    sheet = arm_sheet(arm)
    assert sheet["status"] == "blocked"
    assert sheet["maximum_calls"] == 0
    assert sheet["expected_calls"] == 0
    assert sheet["runs_new_provider_calls"] is False
    assert sheet["diversity_preservation"] is True
    assert sheet["diversity_threshold"] == 0.5
    assert sheet["immigrant_rate"] == 0.25
    assert "fails closed" in sheet["blocked_reason"].lower()
    assert "EMPIRICALLY UNVERIFIED" in sheet["blocked_reason"]
    assert arm.output_dir == "" and arm.cache_name is None


def test_e8_arm_a_stays_a_reuse_of_the_off_control():
    arm = get_arm("e8_arm_a")

    assert arm.is_reused
    assert arm.diversity_preservation is False
    assert arm_group(arm) == "excluded"
    assert b3.reuse_source_result_path(arm).endswith(
        "results/final/e5_mutation_arms/arm_b_rate_0_2/result.json"
    )


def test_e8_budget_fits_the_b3_planning_assumptions():
    arm = get_arm("e8_arm_b")

    guardrails = arm_guardrails(arm, "unused.json")
    assert guardrails.max_calls == 75          # base rule: 4 x 6 x 3 + 1 + 2
    assert expected_provider_calls(arm) == 60  # 24 + 2 x 3 x 6
    # Same per-arm ceiling as every other B3 arm; immigrants are evaluated
    # inside population x tasks x generations, so nothing is added.
    assert guardrails.max_calls <= 75

    # E8 is excluded from B3A: adding it later cannot touch the 685.
    assert "e8_arm_b" not in B3A_GROUP_A_ARM_IDS
    assert "e8_arm_b" not in B3A_GROUP_B_ARM_IDS
    assert set(B3A_EXCLUDED_ARM_IDS) == {"e8_arm_a", "e8_arm_b"}
    assert arm_group(arm) == "excluded"


# ---------------------------------------------------------------------------
# End-to-end wiring through ExperimentConfig -> ExperimentRunner (mock only)
# ---------------------------------------------------------------------------


def test_experiment_runner_wires_preservation_from_config():
    config = ExperimentConfig(
        population_size=4,
        generations=3,
        seed=42,
        mutation_rate=0.0,
        elite_count=1,
        record_diversity=True,
        record_lineage=True,
        diversity_preservation=True,
        diversity_threshold=0.5,
        immigrant_rate=0.25,
        frozen_genes=FIXED_GENES,
        benchmark_path="benchmarks/review1_tasks.yaml",
        executor_name="mock",
    )

    result = ExperimentRunner(config, executor=MockExecutor()).run()

    assert len(result.generations) == 3
    first = result.generations[1]
    assert first.preservation_triggered is True
    assert first.immigrant_count == 1
    assert first.diversity_before == 0.25
    assert any(
        record.origin == "immigrant" for record in first.lineage
    )
    # Metadata is present for every generation after the initial one.
    for generation in result.generations[1:]:
        assert generation.preservation_triggered is not None
        assert generation.immigrant_count is not None


def test_experiment_runner_without_preservation_records_nothing_new():
    config = ExperimentConfig(
        population_size=4,
        generations=3,
        seed=42,
        record_diversity=True,
        record_lineage=True,
        benchmark_path="benchmarks/review1_tasks.yaml",
        executor_name="mock",
    )

    result = ExperimentRunner(config, executor=MockExecutor()).run()

    for generation in result.generations:
        dump = generation.model_dump(exclude_none=True)
        for key in (
            "preservation_triggered",
            "immigrant_count",
            "diversity_before",
            "diversity_after",
        ):
            assert key not in dump


# ---------------------------------------------------------------------------
# Regression: existing E1/E2/B3 behavior is unchanged with preservation off
# ---------------------------------------------------------------------------


def test_every_runnable_b3_arm_stays_preservation_off():
    configs = validate_all_arms()
    assert len(configs) == 15  # 9 executable + 6 reuse arms

    for arm_id, config in configs.items():
        arm = get_arm(arm_id)
        assert config.diversity_preservation is False, arm_id
        assert config.diversity_threshold == 0.5, arm_id
        assert config.immigrant_rate == 0.25, arm_id
        assert arm.diversity_preservation is False, arm_id


def test_control_fingerprint_contract_is_unchanged():
    fingerprint = control_fingerprint(get_arm("e5_arm_b"))

    assert len(fingerprint) == 22
    assert fingerprint["diversity_preservation"] is False
    # The added knobs are arm-level parameters, never part of the reuse
    # fingerprint: 22 fields exactly, as §14/§16 recorded them.
    assert "diversity_threshold" not in fingerprint
    assert "immigrant_rate" not in fingerprint


def test_historical_control_artifact_still_matches_the_fingerprint():
    path = ROOT / "results/final/e5_mutation_arms/arm_b_rate_0_2/result.json"
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert payload["status"] == "COMPLETED"
    assert payload["control_fingerprint"] == control_fingerprint(
        get_arm("e5_arm_b")
    )
    # A historical artifact must never gain preservation fields.
    assert payload["configuration"]["diversity_preservation"] is False
    for generation in payload["fitness_progression"]:
        assert "preservation_triggered" not in generation
        assert "immigrant_count" not in generation
