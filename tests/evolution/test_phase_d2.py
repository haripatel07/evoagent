"""
Phase D2 tests: A1 crossover, A6 failure analysis.
"""

import pytest

from evoagent.agents.genome import AgentGenome
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.evolution.crossover import GenomeCrossover
from evoagent.evolution.engine import EvolutionEngine
from evoagent.evolution.factory import PopulationFactory
from evoagent.evolution.mutation import GenomeMutator
from evoagent.evolution.selection import TournamentSelector
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.runner import ExperimentRunner
from evoagent.llm.budget import BudgetExhaustedError
from evoagent.llm.client import LLMError
from evoagent.llm.config import LLMExecutionConfig
from evoagent.llm.failures import (
    FailureCategory,
    FailureLayer,
    FailureRecorder,
    MAX_FAILURE_EVENTS,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _genome(**overrides):
    base = {
        "model": "mock-model",
        "system_prompt": "You are a coding assistant.",
        "planning_strategy": "direct",
        "reasoning_strategy": "concise",
        "verification_strategy": "none",
        "temperature": 0.5,
    }
    base.update(overrides)
    return AgentGenome.model_validate(base)


def _parent_a():
    return _genome(
        model="model-a",
        system_prompt="Parent A prompt.",
        planning_strategy="direct",
        reasoning_strategy="concise",
        verification_strategy="none",
        temperature=0.1,
    )


def _parent_b():
    return _genome(
        model="model-b",
        system_prompt="Parent B prompt.",
        planning_strategy="plan_first",
        reasoning_strategy="structured",
        verification_strategy="self_check",
        temperature=0.9,
    )


def _task():
    return BenchmarkTask(
        id="instr_001",
        description="Return the expected answer.",
        input="What is the answer?",
        expected_output="42",
        category="instruction",
        difficulty=1,
    )


class ScriptedClient:
    """Raw client that raises scripted exceptions then optionally succeeds."""

    def __init__(self, failures, success_output="ok"):
        self._failures = list(failures)
        self._success_output = success_output
        self.calls = 0

    def complete(self, **kwargs):
        self.calls += 1
        if self._failures:
            raise self._failures.pop(0)
        return self._success_output


def _make_executor(client, *, max_retries=0, max_calls=None):
    return LLMExecutor(
        client=client,
        execution=LLMExecutionConfig(
            max_calls=max_calls,
            max_retries=max_retries,
            retry_delay_seconds=0.0,
            use_cache=False,
        ),
        sleep_fn=lambda _s: None,
    )


def _run_one(executor):
    return executor.execute(
        agent_id="agent_001",
        genome=_genome(),
        task=_task(),
    )


def _make_engine(**kwargs):
    return EvolutionEngine(
        executor=MockExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(tournament_size=3, seed=42),
        mutator=GenomeMutator(mutation_rate=0.2, seed=42),
        **kwargs,
    )


# ---------------------------------------------------------------------------
# A1: uniform per-gene crossover
# ---------------------------------------------------------------------------

def test_crossover_seeded_determinism():
    a, b = _parent_a(), _parent_b()
    child1 = GenomeCrossover(seed=7).crossover(a, b)
    child2 = GenomeCrossover(seed=7).crossover(a, b)
    assert child1 == child2


def test_crossover_different_seeds_can_differ():
    a, b = _parent_a(), _parent_b()
    children = {
        tuple(GenomeCrossover(seed=s).crossover(a, b).model_dump().items())
        for s in range(50)
    }
    assert len(children) > 1


def test_crossover_model_and_system_prompt_from_parent_a():
    a, b = _parent_a(), _parent_b()
    for seed in range(20):
        child = GenomeCrossover(seed=seed).crossover(a, b)
        assert child.model == a.model
        assert child.system_prompt == a.system_prompt


def test_crossover_each_locus_from_one_parent():
    a, b = _parent_a(), _parent_b()
    loci = (
        "planning_strategy",
        "reasoning_strategy",
        "verification_strategy",
        "temperature",
    )
    for seed in range(50):
        child = GenomeCrossover(seed=seed).crossover(a, b)
        for locus in loci:
            assert getattr(child, locus) in (
                getattr(a, locus),
                getattr(b, locus),
            )


def test_crossover_temperature_never_averaged():
    a, b = _parent_a(), _parent_b()
    assert a.temperature == 0.1
    assert b.temperature == 0.9
    for seed in range(50):
        child = GenomeCrossover(seed=seed).crossover(a, b)
        assert child.temperature in (0.1, 0.9)
        assert child.temperature != pytest.approx(0.5)


def test_crossover_locus_mix_approximately_balanced():
    a, b = _parent_a(), _parent_b()
    locus_counts = {
        "planning_strategy": 0,
        "reasoning_strategy": 0,
        "verification_strategy": 0,
        "temperature": 0,
    }
    trials = 400
    for seed in range(trials):
        child = GenomeCrossover(seed=seed).crossover(a, b)
        for locus in locus_counts:
            if getattr(child, locus) == getattr(a, locus):
                locus_counts[locus] += 1
    for from_a in locus_counts.values():
        assert 0.3 * trials <= from_a <= 0.7 * trials


def test_crossover_enabled_records_crossover_origin():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=4)
    engine = _make_engine(
        record_lineage=True,
        elite_count=1,
        crossover_enabled=True,
        crossover=GenomeCrossover(seed=42),
    )
    result = engine.run(population=population, tasks=tasks, generations=2)
    gen1 = result.generations[1]
    origins = [r.origin for r in gen1.lineage]
    assert "crossover" in origins
    assert "elitism" in origins


def test_crossover_children_have_two_distinct_parent_pairs():
    """Each crossover child records its own parent pair (provenance fix)."""
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=4)
    engine = _make_engine(
        record_lineage=True,
        elite_count=1,
        crossover_enabled=True,
        crossover=GenomeCrossover(seed=42),
    )
    result = engine.run(population=population, tasks=tasks, generations=2)
    crossover_records = [
        r for r in result.generations[1].lineage if r.origin == "crossover"
    ]
    assert len(crossover_records) >= 2
    parent_pairs = [tuple(r.parent_ids) for r in crossover_records]
    # Selected parents are paired as (i, i+1); each child records its
    # own pair (provenance must not be overwritten across children).
    # Tournament selection may pick the same parent twice, so a pair
    # can be (X, X); distinct children still get distinct pairs here.
    assert len(set(parent_pairs)) >= 2
    for record in crossover_records:
        assert len(record.parent_ids) == 2


def test_crossover_elites_untouched():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=4)
    engine = _make_engine(
        record_lineage=True,
        elite_count=1,
        crossover_enabled=True,
        crossover=GenomeCrossover(seed=42),
    )
    result = engine.run(population=population, tasks=tasks, generations=3)
    for gen in result.generations[1:]:
        elite_records = [r for r in gen.lineage if r.origin == "elitism"]
        assert len(elite_records) == 1
        assert elite_records[0].parent_ids == []


def test_crossover_disabled_has_no_crossover_origin():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=4)
    engine = _make_engine(record_lineage=True, elite_count=1)
    result = engine.run(population=population, tasks=tasks, generations=3)
    for gen in result.generations[1:]:
        origins = {r.origin for r in gen.lineage}
        assert "crossover" not in origins
        assert origins <= {"elitism", "mutation", "initial", "immigrant"}


def test_crossover_disabled_fitness_matches_default():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    default_pop = PopulationFactory(seed=42).create(size=4)
    default_result = _make_engine().run(
        population=default_pop, tasks=tasks, generations=3
    )

    disabled_pop = PopulationFactory(seed=42).create(size=4)
    disabled_engine = _make_engine(
        crossover_enabled=False,
        crossover=GenomeCrossover(seed=42),
    )
    disabled_result = disabled_engine.run(
        population=disabled_pop, tasks=tasks, generations=3
    )

    for a, b in zip(
        default_result.generations, disabled_result.generations
    ):
        assert a.best_fitness == b.best_fitness
        assert a.average_fitness == b.average_fitness


def test_crossover_integration_two_generations_lineage():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=4)
    engine = _make_engine(
        record_lineage=True,
        elite_count=1,
        crossover_enabled=True,
        crossover=GenomeCrossover(seed=42),
    )
    result = engine.run(population=population, tasks=tasks, generations=2)
    assert len(result.generations) == 2
    gen0 = result.generations[0]
    gen1 = result.generations[1]
    assert all(r.origin == "initial" for r in gen0.lineage)
    assert all(r.generation == 1 for r in gen1.lineage)
    assert len(gen1.lineage) == 4
    # Selection → crossover → mutation order: every non-elite child was
    # produced by crossover (crossover_enabled path applies mutation after).
    non_elite = [r for r in gen1.lineage if r.origin != "elitism"]
    assert non_elite
    assert all(r.origin == "crossover" for r in non_elite)


def test_runner_crossover_enabled_config():
    config = ExperimentConfig(
        population_size=4,
        generations=2,
        seed=42,
        crossover_enabled=True,
        record_lineage=True,
    )
    result = ExperimentRunner(config).run()
    assert len(result.generations) == 2
    gen1_origins = {r.origin for r in result.generations[1].lineage}
    assert "crossover" in gen1_origins


# ---------------------------------------------------------------------------
# A6: failure analysis
# ---------------------------------------------------------------------------

def test_failure_recorder_records_and_counts():
    recorder = FailureRecorder()
    event = recorder.record(
        layer=FailureLayer.PROVIDER_CALL,
        category=FailureCategory.TIMEOUT,
        error_class="LLMError",
        message="timed out",
        retryable=True,
    )
    assert event is not None
    assert event.layer == FailureLayer.PROVIDER_CALL
    assert event.category == FailureCategory.TIMEOUT
    stats = recorder.stats()
    assert len(stats["failure_events"]) == 1
    assert stats["failure_counts"] == {
        "provider_call:timeout": 1,
    }


def test_failure_recorder_caps_at_max_events():
    recorder = FailureRecorder()
    for i in range(MAX_FAILURE_EVENTS + 50):
        recorder.record(
            layer=FailureLayer.PROVIDER_CALL,
            category=FailureCategory.TIMEOUT,
            error_class="LLMError",
            message=f"fail {i}",
        )
    assert len(recorder.events) == MAX_FAILURE_EVENTS
    # Counts only reflect recorded (kept) events.
    assert (
        recorder.failure_counts["provider_call:timeout"]
        == MAX_FAILURE_EVENTS
    )


def test_timeout_categorized_as_provider_timeout():
    client = ScriptedClient(
        [LLMError("Request timed out.", retryable=True)]
    )
    executor = _make_executor(client, max_retries=0)
    result = _run_one(executor)
    assert result.success is False
    stats = executor.execution_stats()
    assert stats["failure_counts"] == {
        "provider_call:timeout": 1,
    }
    assert stats["failure_events"][0]["retryable"] is True


def test_http_error_categorized():
    client = ScriptedClient(
        [LLMError("LLM provider returned HTTP 500.", retryable=True)]
    )
    executor = _make_executor(client, max_retries=0)
    _run_one(executor)
    stats = executor.execution_stats()
    assert stats["failure_counts"] == {
        "provider_call:http_error": 1,
    }


def test_connection_error_categorized():
    client = ScriptedClient(
        [LLMError("LLM provider connection failed: refused", retryable=True)]
    )
    executor = _make_executor(client, max_retries=0)
    _run_one(executor)
    stats = executor.execution_stats()
    assert stats["failure_counts"] == {
        "provider_call:connection_failed": 1,
    }


def test_invalid_response_categorized():
    client = ScriptedClient(
        [LLMError("LLM provider returned an invalid response.")]
    )
    executor = _make_executor(client, max_retries=0)
    _run_one(executor)
    stats = executor.execution_stats()
    assert stats["failure_counts"] == {
        "provider_call:invalid_response": 1,
    }


def test_non_retryable_llm_error_categorized():
    client = ScriptedClient(
        [LLMError("Model rejected the request.", retryable=False)]
    )
    executor = _make_executor(client, max_retries=0)
    _run_one(executor)
    stats = executor.execution_stats()
    assert stats["failure_counts"] == {
        "provider_call:non_retryable": 1,
    }


def test_generic_exception_categorized_as_non_retryable():
    client = ScriptedClient([ValueError("unexpected bug")])
    executor = _make_executor(client, max_retries=0)
    _run_one(executor)
    stats = executor.execution_stats()
    assert stats["failure_counts"] == {
        "provider_call:non_retryable": 1,
    }


def test_budget_exhausted_single_record_no_double_count():
    client = ScriptedClient([], success_output="ok")
    executor = _make_executor(client, max_retries=2, max_calls=1)

    first = _run_one(executor)
    assert first.success is True

    second = _run_one(executor)
    assert second.success is False
    assert isinstance(
        BudgetExhaustedError("Execution budget exhausted after 1 calls."),
        BudgetExhaustedError,
    )

    stats = executor.execution_stats()
    assert stats["failure_counts"] == {
        "provider_call:budget_exhausted": 1,
    }
    assert len(stats["failure_events"]) == 1
    assert stats["budget_exhausted"] is True


def test_retry_chain_two_timeouts_then_success():
    client = ScriptedClient(
        [
            LLMError("Request timed out.", retryable=True),
            LLMError("Request timed out.", retryable=True),
        ],
        success_output="recovered",
    )
    executor = _make_executor(client, max_retries=2)
    result = _run_one(executor)

    assert result.success is True
    assert result.output == "recovered"

    stats = executor.execution_stats()
    assert stats["failure_counts"] == {
        "provider_call:timeout": 2,
        "retry_event:retryable_attempt": 2,
    }
    assert stats["retries"] == 2
    assert len(stats["failure_events"]) == 4

    retry_events = [
        e
        for e in stats["failure_events"]
        if e["layer"] == FailureLayer.RETRY_EVENT.value
    ]
    assert [e["attempt"] for e in retry_events] == [1, 2]
    assert all(e["retryable"] is True for e in retry_events)


def test_final_failure_after_retries_not_double_counted():
    client = ScriptedClient(
        [
            LLMError("Request timed out.", retryable=True),
            LLMError("Request timed out.", retryable=True),
            LLMError("Request timed out.", retryable=True),
        ]
    )
    executor = _make_executor(client, max_retries=2)
    result = _run_one(executor)
    assert result.success is False

    stats = executor.execution_stats()
    # 3 raw attempts recorded once each; 2 retry decisions; run_agent
    # must not add a fourth provider_call record for the same exception.
    assert stats["failure_counts"] == {
        "provider_call:timeout": 3,
        "retry_event:retryable_attempt": 2,
    }
    assert stats["retries"] == 2


def test_non_retryable_error_not_retried():
    client = ScriptedClient(
        [LLMError("Model rejected the request.", retryable=False)]
    )
    executor = _make_executor(client, max_retries=5)
    result = _run_one(executor)
    assert result.success is False
    assert client.calls == 1
    stats = executor.execution_stats()
    assert stats["retries"] == 0
    assert stats["failure_counts"] == {
        "provider_call:non_retryable": 1,
    }


def test_execution_stats_exposes_failure_fields():
    client = ScriptedClient(
        [LLMError("Request timed out.", retryable=True)]
    )
    executor = _make_executor(client, max_retries=0)
    _run_one(executor)
    stats = executor.execution_stats()
    assert "failure_events" in stats
    assert "failure_counts" in stats
    assert "retries" in stats
    assert isinstance(stats["failure_events"], list)
    assert isinstance(stats["failure_counts"], dict)


def test_task_wrong_answer_is_not_infrastructure_failure():
    """Wrong answers are evaluation outcomes, not infrastructure failures."""
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    executor = MockExecutor()
    evaluator = Evaluator()
    fitness_calculator = FitnessCalculator()

    population = PopulationFactory(seed=42).create(size=4)
    wrong_answers = 0
    for individual in population.individuals:
        for task in tasks:
            execution = executor.execute(
                agent_id=individual.id,
                genome=individual.genome,
                task=task,
            )
            assert execution.success is True
            evaluation = evaluator.evaluate(
                execution_result=execution, task=task,
            )
            if not evaluation.correct:
                wrong_answers += 1
                fitness_calculator.calculate([evaluation])

    # Mock population produces incorrect answers; none are infra failures.
    assert wrong_answers > 0
    # MockExecutor has no failure recorder: no provider/retry events exist
    # because no LLM call was attempted.
    assert not hasattr(executor, "failure_events")


def test_successful_llm_run_has_empty_failure_counts():
    client = ScriptedClient([], success_output="answer")
    executor = _make_executor(client, max_retries=2)
    result = _run_one(executor)
    assert result.success is True
    stats = executor.execution_stats()
    assert stats["failure_counts"] == {}
    assert stats["failure_events"] == []
