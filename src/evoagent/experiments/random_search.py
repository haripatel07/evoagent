"""
Random-search baseline (A12 / BASE-3).

Samples K = population × generations genomes from PopulationFactory with
the same benchmark, evaluator, and fitness calculator as evolution. No
selection, no mutation, no evolution — just equal-budget sampling.

K = population_size * generations

This module never makes network calls when used with MockExecutor.
"""

from __future__ import annotations

import random
from collections.abc import Callable

from evoagent.agents.executor import AgentExecutor
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.evolution.factory import PopulationFactory
from evoagent.evolution.individual import Individual
from evoagent.evolution.population import Population
from evoagent.evolution.result import IndividualEvaluation


class RandomSearchResult:
    """
    Result of a random-search baseline run.
    """

    def __init__(
        self,
        sampled_individuals: list[Individual],
        fitness_scores: list[float],
        best_fitness: float,
        best_individual: Individual | None,
        k: int,
        task_count: int = 0,
        evaluations: list[IndividualEvaluation] | None = None,
    ) -> None:
        self.sampled_individuals = sampled_individuals
        self.fitness_scores = fitness_scores
        self.best_fitness = best_fitness
        self.best_individual = best_individual
        self.k = k
        self.task_count = task_count
        self.evaluations = evaluations or []

    @property
    def mean_fitness(self) -> float:
        if not self.fitness_scores:
            return 0.0
        return sum(self.fitness_scores) / len(self.fitness_scores)

    @property
    def evaluation_budget(self) -> int:
        """K sampled genomes × tasks each = total evaluations performed."""
        return self.k * self.task_count

    def to_dict(self) -> dict:
        return {
            "method": "random_search",
            "k": self.k,
            "sampled_count": len(self.sampled_individuals),
            "fitness_scores": self.fitness_scores,
            "best_fitness": self.best_fitness,
            "mean_fitness": self.mean_fitness,
            "evaluation_budget": self.evaluation_budget,
            "task_count": self.task_count,
            "evaluation_count": len(self.evaluations),
            "best_individual_id": (
                self.best_individual.id
                if self.best_individual is not None
                else None
            ),
            "best_genome": (
                self.best_individual.genome.model_dump()
                if self.best_individual is not None
                else None
            ),
            "note": (
                "Baseline sampler only: no selection, mutation, or "
                "evolution. Equal evaluation budget to evolution "
                "(K = population × generations)."
            ),
        }


def run_random_search(
    *,
    population_size: int,
    generations: int,
    benchmark_path: str,
    seed: int = 42,
    executor: AgentExecutor | None = None,
    model: str = "mock-model",
    temperature_min: float = 0.0,
    temperature_max: float = 1.0,
    on_evaluated: Callable[[Individual, float], None] | None = None,
    task_sample: int | None = None,
    task_ids: list[str] | None = None,
) -> RandomSearchResult:
    """
    Run the random-search baseline.

    Args:
        population_size: Used to compute K = population_size × generations.
        generations: Used to compute K.
        benchmark_path: Benchmark YAML file.
        seed: Seed for reproducible genome sampling.
        executor: Executor (defaults to MockExecutor for safe tests).
        model: Model assigned to sampled genomes.
        temperature_min: Lower bound for sampled temperatures.
        temperature_max: Upper bound for sampled temperatures.
        on_evaluated: Optional progress hook invoked after each sampled
            genome is evaluated, so callers can persist partial progress
            and report an interrupted run honestly.
        task_sample: Optional minibatch size. When set, each sampled
            genome is scored on a seed-keyed random subset of this many
            tasks (mirroring evolution's fitness_task_sample), so the
            control's per-genome cost matches evolution's per-candidate
            cost rather than the full task list. ``None`` (default)
            scores every task, matching the historical baseline.
        task_ids: Optional subset of task ids to restrict the benchmark
            to. When set, only those tasks are loaded/evaluated; the
            seed-keyed minibatch then samples from this restricted set.
            ``None`` (default) uses every task, matching the historical
            baseline.

    Returns:
        RandomSearchResult with K sampled genomes and their fitness.
    """
    tasks: list[BenchmarkTask] = load_benchmark(benchmark_path)
    if task_ids is not None:
        wanted = set(task_ids)
        tasks = [t for t in tasks if t.id in wanted]
        if len(tasks) != len(wanted):
            found = {t.id for t in tasks}
            missing = sorted(wanted - found)
            raise ValueError(
                f"task_ids not present in {benchmark_path}: {missing}"
            )
    if executor is None:
        executor = MockExecutor()

    evaluator = Evaluator()
    fitness_calculator = FitnessCalculator()

    k = population_size * generations

    factory = PopulationFactory(
        seed=seed,
        model=model,
        temperature_min=temperature_min,
        temperature_max=temperature_max,
    )

    sampled: list[Individual] = []
    fitness_scores: list[float] = []
    evaluations: list[IndividualEvaluation] = []
    best_fitness = 0.0
    best_individual: Individual | None = None

    # Sample K genomes with deterministic rs_001..rs_K ids (no evolution).
    population = factory.create(size=k)
    sampled_population = Population(
        generation=0,
        individuals=[
            Individual(id=f"rs_{index:03d}", genome=ind.genome)
            for index, ind in enumerate(population.individuals, start=1)
        ],
    )

    for genome_index, individual in enumerate(
        sampled_population.individuals
    ):
        if task_sample is not None and task_sample < len(tasks):
            # Seed-keyed per-genome subset: deterministic, budget-matched
            # to evolution's per-candidate minibatch cost. Each genome
            # gets its own stream (seed, genome_index) so the control is
            # not biased toward any one fixed subset.
            rng_seed = hash((seed, "rs_task_sample", genome_index)) & 0x7FFFFFFF
            rng = random.Random(rng_seed)
            subset = rng.sample(tasks, task_sample)
        else:
            subset = tasks

        evaluation_results = []
        for task in subset:
            execution = executor.execute(
                agent_id=individual.id,
                genome=individual.genome,
                task=task,
            )
            evaluation = evaluator.evaluate(
                execution_result=execution,
                task=task,
            )
            evaluation_results.append(evaluation)

        fitness = fitness_calculator.calculate(evaluation_results)
        sampled.append(individual)
        fitness_scores.append(fitness)
        evaluations.append(
            IndividualEvaluation(
                individual_id=individual.id,
                task_results=evaluation_results,
            )
        )

        if fitness > best_fitness:
            best_fitness = fitness
            best_individual = individual

        if on_evaluated is not None:
            on_evaluated(individual, fitness)

    return RandomSearchResult(
        sampled_individuals=sampled,
        fitness_scores=fitness_scores,
        best_fitness=best_fitness,
        best_individual=best_individual,
        k=k,
        task_count=len(tasks),
        evaluations=evaluations,
    )
