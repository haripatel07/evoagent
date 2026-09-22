import json

import pytest

from evoagent.agents.executor import (
    AgentExecutionResult,
    AgentExecutor,
)
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.pilot import (
    PILOT_BENCHMARK_PATH,
    PILOT_GENERATIONS,
    PILOT_MAX_CALLS,
    PILOT_MAX_RETRIES,
    PILOT_MODEL_DEFAULT,
    PILOT_POPULATION_SIZE,
    PILOT_RESULT_DIR,
    PILOT_RETRY_DELAY_SECONDS,
    PILOT_SEED,
    PILOT_TASK_ID,
    PILOT_TIMEOUT_SECONDS,
    PILOT_USE_CACHE,
    PilotError,
    build_pilot_config,
    build_pilot_guardrails,
    ensure_loopback_provider,
    prepare_pilot,
    run_pilot_experiment,
    select_pilot_task,
)
from evoagent.experiments.runner import ExperimentRunner
from evoagent.llm.client import LLMClient
from evoagent.llm.config import LLMExecutionConfig, LLMSettings


class StubLLMClient(LLMClient):
    def __init__(self, output: str = "14") -> None:
        self.output = output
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
        return self.output


class RecordingExecutor(AgentExecutor):
    def __init__(self) -> None:
        self.executions = 0

    def execute(self, agent_id, genome, task) -> AgentExecutionResult:
        self.executions += 1
        return AgentExecutionResult(
            agent_id=agent_id,
            task_id=task.id,
            output=task.expected_output,
            success=True,
        )


def test_pilot_config_matches_authorization_sheet():
    config = build_pilot_config()

    assert config.executor_name == "llm"
    assert config.population_size == PILOT_POPULATION_SIZE
    assert config.generations == PILOT_GENERATIONS
    assert config.seed == PILOT_SEED
    assert config.model == PILOT_MODEL_DEFAULT
    assert config.benchmark_path == PILOT_BENCHMARK_PATH
    assert config.task_ids == [PILOT_TASK_ID]
    assert config.record_best_genomes is True


def test_pilot_guardrails_match_authorization_sheet():
    llm = build_pilot_guardrails()

    assert llm.max_calls == PILOT_MAX_CALLS
    assert llm.max_retries == PILOT_MAX_RETRIES
    assert llm.retry_delay_seconds == PILOT_RETRY_DELAY_SECONDS
    assert llm.use_cache is PILOT_USE_CACHE
    assert llm.cache_path is None
    assert llm.timeout_seconds == PILOT_TIMEOUT_SECONDS


def test_select_pilot_task_returns_expected_arithmetic_task():
    tasks = load_benchmark(PILOT_BENCHMARK_PATH)
    task = select_pilot_task(tasks)

    assert task.id == PILOT_TASK_ID
    assert task.category == "arithmetic"
    assert task.expected_output == "14"
    assert task.input == "What is the output of: print(2 + 3 * 4)?"


def test_select_pilot_task_rejects_missing_task():
    other = load_benchmark(PILOT_BENCHMARK_PATH)
    other = [task for task in other if task.id != PILOT_TASK_ID]

    with pytest.raises(PilotError):
        select_pilot_task(other)


def test_loopback_provider_allows_local_and_rejects_cloud():
    ensure_loopback_provider("http://localhost:11434/v1")
    ensure_loopback_provider("http://127.0.0.1:20128/v1")

    for bad in (
        "https://api.openai.com/v1",
        "https://integrate.api.nvidia.com/v1",
        "https://example.com/v1",
    ):
        with pytest.raises(PilotError):
            ensure_loopback_provider(bad)


def test_prepare_writes_config_without_any_call(tmp_path):
    config = prepare_pilot(result_dir=tmp_path)

    assert config["status"] == "prepared_no_calls"
    assert config["pilot"] == "phase12_opencode_pilot"
    assert config["task_ids"] == [PILOT_TASK_ID]
    assert config["task_expected_output"] == "14"
    assert config["cloud_or_paid_fallback"] == "forbidden"

    config_path = tmp_path / "config.json"
    assert config_path.exists()
    saved = json.loads(config_path.read_text(encoding="utf-8"))
    assert saved["status"] == "prepared_no_calls"
    assert saved["config"]["pop"] == PILOT_POPULATION_SIZE
    assert saved["config"]["budget_max"] == PILOT_MAX_CALLS
    assert saved["config"]["cache_enabled"] is False

    assert not (tmp_path / "result.json").exists()


def test_unauthorized_run_writes_honest_stop(tmp_path):
    with pytest.raises(PilotError) as excinfo:
        run_pilot_experiment(result_dir=tmp_path, authorized=False)

    assert "authorization" in str(excinfo.value).lower()

    result_path = tmp_path / "result.json"
    assert result_path.exists()
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result["execution"] == "STOPPED_BEFORE_CALLS"
    assert result["reason"] == "execution_not_authorized"
    assert result["calls_attempted"] == 0
    assert result["calls_successful"] == 0
    assert result["fitness_recorded"] is False


def test_authorized_run_with_recording_executor_executes_exactly_two_calls(
    tmp_path,
):
    executor = RecordingExecutor()

    result = run_pilot_experiment(
        result_dir=tmp_path,
        executor=executor,
        authorized=True,
    )

    assert result is not None
    assert result.best_fitness == 1.0
    assert len(result.generations) == 1
    assert executor.executions == 2

    metadata = result.metadata or {}
    assert metadata["experiment"] == "phase12_opencode_pilot"
    assert metadata["configuration"]["task_count"] == 1
    assert metadata["configuration"]["task_ids"] == [PILOT_TASK_ID]
    assert metadata["authorization"]["granted"] is True
    assert len(metadata["best_genomes"]) == 1

    result_path = tmp_path / "result.json"
    assert result_path.exists()
    saved = json.loads(result_path.read_text(encoding="utf-8"))
    assert saved["metadata"]["status"] == "COMPLETED"


def test_authorized_run_with_llm_executor_stays_within_budget(tmp_path):
    client = StubLLMClient(output="14")
    executor = LLMExecutor(
        client=client,
        settings=LLMSettings(
            base_url="http://localhost:11434/v1",
            timeout_seconds=30.0,
        ),
        execution=build_pilot_guardrails(),
    )

    result = run_pilot_experiment(
        result_dir=tmp_path,
        executor=executor,
        model="qwen2.5:1.5b",
        authorized=True,
    )

    assert result is not None
    assert result.best_fitness == 1.0

    stats = (result.metadata or {}).get("llm_execution", {})
    assert stats["successful_calls"] == 3
    assert stats["failed_calls"] == 0
    assert stats["cache_hits"] == 0
    assert stats["budget_used_calls"] == 3
    assert stats["budget_max_calls"] == PILOT_MAX_CALLS
    assert stats["budget_exhausted"] is False
    assert client.calls == 3


def test_authorized_run_rejects_cloud_provider_via_injected_executor(tmp_path):
    cloud_executor = LLMExecutor(
        client=StubLLMClient(output="14"),
        settings=LLMSettings(
            base_url="https://api.openai.com/v1",
            timeout_seconds=30.0,
        ),
        execution=build_pilot_guardrails(),
    )

    with pytest.raises(PilotError):
        run_pilot_experiment(
            result_dir=tmp_path,
            executor=cloud_executor,
            model="gpt-4o-mini",
            authorized=True,
        )


def test_runner_task_ids_filter_runs_only_the_pilot_task(tmp_path):
    config = ExperimentConfig(
        population_size=PILOT_POPULATION_SIZE,
        generations=PILOT_GENERATIONS,
        seed=PILOT_SEED,
        benchmark_path=PILOT_BENCHMARK_PATH,
        task_ids=[PILOT_TASK_ID],
    )

    result = ExperimentRunner(config, executor=RecordingExecutor()).run()

    assert len(result.generations) == 1
    assert result.generations[0].best_fitness == 1.0


def test_runner_task_ids_rejects_unknown_task_before_execution(tmp_path):
    config = ExperimentConfig(
        population_size=2,
        generations=1,
        benchmark_path=PILOT_BENCHMARK_PATH,
        task_ids=["does_not_exist"],
    )

    with pytest.raises(ValueError):
        ExperimentRunner(config, executor=RecordingExecutor()).run()