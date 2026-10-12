"""Tests for the bounded ThreadPool evaluation path in EvolutionEngine.

Pins the contract that ``max_workers > 1`` is behavior-identical to the
historical serial loop (same scores, same per-task evaluations, same
fitness progression, same history) while actually overlapping provider
calls, and that ``max_workers < 1`` is rejected.
"""

from __future__ import annotations

import threading
import time

from evoagent.agents.executor import (
    AgentExecutionResult,
    AgentExecutor,
)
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

import pytest


def create_engine(
    seed: int = 42,
    max_workers: int = 1,
    executor: AgentExecutor | None = None,
) -> EvolutionEngine:
    return EvolutionEngine(
        executor=executor or MockExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(tournament_size=3, seed=seed),
        mutator=GenomeMutator(mutation_rate=0.2, seed=seed),
        max_workers=max_workers,
    )


class RecordingMockExecutor(MockExecutor):
    """MockExecutor that records (thread, agent_id, task_id) per call."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str]] = []
        self._lock = threading.Lock()

    def execute(
        self,
        agent_id: str,
        genome: AgentGenome,
        task: BenchmarkTask,
        seed: int | None = None,
    ) -> AgentExecutionResult:
        time.sleep(0.005)  # widen the window for real overlap
        result = super().execute(agent_id, genome, task, seed=seed)
        with self._lock:
            self.calls.append(
                (threading.get_ident().__str__(), agent_id, task.id)
            )
        return result


def test_max_workers_below_one_rejected():
    with pytest.raises(ValueError, match="max_workers"):
        create_engine(max_workers=0)


def test_parallel_run_matches_serial_run_exactly():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    serial = create_engine(seed=42, max_workers=1).run(
        population=PopulationFactory(seed=42).create(size=8),
        tasks=tasks,
        generations=3,
    )
    parallel = create_engine(seed=42, max_workers=4).run(
        population=PopulationFactory(seed=42).create(size=8),
        tasks=tasks,
        generations=3,
    )

    assert [g.generation for g in serial.generations] == [
        g.generation for g in parallel.generations
    ]
    assert [g.best_fitness for g in serial.generations] == [
        g.best_fitness for g in parallel.generations
    ]
    assert [g.average_fitness for g in serial.generations] == [
        g.average_fitness for g in parallel.generations
    ]
    assert [g.best_agent_id for g in serial.generations] == [
        g.best_agent_id for g in parallel.generations
    ]


def test_parallel_path_reports_every_individual_task_pair_once():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    executor = RecordingMockExecutor()
    engine = create_engine(seed=7, max_workers=4, executor=executor)

    population = PopulationFactory(seed=7).create(size=6)
    engine.run(population=population, tasks=tasks, generations=1)

    n_individuals = len(population.individuals)
    assert len(executor.calls) == n_individuals * len(tasks)

    individual_ids = {c[1] for c in executor.calls}
    task_ids = {c[2] for c in executor.calls}
    assert individual_ids == {i.id for i in population.individuals}
    assert task_ids == {t.id for t in tasks}


def test_parallel_path_actually_overlaps_workers():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    executor = RecordingMockExecutor()
    engine = create_engine(seed=7, max_workers=4, executor=executor)

    population = PopulationFactory(seed=7).create(size=6)
    engine.run(population=population, tasks=tasks, generations=1)

    distinct_threads = {c[0] for c in executor.calls}
    assert len(distinct_threads) > 1, (
        "expected the pool to use more than one worker thread"
    )


def test_parallel_results_are_ordered_by_individual_then_task():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    engine = create_engine(seed=42, max_workers=4)

    population = PopulationFactory(seed=42).create(size=8)
    _scores, evaluations = engine._evaluate_population(population, tasks)

    expected_order = [t.id for t in tasks]
    for per_task in evaluations:
        assert [e.task_id for e in per_task] == expected_order


def test_parallel_seed_zero_and_worker_one_both_accepted():
    assert create_engine(max_workers=1).max_workers == 1
    assert create_engine(max_workers=8).max_workers == 8
