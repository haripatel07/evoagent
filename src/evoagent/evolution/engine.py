from concurrent.futures import ThreadPoolExecutor
import random
from typing import Callable

from evoagent.agents.executor import AgentExecutor
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.evolution.factory import PopulationFactory
from evoagent.evolution.individual import Individual
from evoagent.evolution.mutation import GenomeMutator, MutationStrategy
from evoagent.evolution.population import Population
from evoagent.evaluation.result import EvaluationResult
from evoagent.evolution.result import (
    EvolutionResult,
    GenerationResult,
    IndividualEvaluation,
    LineageRecord,
)
from evoagent.evolution.scoring import IndividualScore
from evoagent.evolution.selection import TournamentSelector
from evoagent.evolution.result import compute_diversity
from evoagent.evolution.crossover import GenomeCrossover


class EvolutionEngine:
    """
    Coordinates the complete evolutionary process.
    """

    def __init__(
        self,
        executor: AgentExecutor,
        evaluator: Evaluator,
        fitness_calculator: FitnessCalculator,
        selector: TournamentSelector,
        mutator: GenomeMutator,
        elite_count: int = 1,
        record_best_genomes: bool = False,
        record_evaluations: bool = False,
        record_diversity: bool = False,
        record_lineage: bool = False,
        crossover_enabled: bool = False,
        crossover: GenomeCrossover | None = None,
        diversity_preservation: bool = False,
        diversity_threshold: float = 0.5,
        immigrant_rate: float = 0.25,
        immigrant_factory_builder: (
            Callable[[int], PopulationFactory] | None
        ) = None,
        max_workers: int = 1,
        fitness_task_sample: int | None = None,
        minibatch_seed: int = 0,
        early_stop_flat_generations: int | None = None,
    ) -> None:
        if elite_count < 0:
            raise ValueError("Elite count cannot be negative.")
        if max_workers < 1:
            raise ValueError("max_workers must be >= 1.")
        if fitness_task_sample is not None and fitness_task_sample < 1:
            raise ValueError(
                "fitness_task_sample must be >= 1 when given."
            )
        if (
            early_stop_flat_generations is not None
            and early_stop_flat_generations < 1
        ):
            raise ValueError(
                "early_stop_flat_generations must be >= 1 when given."
            )
        if not 0.0 <= diversity_threshold <= 1.0:
            raise ValueError(
                "diversity_threshold must be between 0.0 and 1.0 "
                "(unique_genome_ratio domain)."
            )
        if not 0.0 <= immigrant_rate <= 1.0:
            raise ValueError(
                "immigrant_rate must be between 0.0 and 1.0 "
                "(it is a population fraction)."
            )
        if diversity_preservation and immigrant_factory_builder is None:
            raise ValueError(
                "diversity_preservation requires an immigrant_factory_builder "
                "so immigrants are created deterministically; refusing to run "
                "with no immigrant source."
            )

        self.executor = executor
        self.evaluator = evaluator
        self.fitness_calculator = fitness_calculator
        self.selector = selector
        self.mutator = mutator
        self.elite_count = elite_count
        self.record_best_genomes = record_best_genomes
        self.record_evaluations = record_evaluations
        self.record_diversity = record_diversity
        self.record_lineage = record_lineage
        self.crossover_enabled = crossover_enabled
        self.crossover = crossover
        self.diversity_preservation = diversity_preservation
        self.diversity_threshold = diversity_threshold
        self.immigrant_rate = immigrant_rate
        self.immigrant_factory_builder = immigrant_factory_builder
        # Bounded evaluation parallelism. 1 (default) keeps the exact
        # historical serial loop: same call order, same accounting, so
        # every audited artifact and offline replay stays reproducible.
        # >1 evaluates (individual, task) pairs concurrently on a
        # ThreadPool; results are regrouped in submission order, so
        # scores, history, and fitness progression are order-identical
        # to the serial run. The executor's client chain is thread-safe
        # (budget/cache/recorders) and holds the real provider calls.
        self.max_workers = max_workers

        # Case-study fitness minibatching (Day 1). When
        # fitness_task_sample is set, every individual of a generation is
        # scored on the SAME random subset of that size (resampled each
        # generation, seed-keyed by minibatch_seed), so within-generation
        # comparisons stay fair while total calls drop from
        # population × 400 to population × 12. None (default) keeps the
        # historical full-task evaluation.
        self.fitness_task_sample = fitness_task_sample
        self.minibatch_seed = minibatch_seed

        # Early stopping (Day 1): stop when the best fitness has not
        # improved for this many consecutive generations. None (default)
        # keeps the historical run-to-generations behavior.
        self.early_stop_flat_generations = early_stop_flat_generations

        # Provenance for the current generation's individuals:
        # agent_id -> {"origin": str, "parent_ids": list[str]}
        self._provenance: dict[str, dict] = {}

        # Preservation metadata for the population being built, consumed
        # when that population's GenerationResult is assembled.
        self._pending_preservation: dict | None = None

    def run(
        self,
        population: Population,
        tasks: list[BenchmarkTask],
        generations: int,
        on_generation: Callable[[GenerationResult], None] | None = None,
    ) -> EvolutionResult:
        """
        Run the evolutionary process.

        Args:
            population: Initial population.
            tasks: Benchmark tasks.
            generations: Number of generations to execute.
            on_generation: Optional callback invoked with each completed
                ``GenerationResult`` before the next generation is
                created. Used by crash-safe experiment runners to persist
                honest partial progress; never changes the evolution
                itself.

        Returns:
            EvolutionResult containing generation statistics.
        """

        if not tasks:
            raise ValueError("At least one benchmark task is required.")

        if generations < 1:
            raise ValueError("Generations must be at least 1.")

        history: list[GenerationResult] = []

        current_population = population

        # Initialize provenance for generation 0 (initial individuals).
        self._provenance = {
            individual.id: {
                "origin": "initial",
                "parent_ids": [],
            }
            for individual in current_population.individuals
        }
        self._pending_preservation = None

        previous_best: float | None = None
        flat_generations = 0
        stopped_early = False

        for index in range(generations):
            generation_tasks = self._generation_tasks(tasks, index)

            scores, evaluations = self._evaluate_population(
                current_population,
                generation_tasks,
            )

            generation_result = self._build_generation_result(
                current_population,
                scores,
                evaluations,
            )

            history.append(generation_result)

            if on_generation is not None:
                on_generation(generation_result)

            # Early stop: only meaningful when a further generation
            # would actually run; stop BEFORE creating the next
            # population so no wasted (possibly provider-backed)
            # mutation calls are made.
            if self.early_stop_flat_generations is not None:
                best = generation_result.best_fitness
                if (
                    previous_best is not None
                    and abs(best - previous_best) <= 1e-12
                ):
                    flat_generations += 1
                else:
                    flat_generations = 0
                previous_best = best

                if (
                    flat_generations >= self.early_stop_flat_generations
                    and index < generations - 1
                ):
                    stopped_early = True
                    break

            current_population = self._create_next_generation(
                current_population,
                scores,
                # Preservation only ever runs on a population that will be
                # evaluated and recorded. The population created after the
                # final generation is discarded by the loop, so it is never
                # a preservation target.
                apply_preservation=(
                    self.diversity_preservation
                    and index < generations - 1
                ),
            )

        return EvolutionResult(
            generations=history,
            stopped_early=True if stopped_early else None,
        )

    def _generation_tasks(
        self,
        tasks: list[BenchmarkTask],
        generation: int,
    ) -> list[BenchmarkTask]:
        """
        The task subset this generation is scored on.

        Full task list unless fitness_task_sample is set; then a
        seed-keyed sample of ``min(sample, len(tasks))`` tasks without
        replacement, resampled per generation. Every individual in the
        generation sees the same subset, so fitness is comparable within
        the generation (and across generations only in expectation —
        which is why final claims are scored on the held-out split, never
        on these minibatch numbers).
        """

        if self.fitness_task_sample is None:
            return tasks

        subset_size = min(self.fitness_task_sample, len(tasks))
        if subset_size == len(tasks):
            return tasks

        rng = random.Random(self.minibatch_seed + generation)
        indices = rng.sample(range(len(tasks)), subset_size)
        return [tasks[i] for i in indices]

    def _evaluate_population(
        self,
        population: Population,
        tasks: list[BenchmarkTask],
    ) -> tuple[list[IndividualScore], list[list[EvaluationResult]]]:
        """
        Evaluate every individual against every task.

        Returns a list of fitness scores and, aligned to the same individual
        order, the raw per-task evaluation results used by research
        experiments that need per-category analysis.

        When ``max_workers > 1`` the (individual, task) pairs are
        evaluated on a bounded ThreadPool. Results are gathered with
        ``ThreadPoolExecutor.map``, which yields outcomes in submission
        order, so the returned scores/evaluations (and everything derived
        from them: fitness progression, selection, history) are identical
        to a serial run of the same population and tasks.
        """

        if self.max_workers > 1:
            return self._evaluate_population_parallel(population, tasks)

        scores: list[IndividualScore] = []
        evaluations: list[list[EvaluationResult]] = []

        for individual in population.individuals:
            evaluation_results = []

            for task in tasks:
                execution = self.executor.execute(
                    agent_id=individual.id,
                    genome=individual.genome,
                    task=task,
                )

                evaluation = self.evaluator.evaluate(
                    execution_result=execution,
                    task=task,
                )

                evaluation_results.append(evaluation)

            fitness = self.fitness_calculator.calculate(
                evaluation_results
            )

            scores.append(
                IndividualScore(
                    individual_id=individual.id,
                    fitness=fitness,
                )
            )
            evaluations.append(evaluation_results)

        return scores, evaluations

    def _evaluate_population_parallel(
        self,
        population: Population,
        tasks: list[BenchmarkTask],
    ) -> tuple[list[IndividualScore], list[list[EvaluationResult]]]:
        """
        Thread-pool evaluation path (see ``_evaluate_population``).
        """

        individuals = population.individuals

        # Flatten to (individual_index, task) pairs in (individual,
        # task) order so map() yields results in the exact serial order.
        pairs = [
            (index, task)
            for index, _individual in enumerate(individuals)
            for task in tasks
        ]

        def _evaluate_pair(pair: tuple[int, BenchmarkTask]):
            index, task = pair
            individual = individuals[index]
            execution = self.executor.execute(
                agent_id=individual.id,
                genome=individual.genome,
                task=task,
            )
            evaluation = self.evaluator.evaluate(
                execution_result=execution,
                task=task,
            )
            return index, evaluation

        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            flat_results = list(pool.map(_evaluate_pair, pairs))

        per_individual: list[list[EvaluationResult]] = [
            [] for _ in individuals
        ]
        for index, evaluation in flat_results:
            per_individual[index].append(evaluation)

        scores: list[IndividualScore] = []
        evaluations: list[list[EvaluationResult]] = []

        for index, individual in enumerate(individuals):
            evaluation_results = per_individual[index]
            fitness = self.fitness_calculator.calculate(
                evaluation_results
            )
            scores.append(
                IndividualScore(
                    individual_id=individual.id,
                    fitness=fitness,
                )
            )
            evaluations.append(evaluation_results)

        return scores, evaluations

    def _build_generation_result(
        self,
        population: Population,
        scores: list[IndividualScore],
        evaluations: list[list[EvaluationResult]] | None = None,
    ) -> GenerationResult:
        best = max(
            scores,
            key=lambda score: score.fitness,
        )

        average = sum(
            score.fitness
            for score in scores
        ) / len(scores)

        best_genome = None

        if self.record_best_genomes:
            best_individual = next(
                (
                    individual
                    for individual in population.individuals
                    if individual.id == best.individual_id
                ),
                None,
            )

            if best_individual is not None:
                best_genome = best_individual.genome.model_dump()

        individual_evaluations = None

        if self.record_evaluations and evaluations is not None:
            individual_evaluations = [
                IndividualEvaluation(
                    individual_id=individual.id,
                    task_results=task_results,
                )
                for individual, task_results in zip(
                    population.individuals,
                    evaluations,
                )
            ]

        diversity_value: float | None = None
        diversity_size: int | None = None
        if self.record_diversity:
            diversity_value = compute_diversity(population.individuals)
            diversity_size = population.size()

        lineage_records: list[LineageRecord] | None = None
        if self.record_lineage:
            lineage_records = []
            for individual in population.individuals:
                prov = self._provenance.get(
                    individual.id,
                    {"origin": "initial", "parent_ids": []},
                )
                lineage_records.append(
                    LineageRecord(
                        agent_id=individual.id,
                        qualified_id=(
                            f"g{population.generation}:{individual.id}"
                        ),
                        origin=prov.get("origin", "initial"),
                        parent_ids=list(prov.get("parent_ids", [])),
                        generation=population.generation,
                    )
                )

        # Preservation metadata was recorded when this population was
        # built; consume it exactly once here. Generation 0 has no
        # pending record (the initial population is never preserved).
        preservation = self._pending_preservation
        self._pending_preservation = None

        return GenerationResult(
            generation=population.generation,
            best_fitness=best.fitness,
            average_fitness=average,
            best_agent_id=best.individual_id,
            best_genome=best_genome,
            evaluations=individual_evaluations,
            diversity=diversity_value,
            diversity_population_size=diversity_size,
            lineage=lineage_records,
            preservation_triggered=(
                preservation["preservation_triggered"]
                if preservation is not None else None
            ),
            immigrant_count=(
                preservation["immigrant_count"]
                if preservation is not None else None
            ),
            diversity_before=(
                preservation["diversity_before"]
                if preservation is not None else None
            ),
            diversity_after=(
                preservation["diversity_after"]
                if preservation is not None else None
            ),
        )

    def _create_next_generation(
        self,
        population: Population,
        scores: list[IndividualScore],
        *,
        apply_preservation: bool = False,
    ) -> Population:
        ranked = sorted(
            population.individuals,
            key=lambda individual: next(
                score.fitness
                for score in scores
                if score.individual_id == individual.id
            ),
            reverse=True,
        )

        elite_count = min(
            self.elite_count,
            population.size(),
        )

        elites = ranked[:elite_count]

        selected_count = population.size() - elite_count

        # elite_count may equal the population size (or be clamped up to
        # it): then every slot is elite and nothing is selected. The
        # selector itself refuses a zero count, so it is only consulted
        # when there is at least one non-elite slot.
        selected = (
            self.selector.select(
                individuals=population.individuals,
                scores=scores,
                count=selected_count,
            )
            if selected_count > 0
            else []
        )

        new_individuals: list[Individual] = []
        next_provenance: dict[str, dict] = {}

        # Elites: origin=elitism, no parents.
        for elite in elites:
            new_individuals.append(elite)
            next_provenance[elite.id] = {
                "origin": "elitism",
                "parent_ids": [],
            }

        # Non-elite slots: optional crossover then mutation, or mutation only.
        temp_counter = 0

        if self.crossover_enabled and self.crossover is not None:
            # Pair each selected parent with the next (wrapping) and
            # produce one crossover child per selected parent.
            i = 0
            while i < len(selected):
                parent_a = selected[i]
                parent_b = selected[(i + 1) % len(selected)]
                child_genome = self.crossover.crossover(
                    parent_a.genome,
                    parent_b.genome,
                )
                mutated = self.mutator.mutate(child_genome)
                temp_counter += 1
                temp_id = f"__tmp_{temp_counter}__"
                temp = Individual(
                    id=temp_id,
                    genome=mutated,
                )
                new_individuals.append(temp)
                next_provenance[temp_id] = {
                    "origin": "crossover",
                    "parent_ids": [parent_a.id, parent_b.id],
                }
                i += 1
        else:
            for parent in selected:
                mutated = self.mutator.mutate(parent.genome)
                temp_counter += 1
                temp_id = f"__tmp_{temp_counter}__"
                temp = Individual(
                    id=temp_id,
                    genome=mutated,
                )
                new_individuals.append(temp)
                next_provenance[temp_id] = {
                    "origin": "mutation",
                    "parent_ids": [parent.id],
                }

        # Diversity preservation (E8): a distinct step after the normal
        # next-generation creation and before that population is ever
        # evaluated. It runs only when the caller marked this creation as
        # one whose result will be evaluated and recorded.
        self._pending_preservation = None
        if apply_preservation and self.diversity_preservation:
            self._pending_preservation = self._apply_diversity_preservation(
                new_individuals=new_individuals,
                next_provenance=next_provenance,
                scores=scores,
                generation=population.generation + 1,
                population_size=population.size(),
                elite_count=elite_count,
            )

        # Reassign IDs to keep every generation internally consistent.
        # Preserve provenance mapping across the reassignment.
        remapped_individuals: list[Individual] = []
        remapped_provenance: dict[str, dict] = {}
        for index, individual in enumerate(
            new_individuals,
            start=1,
        ):
            new_id = f"agent_{index:03d}"
            remapped_individuals.append(
                Individual(
                    id=new_id,
                    genome=individual.genome,
                )
            )
            old_prov = next_provenance.get(
                individual.id,
                {"origin": "initial", "parent_ids": []},
            )
            # Parent IDs are also remapped for consistency.
            old_parent_ids = old_prov.get("parent_ids", [])
            parent_id_map = {
                old.id: f"agent_{idx:03d}"
                for idx, old in enumerate(
                    population.individuals,
                    start=1,
                )
            }
            remapped_provenance[new_id] = {
                "origin": old_prov.get("origin", "initial"),
                "parent_ids": [
                    parent_id_map.get(pid, pid)
                    for pid in old_parent_ids
                ],
            }

        self._provenance = remapped_provenance

        return Population(
            generation=population.generation + 1,
            individuals=remapped_individuals,
        )

    def _apply_diversity_preservation(
        self,
        *,
        new_individuals: list[Individual],
        next_provenance: dict[str, dict],
        scores: list[IndividualScore],
        generation: int,
        population_size: int,
        elite_count: int,
    ) -> dict:
        """
        Diversity-preservation step (E8 / RQ-S4) for a next generation that
        has just been built by the normal pipeline.

        1. compute the created population's diversity with the existing
           ``compute_diversity()``;
        2. if it is strictly below ``diversity_threshold``, request
           ``k = max(1, round(immigrant_rate * population_size))``
           immigrants and clamp ``k`` to the available non-elite slots;
        3. replace the worst non-elite slots — ranked by the fitness of
           each slot's parents (the only fitness known before the new
           population is evaluated), ties broken by ascending slot index —
           with fresh factory individuals carrying
           ``origin="immigrant"`` and ``parent_ids=()``;
        4. return the metadata recorded on the resulting GenerationResult.

        Elite slots are never candidates. Nothing is injected when
        diversity is at or above the threshold, and no fitness is invented
        or written anywhere.
        """

        diversity_before = compute_diversity(new_individuals)
        immigrant_count = 0

        if diversity_before < self.diversity_threshold:
            non_elite_slots = list(
                range(elite_count, len(new_individuals))
            )
            requested = max(
                1,
                round(self.immigrant_rate * population_size),
            )
            count = min(requested, len(non_elite_slots))

            if count > 0:
                score_map = {
                    score.individual_id: score.fitness
                    for score in scores
                }

                def parent_proxy(individual: Individual) -> float:
                    parent_ids = next_provenance.get(
                        individual.id, {}
                    ).get("parent_ids", [])
                    known = [
                        score_map[parent_id]
                        for parent_id in parent_ids
                        if parent_id in score_map
                    ]
                    if not known:
                        # No scored parent: worst possible slot, so it is
                        # replaced first rather than kept.
                        return 0.0
                    return sum(known) / len(known)

                worst_slots = sorted(
                    non_elite_slots,
                    key=lambda slot: (
                        parent_proxy(new_individuals[slot]),
                        slot,
                    ),
                )[:count]

                immigrants = self._build_immigrants(count, generation)

                for offset, slot in enumerate(worst_slots):
                    temp_id = f"__imm_{offset + 1}__"
                    new_individuals[slot] = Individual(
                        id=temp_id,
                        genome=immigrants[offset].genome,
                    )
                    next_provenance[temp_id] = {
                        "origin": "immigrant",
                        "parent_ids": [],
                    }

                immigrant_count = count

        return {
            "preservation_triggered": immigrant_count > 0,
            "immigrant_count": immigrant_count,
            "diversity_before": diversity_before,
            "diversity_after": compute_diversity(new_individuals),
        }

    def _build_immigrants(
        self,
        count: int,
        generation: int,
    ) -> list[Individual]:
        """
        Create ``count`` immigrant genomes for ``generation`` with the
        caller-provided seeded factory (deterministic per generation, no
        LLM calls).
        """

        factory = self.immigrant_factory_builder(generation)
        created = factory.create(size=count, generation=generation)
        return list(created.individuals)

    def _mutate_individual(
        self,
        parent: Individual,
        index: int,
    ) -> Individual:
        mutated_genome = self.mutator.mutate(
            parent.genome
        )

        return Individual(
            id=f"agent_{index:03d}",
            genome=mutated_genome,
        )
