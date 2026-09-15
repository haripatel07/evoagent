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
from evoagent.evolution.result import (
    EvolutionResult,
    GenerationResult,
)
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.runner import ExperimentRunner
from evoagent.experiments.smoke import (
    DEFAULT_SMOKE_GENERATIONS,
    DEFAULT_SMOKE_POPULATION_SIZE,
    SMOKE_BENCHMARK_PATH,
    SmokeExperimentError,
    build_smoke_config,
    run_smoke_experiment,
)
from evoagent.llm.client import LLMClient, LLMError
from evoagent.llm.config import LLMExecutionConfig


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
) -> LLMExecutor:
    return LLMExecutor(
        client=client,
        execution=LLMExecutionConfig(
            max_calls=max_calls,
            max_retries=max_retries,
            retry_delay_seconds=0.0,
            use_cache=use_cache,
        ),
    )


def test_smoke_config_selects_real_executor():
    config = build_smoke_config()

    assert config.executor_name == "llm"
    assert config.population_size == DEFAULT_SMOKE_POPULATION_SIZE
    assert config.generations == DEFAULT_SMOKE_GENERATIONS
    assert config.seed == 42
    assert config.benchmark_path == SMOKE_BENCHMARK_PATH


def test_smoke_config_guardrails_are_safe():
    config = build_smoke_config()

    tasks = load_benchmark(SMOKE_BENCHMARK_PATH)
    expected = (
        DEFAULT_SMOKE_POPULATION_SIZE
        * len(tasks)
        * DEFAULT_SMOKE_GENERATIONS
        + 3
    )
    assert config.llm.max_calls == expected
    assert config.llm.use_cache is True
    assert config.llm.max_retries == 2
    assert config.llm.timeout_seconds == 60.0


def test_run_smoke_uses_real_executor_not_mock():
    client = StubLLMClient()
    result = run_smoke_experiment(
        executor=make_llm_executor(client),
        model="llama-test",
        environment={},
    )

    assert result.metadata is not None
    assert result.metadata["executor"] == "LLMExecutor"

    runner = ExperimentRunner(
        build_smoke_config(model="llama-test"),
        executor=make_llm_executor(StubLLMClient()),
    )
    runner.run()

    assert isinstance(runner.used_executor, LLMExecutor)
    assert not isinstance(runner.used_executor, MockExecutor)


def test_run_smoke_executes_multiple_genomes_across_generations():
    client = StubLLMClient()
    result = run_smoke_experiment(
        executor=make_llm_executor(client),
        model="llama-test",
        environment={},
    )

    assert len(result.generations) == DEFAULT_SMOKE_GENERATIONS
    assert result.generations[0].generation == 0
    assert result.generations[1].generation == 1

    distinct_genomes = len(set(client.system_prompts))
    assert distinct_genomes >= DEFAULT_SMOKE_POPULATION_SIZE


def test_run_smoke_call_accounting_without_cache():
    client = StubLLMClient()
    executor = make_llm_executor(client, use_cache=False)

    result = run_smoke_experiment(
        executor=executor,
        model="llama-test",
        environment={},
    )

    probe = 1
    expected_calls = (
        probe
        + DEFAULT_SMOKE_POPULATION_SIZE * 2 * DEFAULT_SMOKE_GENERATIONS
    )
    assert client.calls == expected_calls

    stats = result.metadata["llm_execution"]
    assert stats["successful_calls"] == expected_calls
    assert stats["failed_calls"] == 0
    assert stats["budget_exhausted"] is False


def test_run_smoke_cache_hits_with_repeated_genomes():
    client = StubLLMClient()
    executor = make_llm_executor(client, use_cache=True)

    result = run_smoke_experiment(
        executor=executor,
        model="llama-test",
        environment={},
    )

    stats = result.metadata["llm_execution"]
    assert stats["cache_hits"] >= 2
    assert stats["cache_misses"] > 0
    assert stats["successful_calls"] == stats["budget_used_calls"]
    assert stats["budget_exhausted"] is False


def test_run_smoke_fails_cleanly_when_budget_exhausted():
    client = StubLLMClient()

    with pytest.raises(SmokeExperimentError) as exc_info:
        run_smoke_experiment(
            executor=make_llm_executor(client, max_calls=1),
            model="llama-test",
            environment={},
        )

    assert "budget" in str(exc_info.value)


def test_run_smoke_fails_cleanly_when_provider_unavailable():
    client = StubLLMClient(
        error=LLMError("connection refused", retryable=True)
    )

    with pytest.raises(SmokeExperimentError) as exc_info:
        run_smoke_experiment(
            executor=make_llm_executor(client),
            model="llama-test",
            environment={},
        )

    assert "cannot reach the provider" in str(exc_info.value)


def test_run_smoke_persists_result_with_metadata(tmp_path: Path):
    client = StubLLMClient()
    result_path = tmp_path / "smoke_result.json"

    result = run_smoke_experiment(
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
    assert meta["experiment"] == "smoke-llm"
    assert meta["executor"] == "LLMExecutor"
    assert meta["configuration"]["population_size"] == (
        DEFAULT_SMOKE_POPULATION_SIZE
    )
    assert meta["configuration"]["task_count"] == 2
    assert meta["configuration"]["generations"] == (
        DEFAULT_SMOKE_GENERATIONS
    )
    assert meta["configuration"]["seed"] == 42
    assert meta["llm_guardrails"]["use_cache"] is False
    assert meta["llm_execution"]["successful_calls"] > 0
    assert meta["llm_execution"]["budget_max_calls"] == 200
    assert len(meta["fitness_progression"]) == DEFAULT_SMOKE_GENERATIONS
    assert meta["best_fitness"] == result.best_fitness


def test_smoke_metadata_does_not_claim_llm_reproducibility():
    client = StubLLMClient()

    result = run_smoke_experiment(
        executor=make_llm_executor(client),
        model="llama-test",
        environment={},
    )

    note = result.metadata["reproducibility_note"]
    assert "non-deterministic" in note


def test_run_smoke_requires_provider_model_without_injected_executor():
    with pytest.raises(SmokeExperimentError) as exc_info:
        run_smoke_experiment(environment={})

    assert "EVOAGENT_LLM_MODEL" in str(exc_info.value)


def test_run_smoke_with_injected_executor_records_evolved_genomes():
    executor = RecordingExecutor()

    result = run_smoke_experiment(
        executor=executor,
        model="llama-test",
        environment={},
    )

    assert len(result.generations) == DEFAULT_SMOKE_GENERATIONS
    assert len(executor.signatures) > 0
    assert len(set(executor.signatures)) >= DEFAULT_SMOKE_POPULATION_SIZE
    assert executor.signatures != [executor.signatures[0]] * len(
        executor.signatures
    )


def test_population_factory_propagates_model():
    population = PopulationFactory(
        seed=1,
        model="llama-test",
    ).create(size=1)

    assert population.individuals[0].genome.model == "llama-test"


def test_review1_executor_default_unchanged():
    config = ExperimentConfig()

    assert config.executor_name == "mock"
    assert config.model == "mock-model"


def test_save_result_omits_none_metadata(tmp_path: Path):
    result = EvolutionResult(
        generations=[
            GenerationResult(
                generation=0,
                best_fitness=0.8,
                average_fitness=0.16,
                best_agent_id="agent_001",
            )
        ]
    )

    path = tmp_path / "result.json"

    ExperimentRunner.save_result(result, path)

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data == {
        "generations": [
            {
                "generation": 0,
                "best_fitness": 0.8,
                "average_fitness": 0.16,
                "best_agent_id": "agent_001",
            }
        ]
    }