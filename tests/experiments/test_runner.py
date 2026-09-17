from pathlib import Path

import pytest

from evoagent.agents.executor import (
    AgentExecutionResult,
    AgentExecutor,
)
from evoagent.agents.mock_executor import MockExecutor
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.runner import ExperimentRunner
from evoagent.llm.config import LLMExecutionConfig


class RecordingExecutor(AgentExecutor):
    def __init__(self) -> None:
        self.executions = 0

    def execute(
        self,
        agent_id: str,
        genome,
        task,
    ) -> AgentExecutionResult:
        self.executions += 1
        return AgentExecutionResult(
            agent_id=agent_id,
            task_id=task.id,
            output=task.expected_output,
            success=True,
        )


def test_experiment_runner_produces_result():
    config = ExperimentConfig(
        population_size=5,
        generations=3,
        mutation_rate=0.2,
        tournament_size=2,
        seed=42,
    )

    runner = ExperimentRunner(config)

    result = runner.run()

    assert len(result.generations) == 3

    for generation in result.generations:
        assert 0.0 <= generation.best_fitness <= 1.0
        assert 0.0 <= generation.average_fitness <= 1.0


def test_experiment_result_can_be_saved(tmp_path: Path):
    config = ExperimentConfig(
        population_size=5,
        generations=2,
        seed=42,
    )

    runner = ExperimentRunner(config)

    result = runner.run()

    output_path = tmp_path / "result.json"

    runner.save_result(
        result,
        output_path,
    )

    assert output_path.exists()
    assert output_path.read_text(encoding="utf-8")


def test_experiment_config_defaults_to_mock_executor():
    config = ExperimentConfig()

    assert config.executor_name == "mock"


def test_experiment_config_accepts_llm_sub_config():
    config = ExperimentConfig(
        executor_name="llm",
        llm=LLMExecutionConfig(
            max_calls=5,
            max_retries=2,
            use_cache=True,
        ),
    )

    assert config.executor_name == "llm"
    assert config.llm.max_calls == 5
    assert config.llm.max_retries == 2
    assert config.llm.use_cache is True


def test_experiment_config_llm_defaults_match_execution_guardrails():
    config = ExperimentConfig()

    assert config.llm.max_calls is None
    assert config.llm.max_retries == 0
    assert config.llm.use_cache is False


def test_runner_records_used_executor():
    config = ExperimentConfig(
        population_size=5,
        generations=2,
        seed=42,
    )

    runner = ExperimentRunner(config)

    runner.run()

    assert isinstance(runner.used_executor, MockExecutor)


def test_runner_records_injected_executor():
    config = ExperimentConfig(
        population_size=5,
        generations=2,
        seed=42,
    )

    executor = RecordingExecutor()

    runner = ExperimentRunner(config, executor=executor)

    runner.run()

    assert runner.used_executor is executor


def test_experiment_config_rejects_unknown_executor():
    with pytest.raises(ValueError):
        ExperimentConfig(executor_name="unknown")


def test_runner_uses_injected_executor():
    config = ExperimentConfig(
        population_size=5,
        generations=2,
        seed=42,
    )

    executor = RecordingExecutor()

    runner = ExperimentRunner(config, executor=executor)

    result = runner.run()

    assert executor.executions == 2 * 5 * 5
    assert len(result.generations) == 2


def test_experiment_config_defaults_do_not_record_evaluations():
    config = ExperimentConfig()

    assert config.record_evaluations is False


def test_runner_does_not_record_evaluations_by_default():
    config = ExperimentConfig(
        population_size=5,
        generations=2,
        seed=42,
    )

    result = ExperimentRunner(config).run()

    for generation in result.generations:
        assert generation.evaluations is None


def test_runner_passes_record_evaluations_through_to_engine():
    config = ExperimentConfig(
        population_size=5,
        generations=2,
        seed=42,
        record_evaluations=True,
    )

    result = ExperimentRunner(config).run()

    for generation in result.generations:
        assert generation.evaluations is not None
        assert len(generation.evaluations) == 5
