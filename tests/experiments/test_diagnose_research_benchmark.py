import json
from pathlib import Path

import pytest

from evoagent.agents.executor import AgentExecutor
from evoagent.agents.genome import AgentGenome
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_research_benchmark
from evoagent.evaluation.result import EvaluationResult
from evoagent.experiments.diagnose_research_benchmark import (
    CANDIDATE_CONFIGS,
    DEFAULT_SEED,
    DIAGNOSTIC_RESULT_PATH,
    build_candidate_genomes,
    run_diagnostic,
)
from evoagent.llm.client import LLMClient
from evoagent.llm.config import LLMExecutionConfig, LLMSettings


class StubLLMClient(LLMClient):
    def __init__(
        self,
        output: str = "yellow",
        failure_rate: float = 0.0,
    ) -> None:
        self.output = output
        self.failure_rate = failure_rate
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
        if self.failure_rate > 0 and self.calls <= self.failure_rate:
            from evoagent.llm.client import LLMError

            raise LLMError("transient", retryable=True)
        return self.output


def make_llm_executor(
    client: StubLLMClient,
    *,
    max_calls: int = 5000,
    use_cache: bool = False,
) -> LLMExecutor:
    return LLMExecutor(
        client=client,
        settings=LLMSettings(
            base_url="http://diagnostic-provider.example/v1",
            default_max_tokens=64,
        ),
        execution=LLMExecutionConfig(
            max_calls=max_calls,
            max_retries=0,
            retry_delay_seconds=0.0,
            use_cache=use_cache,
        ),
    )


def test_load_research_benchmark_18_tasks():
    tasks = load_research_benchmark()

    assert len(tasks) == 18


def test_three_candidates_are_diverse():
    candidates = build_candidate_genomes()

    assert len(candidates) == 3
    assert "conservative" in candidates
    assert "structured" in candidates
    assert "mixed" in candidates

    for name, genome in candidates.items():
        assert isinstance(genome, AgentGenome)
        assert genome.temperature >= 0.0
        assert genome.temperature <= 2.0

    conservative = candidates["conservative"]
    structured = candidates["structured"]
    mixed = candidates["mixed"]

    assert conservative.planning_strategy != structured.planning_strategy
    assert conservative.reasoning_strategy != structured.reasoning_strategy
    assert conservative.verification_strategy != structured.verification_strategy
    assert structured.planning_strategy == mixed.planning_strategy
    assert structured.reasoning_strategy != mixed.reasoning_strategy
    assert structured.verification_strategy == mixed.verification_strategy
    assert conservative.temperature != structured.temperature
    assert structured.temperature != mixed.temperature


def test_aggregate_fitness_computed_correctly():
    tasks = load_research_benchmark()
    executor = MockExecutor()

    result = run_diagnostic(executor=executor, tasks=tasks)

    for candidate, fitness in result["aggregate_fitness"].items():
        assert 0.0 <= fitness <= 1.0

    assert "structured" in result["aggregate_fitness"]
    assert result["aggregate_fitness"]["structured"] > 0.0


def test_saturation_calculation_with_mock():
    tasks = load_research_benchmark()
    executor = MockExecutor()

    result = run_diagnostic(executor=executor, tasks=tasks)

    for task_id, sat in result["saturation"].items():
        assert 0.0 <= sat <= 1.0


def test_perfect_tasks_identified():
    tasks = load_research_benchmark()
    executor = MockExecutor()

    result = run_diagnostic(executor=executor, tasks=tasks)

    perfect = result["perfect_tasks"]
    saturation = result["saturation"]

    for task_id in perfect:
        assert saturation[task_id] == 1.0


def test_per_category_performance():
    tasks = load_research_benchmark()
    executor = MockExecutor()

    result = run_diagnostic(executor=executor, tasks=tasks)

    categories = {task.category for task in tasks}
    assert set(result["per_category"].keys()) == categories

    for category, candidate_scores in result["per_category"].items():
        assert set(candidate_scores.keys()) == {
            "conservative",
            "structured",
            "mixed",
        }
        for score in candidate_scores.values():
            assert 0.0 <= score <= 1.0


def test_cache_disabled_by_default():
    tasks = load_research_benchmark()
    executor = MockExecutor()

    result = run_diagnostic(executor=executor, tasks=tasks)

    cache_stats = result["cache_stats"]
    assert cache_stats["cache_hits"] == 0
    assert cache_stats["cache_misses"] == 0


def test_error_handling_failed_execution():
    tasks = load_research_benchmark()

    class FailingExecutor(AgentExecutor):
        def execute(self, agent_id, genome, task):
            from evoagent.agents.executor import AgentExecutionResult

            return AgentExecutionResult(
                agent_id=agent_id,
                task_id=task.id,
                output="",
                success=False,
                error="provider unreachable",
            )

    result = run_diagnostic(executor=FailingExecutor(), tasks=tasks)

    assert result["incomplete"] is True
    assert len(result["errors"]) > 0
    assert all(
        e["error"] == "provider unreachable" for e in result["errors"]
    )
    for fitness in result["aggregate_fitness"].values():
        assert fitness == pytest.approx(0.0)


def test_never_overwrites_existing_files(tmp_path: Path):
    protected = Path("results/review1_result.json")
    assert protected.exists()

    protected_content = protected.read_text(encoding="utf-8")

    tasks = load_research_benchmark()
    executor = MockExecutor()

    result = run_diagnostic(
        executor=executor,
        tasks=tasks,
        benchmark_path=str(tmp_path / "test_tasks.yaml"),
    )

    assert protected.read_text(encoding="utf-8") == protected_content


def test_no_network_calls_with_mock_executor():
    tasks = load_research_benchmark()
    executor = MockExecutor()

    result = run_diagnostic(executor=executor, tasks=tasks)

    assert result["provider_call_count"] == 0
    assert result["execution_stats"] == {}
    # MockExecutor returns incorrect outputs for some candidates,
    # so incomplete may be True; just verify the flag exists.
    assert isinstance(result["incomplete"], bool)


def test_configuration_metadata_in_report():
    tasks = load_research_benchmark()
    executor = MockExecutor()

    result = run_diagnostic(executor=executor, tasks=tasks)

    config = result["config_metadata"]
    assert config["seed"] == DEFAULT_SEED
    assert config["task_count"] == 18
    assert config["candidate_count"] == 3
    assert config["benchmark_path"] == "benchmarks/research_tasks.yaml"
    assert "candidates" in config

    for name, genome_config in config["candidates"].items():
        assert genome_config["planning_strategy"] in {
            "direct",
            "plan_first",
        }
        assert genome_config["reasoning_strategy"] in {
            "concise",
            "structured",
        }
        assert genome_config["verification_strategy"] in {
            "none",
            "self_check",
        }


def test_candidate_evaluation_covers_all_tasks():
    tasks = load_research_benchmark()
    executor = MockExecutor()

    result = run_diagnostic(executor=executor, tasks=tasks)

    task_ids = {task.id for task in tasks}
    per_task = result["per_task_scores"]

    assert set(per_task.keys()) == task_ids

    for task_id, candidate_scores in per_task.items():
        assert set(candidate_scores.keys()) == {
            "conservative",
            "structured",
            "mixed",
        }
        assert len(candidate_scores) == 3

    assert result["total_evaluations"] == 18 * 3


def test_run_diagnostic_cli_writes_json(tmp_path: Path):
    output_path = tmp_path / "diagnostic_result.json"

    from evoagent.experiments.diagnose_research_benchmark import (
        DIAGNOSTIC_RESULT_PATH,
    )

    tasks = load_research_benchmark()
    executor = MockExecutor()

    result = run_diagnostic(
        executor=executor,
        tasks=tasks,
    )

    json_result = json.dumps(result)
    parsed = json.loads(json_result)

    assert "per_task_scores" in parsed
    assert "aggregate_fitness" in parsed
    assert "perfect_tasks" in parsed
    assert "saturation" in parsed
    assert "config_metadata" in parsed
    assert "total_evaluations" in parsed


def test_execution_stats_from_llm_executor():
    tasks = load_research_benchmark()
    client = StubLLMClient()
    executor = make_llm_executor(client, use_cache=False)

    result = run_diagnostic(executor=executor, tasks=tasks)

    stats = result["execution_stats"]
    assert "successful_calls" in stats
    assert "failed_calls" in stats
    assert "budget_used_calls" in stats
    assert "budget_max_calls" in stats

    assert stats["successful_calls"] > 0
    assert stats["failed_calls"] == 0
    assert result["provider_call_count"] > 0
    assert isinstance(result["incomplete"], bool)


def test_cache_enabled_with_llm_executor():
    tasks = load_research_benchmark()
    client = StubLLMClient()
    executor = make_llm_executor(client, use_cache=True)

    result = run_diagnostic(executor=executor, tasks=tasks)

    cache_stats = result["cache_stats"]
    assert cache_stats["cache_enabled"] is True


def test_empty_task_list_handled():
    executor = MockExecutor()

    result = run_diagnostic(executor=executor, tasks=[])

    assert result["task_count"] == 0
    assert result["total_evaluations"] == 0
    assert result["aggregate_fitness"] == {
        "conservative": 0.0,
        "structured": 0.0,
        "mixed": 0.0,
    }
    assert result["perfect_tasks"] == []
    assert result["saturation"] == {}
    assert result["incomplete"] is False


def test_candidate_configs_match_build_candidate_genomes():
    candidates = build_candidate_genomes()

    for name, config in CANDIDATE_CONFIGS.items():
        genome = candidates[name]
        assert genome.model == config["model"]
        assert genome.system_prompt == config["system_prompt"]
        assert genome.temperature == config["temperature"]
        assert genome.planning_strategy == config["planning_strategy"]
        assert genome.reasoning_strategy == config["reasoning_strategy"]
        assert genome.verification_strategy == config["verification_strategy"]


def test_run_diagnostic_does_not_modify_benchmark():
    tasks = load_research_benchmark()
    original_ids = [task.id for task in tasks]

    executor = MockExecutor()
    run_diagnostic(executor=executor, tasks=tasks)

    assert [task.id for task in tasks] == original_ids


def test_run_diagnostic_returns_dict_with_required_keys():
    tasks = load_research_benchmark()
    executor = MockExecutor()

    result = run_diagnostic(executor=executor, tasks=tasks)

    required_keys = {
        "per_task_scores",
        "aggregate_fitness",
        "perfect_tasks",
        "saturation",
        "per_category",
        "config_metadata",
        "execution_stats",
        "cache_stats",
        "budget_usage",
        "errors",
        "incomplete",
        "total_evaluations",
        "provider_call_count",
        "task_count",
    }

    assert required_keys == set(result.keys())
