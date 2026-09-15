from evoagent.agents.agent import Agent
from evoagent.agents.executor import AgentExecutionResult
from evoagent.agents.genome import AgentGenome
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.evolution.engine import EvolutionEngine
from evoagent.evolution.factory import PopulationFactory
from evoagent.evolution.mutation import GenomeMutator
from evoagent.evolution.selection import TournamentSelector
from evoagent.llm.budget import BudgetExhaustedError
from evoagent.llm.client import LLMClient, LLMError
from evoagent.llm.config import LLMExecutionConfig, LLMSettings


class StubLLMClient(LLMClient):
    def __init__(
        self,
        output: str = "14",
        error: Exception | None = None,
    ) -> None:
        self.output = output
        self.error = error
        self.calls: list[dict] = []

    def complete(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        self.calls.append(
            {
                "model": model,
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
        )

        if self.error is not None:
            raise self.error

        return self.output


class FaultyLLMClient(LLMClient):
    def __init__(
        self,
        failures: int = 0,
        error: Exception | None = None,
    ) -> None:
        self.failures = failures
        self.error = error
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

        if self.error is not None:
            raise self.error

        if self.calls <= self.failures:
            raise LLMError("transient", retryable=True)

        return "14"


def create_genome() -> AgentGenome:
    return AgentGenome(
        model="gpt-test",
        system_prompt="You are a coding assistant.",
        planning_strategy="plan_first",
        reasoning_strategy="structured",
        verification_strategy="self_check",
        temperature=0.4,
    )


def test_llm_executor_returns_execution_result():
    client = StubLLMClient(output="14")
    executor = LLMExecutor(client=client)

    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    result = executor.execute(
        agent_id="agent_001",
        genome=create_genome(),
        task=tasks[0],
    )

    assert isinstance(result, AgentExecutionResult)
    assert result.success is True
    assert result.output == "14"
    assert result.error is None


def test_llm_executor_passes_genome_configuration_to_client():
    client = StubLLMClient(output="14")
    executor = LLMExecutor(client=client)

    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    executor.execute(
        agent_id="agent_001",
        genome=create_genome(),
        task=tasks[0],
    )

    call = client.calls[0]

    assert call["model"] == "gpt-test"
    assert call["temperature"] == 0.4
    assert call["max_tokens"] == 512

    assert "You are a coding assistant." in call["system_prompt"]
    assert "Plan your approach" in call["system_prompt"]
    assert tasks[0].description in call["user_prompt"]
    assert tasks[0].input in call["user_prompt"]


def test_llm_executor_respects_config_max_tokens():
    agent = Agent.from_genome("agent_001", create_genome())

    config = agent.config.model_copy(update={"max_tokens": 200})

    agent = Agent(id=agent.id, config=config)

    client = StubLLMClient(output="14")
    executor = LLMExecutor(client=client)

    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    executor.run_agent(agent, tasks[0])

    assert client.calls[0]["max_tokens"] == 200


def test_llm_executor_reports_client_failure():
    client = StubLLMClient(
        output="",
        error=RuntimeError("provider down"),
    )
    executor = LLMExecutor(client=client)

    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    result = executor.execute(
        agent_id="agent_001",
        genome=create_genome(),
        task=tasks[0],
    )

    assert result.success is False
    assert result.output == ""
    assert "provider down" in result.error


def test_llm_executor_supports_agent_abstraction():
    client = StubLLMClient(output="14")
    executor = LLMExecutor(client=client)

    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    agent = Agent.from_genome("agent_001", create_genome())

    result = executor.run_agent(agent, tasks[0])

    assert result.agent_id == "agent_001"
    assert result.task_id == tasks[0].id
    assert result.output == "14"


def test_llm_executor_is_compatible_with_evolution_engine():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    loom = StubLLMClient(output=tasks[0].expected_output)

    executor = LLMExecutor(client=loom)

    population = PopulationFactory(seed=42).create(size=5)

    engine = EvolutionEngine(
        executor=executor,
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(seed=42),
        mutator=GenomeMutator(seed=42),
        elite_count=1,
    )

    result = engine.run(
        population=population,
        tasks=tasks,
        generations=3,
    )

    assert len(result.generations) == 3

    for generation in result.generations:
        assert 0.0 <= generation.best_fitness <= 1.0

    assert len(loom.calls) == 3 * 5 * len(tasks)


def test_llm_executor_from_env_builds_real_client(monkeypatch):
    monkeypatch.setenv("EVOAGENT_LLM_BASE_URL", "http://localhost:1234/v1")
    monkeypatch.delenv("EVOAGENT_API_KEY", raising=False)
    monkeypatch.delenv("EVOAGENT_LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    executor = LLMExecutor.from_env()

    assert executor.settings.base_url == "http://localhost:1234/v1"
    assert executor.settings.api_key is None


def test_llm_executor_caches_identical_calls():
    client = StubLLMClient(output="14")
    executor = LLMExecutor(
        client=client,
        execution=LLMExecutionConfig(use_cache=True),
    )

    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    executor.execute(
        agent_id="agent_001",
        genome=create_genome(),
        task=tasks[0],
    )
    executor.execute(
        agent_id="agent_001",
        genome=create_genome(),
        task=tasks[0],
    )

    assert len(client.calls) == 1

    stats = executor.execution_stats()
    assert stats["cache_hits"] == 1
    assert stats["cache_misses"] == 1
    assert stats["successful_calls"] == 1


def test_llm_executor_stops_at_budget_limit():
    client = StubLLMClient(output="14")
    executor = LLMExecutor(
        client=client,
        execution=LLMExecutionConfig(max_calls=1),
    )

    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    first = executor.execute(
        agent_id="agent_001",
        genome=create_genome(),
        task=tasks[0],
    )
    second = executor.execute(
        agent_id="agent_002",
        genome=create_genome(),
        task=tasks[1],
    )

    assert first.success is True
    assert second.success is False
    assert "budget" in second.error

    stats = executor.execution_stats()
    assert stats["budget_used_calls"] == 1
    assert stats["budget_remaining"] == 0
    assert stats["budget_exhausted"] is True
    assert stats["budget_max_calls"] == 1
    assert stats["successful_calls"] == 1
    assert stats["failed_calls"] == 0


def test_llm_executor_retries_transient_failures():
    client = FaultyLLMClient(failures=2)
    executor = LLMExecutor(
        client=client,
        execution=LLMExecutionConfig(
            max_retries=2,
            retry_delay_seconds=0.0,
        ),
    )

    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    result = executor.execute(
        agent_id="agent_001",
        genome=create_genome(),
        task=tasks[0],
    )

    assert result.success is True
    assert result.output == "14"
    assert client.calls == 3
    assert executor.execution_stats()["retries"] == 2


def test_llm_executor_gives_up_after_retry_limit():
    client = FaultyLLMClient(failures=100)
    executor = LLMExecutor(
        client=client,
        execution=LLMExecutionConfig(
            max_retries=2,
            retry_delay_seconds=0.0,
        ),
    )

    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    result = executor.execute(
        agent_id="agent_001",
        genome=create_genome(),
        task=tasks[0],
    )

    assert result.success is False
    assert "transient" in result.error
    assert client.calls == 3

    stats = executor.execution_stats()
    assert stats["retries"] == 2
    assert stats["failed_calls"] == 3
    assert stats["successful_calls"] == 0


def test_llm_executor_does_not_retry_permanent_errors():
    client = FaultyLLMClient(
        error=LLMError("bad request", retryable=False)
    )
    executor = LLMExecutor(
        client=client,
        execution=LLMExecutionConfig(
            max_retries=5,
            retry_delay_seconds=0.0,
        ),
    )

    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    result = executor.execute(
        agent_id="agent_001",
        genome=create_genome(),
        task=tasks[0],
    )

    assert result.success is False
    assert client.calls == 1
    assert executor.execution_stats()["retries"] == 0


def test_llm_executor_reports_full_execution_stats():
    executor = LLMExecutor(
        client=StubLLMClient(output="14"),
        execution=LLMExecutionConfig(
            max_calls=10,
            use_cache=True,
        ),
    )

    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    for task in tasks[:3]:
        executor.execute(
            agent_id="agent_001",
            genome=create_genome(),
            task=task,
        )

    stats = executor.execution_stats()

    assert stats["successful_calls"] == 3
    assert stats["failed_calls"] == 0
    assert stats["retries"] == 0
    assert stats["cache_misses"] == 3
    assert stats["budget_max_calls"] == 10
    assert stats["budget_used_calls"] == 3
    assert stats["budget_remaining"] == 7
    assert stats["budget_exhausted"] is False


def test_llm_executor_from_env_honors_execution_timeout(monkeypatch):
    monkeypatch.setenv(
        "EVOAGENT_LLM_BASE_URL",
        "http://localhost:1234/v1",
    )
    monkeypatch.setenv("EVOAGENT_LLM_TIMEOUT", "30.0")

    executor = LLMExecutor.from_env(
        execution=LLMExecutionConfig(timeout_seconds=7.5)
    )

    assert executor.settings.timeout_seconds == 7.5


def test_llm_executor_evolution_runs_under_cache_and_budget():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    loom = StubLLMClient(output=tasks[0].expected_output)

    executor = LLMExecutor(
        client=loom,
        execution=LLMExecutionConfig(
            max_calls=1000,
            use_cache=True,
        ),
    )

    population = PopulationFactory(seed=42).create(size=5)

    engine = EvolutionEngine(
        executor=executor,
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(seed=42),
        mutator=GenomeMutator(seed=42),
        elite_count=1,
    )

    result = engine.run(
        population=population,
        tasks=tasks,
        generations=3,
    )

    assert len(result.generations) == 3

    stats = executor.execution_stats()
    expected_calls = 3 * 5 * len(tasks)
    assert stats["successful_calls"] + stats["cache_hits"] == expected_calls
    assert stats["successful_calls"] == stats["budget_used_calls"]
    assert stats["budget_exhausted"] is False
