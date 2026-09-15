import json
from pathlib import Path

import pytest

from evoagent.agents.executor import (
    AgentExecutionResult,
    AgentExecutor,
)
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.evolution.factory import PopulationFactory
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.real_llm import (
    DEFAULT_REAL_LLM_GENERATIONS,
    DEFAULT_REAL_LLM_POPULATION_SIZE,
    DEFAULT_REAL_LLM_TEMPERATURE_MAX,
    REAL_LLM_BENCHMARK_PATH,
    RealLLMExperimentError,
    build_real_llm_config,
    compare_generations,
    run_real_llm_experiment,
)
from evoagent.experiments.runner import ExperimentRunner
from evoagent.llm.client import LLMClient, LLMError
from evoagent.llm.config import LLMExecutionConfig, LLMSettings


class StubLLMClient(LLMClient):
    def __init__(
        self,
        output: str = "2",
        failures: int = 0,
        error: Exception | None = None,
    ) -> None:
        self.output = output
        self.failures = failures
        self.error = error
        self.calls = 0
        self.system_prompts: list[str] = []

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
        self.system_prompts.append(system_prompt)

        if self.error is not None:
            raise self.error

        if self.failures > 0:
            self.failures -= 1
            raise LLMError("transient", retryable=True)

        return self.output


class RecordingExecutor(AgentExecutor):
    def __init__(self) -> None:
        self.signatures: list[tuple] = []

    def execute(
        self,
        agent_id: str,
        genome,
        task,
    ) -> AgentExecutionResult:
        self.signatures.append(
            (
                genome.planning_strategy,
                genome.reasoning_strategy,
                genome.verification_strategy,
                genome.temperature,
            )
        )
        return AgentExecutionResult(
            agent_id=agent_id,
            task_id=task.id,
            output=task.expected_output,
            success=True,
        )


def make_llm_executor(
    client: StubLLMClient,
    *,
    max_calls: int = 200,
    use_cache: bool = False,
    max_retries: int = 1,
    api_key: str | None = None,
) -> LLMExecutor:
    return LLMExecutor(
        client=client,
        settings=LLMSettings(
            base_url="http://test-provider.example/v1",
            api_key=api_key,
            default_max_tokens=64,
        ),
        execution=LLMExecutionConfig(
            max_calls=max_calls,
            max_retries=max_retries,
            retry_delay_seconds=0.0,
            use_cache=use_cache,
        ),
    )


def test_real_llm_config_selects_real_executor():
    config = build_real_llm_config()

    assert config.executor_name == "llm"
    assert config.record_best_genomes is True
    assert config.temperature_max == DEFAULT_REAL_LLM_TEMPERATURE_MAX
    assert config.temperature_min == 0.0
    assert config.seed == 42
    assert config.benchmark_path == REAL_LLM_BENCHMARK_PATH


def test_real_llm_config_guardrails_are_safe():
    config = build_real_llm_config()

    tasks = load_benchmark(REAL_LLM_BENCHMARK_PATH)
    expected = (
        DEFAULT_REAL_LLM_POPULATION_SIZE
        * len(tasks)
        * DEFAULT_REAL_LLM_GENERATIONS
        + 3
    )
    assert config.llm.max_calls == expected
    assert config.llm.use_cache is True
    assert config.llm.max_retries == 2
    assert config.llm.timeout_seconds == 60.0


def test_real_llm_config_rejects_inverted_temperature_range():
    with pytest.raises(ValueError):
        build_real_llm_config(
            temperature_min=0.5,
            temperature_max=0.2,
        )


def test_run_real_llm_uses_real_executor_not_mock():
    result = run_real_llm_experiment(
        executor=make_llm_executor(StubLLMClient()),
        model="llama-test",
        environment={},
    )

    assert result.metadata is not None
    assert result.metadata["executor"] == "LLMExecutor"

    runner = ExperimentRunner(
        build_real_llm_config(model="llama-test"),
        executor=make_llm_executor(StubLLMClient()),
    )
    runner.run()

    assert isinstance(runner.used_executor, LLMExecutor)
    assert not isinstance(runner.used_executor, MockExecutor)


def test_run_real_llm_executes_multiple_genomes_across_generations():
    client = StubLLMClient()
    result = run_real_llm_experiment(
        executor=make_llm_executor(client),
        model="llama-test",
        environment={},
    )

    assert len(result.generations) == DEFAULT_REAL_LLM_GENERATIONS
    assert result.generations[0].generation == 0
    assert result.generations[1].generation == 1

    distinct_genomes = len(set(client.system_prompts))
    assert distinct_genomes >= 3


def test_run_real_llm_call_accounting_without_cache():
    client = StubLLMClient()
    executor = make_llm_executor(client, use_cache=False)

    result = run_real_llm_experiment(
        executor=executor,
        model="llama-test",
        environment={},
    )

    probe = 1
    expected_calls = (
        probe
        + DEFAULT_REAL_LLM_POPULATION_SIZE
        * 2
        * DEFAULT_REAL_LLM_GENERATIONS
    )
    assert client.calls == expected_calls

    stats = result.metadata["llm_execution"]
    assert stats["successful_calls"] == expected_calls
    assert stats["failed_calls"] == 0
    assert stats["budget_exhausted"] is False


def test_run_real_llm_cache_hits_with_repeated_genomes():
    client = StubLLMClient()
    executor = make_llm_executor(client, use_cache=True)

    result = run_real_llm_experiment(
        executor=executor,
        model="llama-test",
        environment={},
    )

    stats = result.metadata["llm_execution"]
    assert stats["cache_hits"] >= 1
    assert stats["cache_misses"] > 0
    assert stats["successful_calls"] == stats["budget_used_calls"]
    assert stats["budget_exhausted"] is False


def test_run_real_llm_fails_cleanly_when_budget_exhausted():
    with pytest.raises(RealLLMExperimentError) as exc_info:
        run_real_llm_experiment(
            executor=make_llm_executor(StubLLMClient(), max_calls=1),
            model="llama-test",
            environment={},
        )

    assert "budget" in str(exc_info.value)


def test_run_real_llm_fails_cleanly_when_provider_unavailable():
    client = StubLLMClient(
        error=LLMError("connection refused", retryable=True)
    )

    with pytest.raises(RealLLMExperimentError) as exc_info:
        run_real_llm_experiment(
            executor=make_llm_executor(client),
            model="llama-test",
            environment={},
        )

    assert "cannot reach the provider" in str(exc_info.value)


def test_run_real_llm_persists_result_with_metadata(tmp_path: Path):
    client = StubLLMClient()
    result_path = tmp_path / "real_llm_result.json"

    result = run_real_llm_experiment(
        executor=make_llm_executor(client),
        model="llama-test",
        result_path=result_path,
        environment={},
    )

    assert result_path.exists()

    data = json.loads(result_path.read_text(encoding="utf-8"))
    assert "generations" in data
    assert "metadata" in data

    meta = data["metadata"]
    assert meta["experiment"] == "real-llm-evolution"
    assert meta["executor"] == "LLMExecutor"
    assert meta["configuration"]["population_size"] == (
        DEFAULT_REAL_LLM_POPULATION_SIZE
    )
    assert meta["configuration"]["task_count"] == 2
    assert meta["configuration"]["generations"] == (
        DEFAULT_REAL_LLM_GENERATIONS
    )
    assert meta["configuration"]["model"] == "llama-test"
    assert meta["llm_execution"]["successful_calls"] > 0
    assert meta["llm_execution"]["budget_max_calls"] == 200
    assert len(meta["fitness_progression"]) == DEFAULT_REAL_LLM_GENERATIONS
    assert meta["best_fitness"] == result.best_fitness

    comparison = meta["comparison"]
    assert comparison["generation_0_best"] == (
        comparison["final_generation_best"]
    ) or comparison["generation_0_best"] <= 1.0


def test_run_real_llm_records_best_genome_per_generation():
    result = run_real_llm_experiment(
        executor=make_llm_executor(StubLLMClient()),
        model="llama-test",
        environment={},
    )

    for generation in result.generations:
        assert generation.best_genome is not None
        assert generation.best_genome["model"] == "llama-test"
        assert {"planning_strategy", "reasoning_strategy",
                "verification_strategy", "temperature"} <= set(
            generation.best_genome
        )
        assert 0.0 <= generation.best_genome["temperature"] <= 2.0


def test_real_llm_metadata_never_persists_secrets(tmp_path: Path):
    client = StubLLMClient()
    result_path = tmp_path / "real_llm_no_secrets.json"

    result = run_real_llm_experiment(
        executor=make_llm_executor(
            client,
            api_key="sk-SUPERSECRET-NEVER-COMMIT",
        ),
        model="llama-test",
        result_path=result_path,
        environment={},
    )

    assert result.metadata["provider"]["api_key_configured"] is True

    raw = result_path.read_text(encoding="utf-8")
    assert "sk-SUPERSECRET-NEVER-COMMIT" not in raw


def test_run_real_llm_requires_provider_model_without_injected_executor():
    with pytest.raises(RealLLMExperimentError) as exc_info:
        run_real_llm_experiment(environment={})

    assert "EVOAGENT_LLM_MODEL" in str(exc_info.value)


def test_run_real_llm_injected_executor_records_evolved_genomes():
    executor = RecordingExecutor()

    result = run_real_llm_experiment(
        executor=executor,
        model="llama-test",
        environment={},
    )

    assert len(result.generations) == DEFAULT_REAL_LLM_GENERATIONS
    assert len(executor.signatures) > 0
    assert len(set(executor.signatures)) >= (
        DEFAULT_REAL_LLM_POPULATION_SIZE
    )


def test_compare_generations_reports_first_and_last():
    client = StubLLMClient()
    result = run_real_llm_experiment(
        executor=make_llm_executor(client),
        model="llama-test",
        environment={},
    )

    comparison = compare_generations(result)

    assert comparison["generation_0_best"] == (
        result.generations[0].best_fitness
    )
    assert comparison["final_generation_best"] == (
        result.generations[-1].best_fitness
    )
    assert comparison["best_fitness_overall"] == result.best_fitness


def test_default_experiment_config_preserves_review1_format(tmp_path: Path):
    config = ExperimentConfig()

    assert config.executor_name == "mock"
    assert config.record_best_genomes is False
    assert config.temperature_min == 0.0
    assert config.temperature_max == 1.0
    assert config.model == "mock-model"


def test_population_factory_respects_temperature_range():
    population = PopulationFactory(
        seed=1,
        model="llama-test",
        temperature_min=0.0,
        temperature_max=0.4,
    ).create(size=50)

    temperatures = [
        individual.genome.temperature
        for individual in population.individuals
    ]
    assert max(temperatures) <= 0.4
    assert min(temperatures) >= 0.0