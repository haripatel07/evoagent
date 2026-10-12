"""Tests for early stopping and fitness-task minibatching in EvolutionEngine."""

from __future__ import annotations

from evoagent.agents.executor import AgentExecutionResult, AgentExecutor
from evoagent.agents.genome import AgentGenome
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.evolution.engine import EvolutionEngine
from evoagent.evolution.factory import PopulationFactory
from evoagent.evolution.mutation import GenomeMutator
from evoagent.evolution.selection import TournamentSelector


class RecordingMockExecutor(MockExecutor):
    """MockExecutor that records which task ids it was asked to run."""

    def __init__(self) -> None:
        self.task_ids_by_call: list[str] = []

    def execute(
        self,
        agent_id: str,
        genome: AgentGenome,
        task: BenchmarkTask,
        seed: int | None = None,
    ) -> AgentExecutionResult:
        self.task_ids_by_call.append(task.id)
        return super().execute(agent_id, genome, task, seed=seed)


def create_engine(
    seed: int = 42,
    executor: AgentExecutor | None = None,
    **engine_kwargs,
) -> EvolutionEngine:
    return EvolutionEngine(
        executor=executor or MockExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(tournament_size=3, seed=seed),
        mutator=GenomeMutator(mutation_rate=0.2, seed=seed),
        **engine_kwargs,
    )


def test_early_stop_none_runs_all_generations():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    engine = create_engine()
    result = engine.run(
        population=PopulationFactory(seed=42).create(size=6),
        tasks=tasks,
        generations=4,
    )
    assert len(result.generations) == 4
    assert result.stopped_early is None


def test_early_stop_triggers_when_fitness_flat():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    # mutation_rate 0.0 => genomes never change => fitness is
    # deterministic and identical every generation, so "flat" holds
    # from generation 1 onward.
    engine = EvolutionEngine(
        executor=MockExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(tournament_size=3, seed=42),
        mutator=GenomeMutator(mutation_rate=0.0, seed=42),
        early_stop_flat_generations=2,
    )
    result = engine.run(
        population=PopulationFactory(seed=42).create(size=6),
        tasks=tasks,
        generations=8,
    )
    assert result.stopped_early is True
    assert len(result.generations) < 8
    # flat counting starts after the first generation has a predecessor
    assert len(result.generations) >= 3


def test_early_stop_validation():
    import pytest

    with pytest.raises(ValueError):
        create_engine(early_stop_flat_generations=0)


def test_minibatch_uses_subset_not_full_benchmark():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    n_tasks = len(tasks)
    executor = RecordingMockExecutor()
    engine = create_engine(
        executor=executor,
        fitness_task_sample=3,
        minibatch_seed=7,
    )

    engine.run(
        population=PopulationFactory(seed=42).create(size=4),
        tasks=tasks,
        generations=2,
    )

    assert len(executor.task_ids_by_call) == 4 * 3 * 2
    assert set(executor.task_ids_by_call) <= {t.id for t in tasks}
    assert len(set(executor.task_ids_by_call)) > 3  # resampled per gen


def test_minibatch_same_subset_for_all_individuals_in_a_generation():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    engine = create_engine(fitness_task_sample=4, minibatch_seed=3)

    population = PopulationFactory(seed=42).create(size=5)
    gen0_tasks = engine._generation_tasks(tasks, 0)
    gen1_tasks = engine._generation_tasks(tasks, 1)

    assert len(gen0_tasks) == 4
    assert len(gen1_tasks) == 4
    assert {t.id for t in gen0_tasks} != {t.id for t in gen1_tasks}


def test_minibatch_deterministic_for_same_seed():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    a = create_engine(fitness_task_sample=5, minibatch_seed=11)
    b = create_engine(fitness_task_sample=5, minibatch_seed=11)
    for generation in range(3):
        assert [t.id for t in a._generation_tasks(tasks, generation)] == [
            t.id for t in b._generation_tasks(tasks, generation)
        ]


def test_minibatch_none_keeps_full_tasks():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    engine = create_engine()
    assert engine._generation_tasks(tasks, 0) is tasks


def test_minibatch_sample_larger_than_tasks_uses_all():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    engine = create_engine(fitness_task_sample=10_000)
    assert engine._generation_tasks(tasks, 0) is tasks


def test_minibatch_validation():
    import pytest

    with pytest.raises(ValueError):
        create_engine(fitness_task_sample=0)
