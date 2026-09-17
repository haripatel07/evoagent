import json
from pathlib import Path

import pytest

from evoagent.agents.executor import (
    AgentExecutionResult,
    AgentExecutor,
)
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import (
    RESEARCH_BENCHMARK_PATH,
    load_research_benchmark,
)
from evoagent.experiments.research import (
    DEFAULT_RESEARCH_BENCHMARK_PATH,
    DEFAULT_RESEARCH_GENERATIONS,
    DEFAULT_RESEARCH_POPULATION_SIZE,
    DEFAULT_RESEARCH_SEED,
    BaselineConfig,
    ResearchExperimentConfig,
    ResearchExperimentError,
    benchmark_identifier,
    build_research_llm_guardrails,
    run_research_experiment,
)
from evoagent.llm.client import LLMClient
from evoagent.llm.config import LLMExecutionConfig, LLMSettings

RESEARCH_CATEGORIES = {
    "instruction_following",
    "reasoning",
    "structured_output",
    "verification",
    "planning",
    "code_reasoning",
}


class StubLLMClient(LLMClient):
    def __init__(self, output: str = "42") -> None:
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


def make_llm_executor(
    client: StubLLMClient,
    *,
    max_calls: int = 5000,
    use_cache: bool = False,
    api_key: str | None = None,
) -> LLMExecutor:
    return LLMExecutor(
        client=client,
        settings=LLMSettings(
            base_url="http://research-provider.example/v1",
            api_key=api_key,
            default_max_tokens=64,
        ),
        execution=LLMExecutionConfig(
            max_calls=max_calls,
            max_retries=1,
            retry_delay_seconds=0.0,
            use_cache=use_cache,
        ),
    )


def small_config(**overrides) -> ResearchExperimentConfig:
    values = {
        "population_size": 2,
        "generations": 2,
    }
    values.update(overrides)
    return ResearchExperimentConfig(**values)


def test_research_config_defaults():
    config = ResearchExperimentConfig()

    assert config.benchmark_path == DEFAULT_RESEARCH_BENCHMARK_PATH
    assert config.seed == DEFAULT_RESEARCH_SEED
    assert config.population_size == DEFAULT_RESEARCH_POPULATION_SIZE
    assert config.generations == DEFAULT_RESEARCH_GENERATIONS
    assert config.runs == 1
    assert config.record_evaluations is True
    assert config.llm is None
    assert isinstance(config.baseline, BaselineConfig)


def test_research_config_run_seeds_are_explicit_and_offset():
    config = ResearchExperimentConfig(seed=7, runs=3)

    assert config.run_seeds == [7, 8, 9]


def test_research_guardrails_cover_whole_study():
    tasks = load_research_benchmark()

    config = build_research_llm_guardrails(
        tasks_count=len(tasks),
        population_size=10,
        generations=5,
        cache_path="results/research_cache.json",
    )

    expected = 10 * len(tasks) * 5 + len(tasks) + 3
    assert config.max_calls == expected
    assert config.use_cache is True
    assert config.max_retries == 2
    assert config.timeout_seconds == 60.0


def test_research_guardrails_scale_with_runs():
    config = build_research_llm_guardrails(
        tasks_count=18,
        population_size=10,
        generations=5,
        cache_path="results/research_cache.json",
        runs=3,
    )

    expected = 3 * 10 * 18 * 5 + 18 + 3
    assert config.max_calls == expected


def test_research_rejects_mock_executor():
    with pytest.raises(ResearchExperimentError) as exc_info:
        run_research_experiment(
            config=small_config(),
            executor=MockExecutor(),
            environment={},
        )

    assert "MockExecutor" in str(exc_info.value)


def test_research_rejects_non_llm_executor():
    class RecordingExecutor(AgentExecutor):
        def execute(self, agent_id, genome, task):
            return AgentExecutionResult(
                agent_id=agent_id,
                task_id=task.id,
                output=task.expected_output,
                success=True,
            )

    with pytest.raises(ResearchExperimentError) as exc_info:
        run_research_experiment(
            config=small_config(),
            executor=RecordingExecutor(),
            environment={},
        )

    assert "LLMExecutor" in str(exc_info.value)


def test_research_requires_provider_model_without_executor():
    with pytest.raises(ResearchExperimentError) as exc_info:
        run_research_experiment(
            config=small_config(),
            environment={},
        )

    assert "EVOAGENT_LLM_MODEL" in str(exc_info.value)


def test_run_research_produces_complete_comparison_report():
    result = run_research_experiment(
        config=small_config(),
        executor=make_llm_executor(StubLLMClient()),
        model="research-test-model",
        environment={},
    )

    assert result["experiment_id"]
    assert "timestamp" in result

    benchmark = result["benchmark"]
    assert benchmark["benchmark_path"] == DEFAULT_RESEARCH_BENCHMARK_PATH
    assert benchmark["benchmark_id"].startswith(
        DEFAULT_RESEARCH_BENCHMARK_PATH.split("/")[-1] + ":"
    )

    baseline_categories = result["baseline"]["per_category"]
    assert set(baseline_categories) == RESEARCH_CATEGORIES

    initial_categories = result["initial_population"]["per_category"]
    assert set(initial_categories) == RESEARCH_CATEGORIES

    evolved_categories = result["evolved_population"]["per_category"]
    assert set(evolved_categories) == RESEARCH_CATEGORIES

    for category, stats in baseline_categories.items():
        assert stats["task_count"] == 3
        assert 0.0 <= stats["mean_score"] <= 1.0

    improvement = result["improvement"]
    assert "baseline_to_initial" in improvement
    assert "baseline_to_evolved" in improvement
    assert "initial_to_evolved" in improvement

    for metric in improvement.values():
        assert "absolute_improvement" in metric
        assert "relative_improvement" in metric

    repeated = result["repeated_runs"]
    assert repeated["count"] == 1
    assert repeated["run_seeds"] == [small_config().seed]
    assert "mean" in repeated["evolved_best_fitness"]
    assert "stdev" in repeated["evolved_best_fitness"]


def test_run_research_uses_default_params_when_config_omitted():
    client = StubLLMClient()
    executor = make_llm_executor(client)

    report = run_research_experiment(
        executor=executor,
        model="research-test-model",
        environment={},
    )

    metadata = report["metadata"]

    assert metadata["configuration"]["population_size"] == (
        DEFAULT_RESEARCH_POPULATION_SIZE
    )
    assert metadata["configuration"]["generations"] == (
        DEFAULT_RESEARCH_GENERATIONS
    )
    assert metadata["configuration"]["seed"] == DEFAULT_RESEARCH_SEED
    assert metadata["configuration"]["benchmark_path"] == (
        DEFAULT_RESEARCH_BENCHMARK_PATH
    )
    assert metadata["configuration"]["model"] == "research-test-model"

    assert len(metadata["fitness_progression"]) == 1
    progression = metadata["fitness_progression"][0]
    assert progression["seed"] == DEFAULT_RESEARCH_SEED
    assert len(progression["generations"]) == DEFAULT_RESEARCH_GENERATIONS


def test_run_research_supports_repeated_runs():
    client = StubLLMClient()
    executor = make_llm_executor(client)

    config = ResearchExperimentConfig(
        population_size=2,
        generations=2,
        seed=10,
        runs=3,
    )

    report = run_research_experiment(
        config=config,
        executor=executor,
        model="research-test-model",
        environment={},
    )

    repeated = report["repeated_runs"]
    assert repeated["count"] == 3
    assert repeated["run_seeds"] == [10, 11, 12]

    best = repeated["evolved_best_fitness"]
    assert best["count"] == 3
    assert 0.0 <= best["mean"] <= 1.0

    metadata = report["metadata"]
    assert metadata["configuration"]["runs"] == 3
    assert len(metadata["fitness_progression"]) == 3


def test_research_metadata_never_persists_secrets(tmp_path: Path):
    client = StubLLMClient()
    report_path = tmp_path / "research_report.json"

    report = run_research_experiment(
        config=small_config(),
        executor=make_llm_executor(
            client,
            api_key="sk-RESEARCH-SUPERSECRET",
        ),
        model="research-test-model",
        result_path=report_path,
        environment={},
    )

    assert report["metadata"]["provider"]["api_key_configured"] is True

    raw = report_path.read_text(encoding="utf-8")
    assert "sk-RESEARCH-SUPERSECRET" not in raw

    persisted = json.loads(raw)
    assert persisted["experiment_id"] == report["experiment_id"]
    assert "baseline" in persisted
    assert "evolved_population" in persisted


def test_benchmark_identifier_is_deterministic_and_path_aware():
    identifier = benchmark_identifier(RESEARCH_BENCHMARK_PATH)

    assert identifier["benchmark_path"] == RESEARCH_BENCHMARK_PATH
    assert identifier["benchmark_id"].startswith("research_tasks.yaml:")
    assert benchmark_identifier(RESEARCH_BENCHMARK_PATH) == identifier

    other = benchmark_identifier("benchmarks/code_ai_tasks.yaml")
    assert other["benchmark_id"].startswith("code_ai_tasks.yaml:")
    assert other["benchmark_id"] != identifier["benchmark_id"]


def test_default_experiment_config_unchanged_by_research_fields():
    from evoagent.experiments.config import ExperimentConfig

    config = ExperimentConfig()

    assert config.record_evaluations is False
    assert config.record_best_genomes is False
    assert config.executor_name == "mock"