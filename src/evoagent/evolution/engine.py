from evoagent.agents.executor import AgentExecutor
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.evolution.individual import Individual
from evoagent.evolution.mutation import GenomeMutator
from evoagent.evolution.population import Population
from evoagent.evaluation.result import EvaluationResult
from evoagent.evolution.result import (
    EvolutionResult,
    GenerationResult,
    IndividualEvaluation,
)
from evoagent.evolution.scoring import IndividualScore
from evoagent.evolution.selection import TournamentSelector
from evoagent.evolution.result import compute_diversity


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
    ) -> None:
        if elite_count < 0:
            raise ValueError("Elite count cannot be negative.")

        self.executor = executor
        self.evaluator = evaluator
        self.fitness_calculator = fitness_calculator
        self.selector = selector
        self.mutator = mutator
        self.elite_count = elite_count
        self.record_best_genomes = record_best_genomes
        self.record_evaluations = record_evaluations

    def run(
        self,
        population: Population,
        tasks: list[BenchmarkTask],
        generations: int,
    ) -> EvolutionResult:
        """
        Run the evolutionary process.

        Args:
            population: Initial population.
            tasks: Benchmark tasks.
            generations: Number of generations to execute.

        Returns:
            EvolutionResult containing generation statistics.
        """

        if not tasks:
            raise ValueError("At least one benchmark task is required.")

        if generations < 1:
            raise ValueError("Generations must be at least 1.")

        history: list[GenerationResult] = []

        current_population = population

        for _ in range(generations):
            scores, evaluations = self._evaluate_population(
                current_population,
                tasks,
            )

            generation_result = self._build_generation_result(
                current_population,
                scores,
                evaluations,
            )

            history.append(generation_result)

            current_population = self._create_next_generation(
                current_population,
                scores,
            )

        return EvolutionResult(
            generations=history,
        )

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
        """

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

        return GenerationResult(
            generation=population.generation,
            best_fitness=best.fitness,
            average_fitness=average,
            best_agent_id=best.individual_id,
            best_genome=best_genome,
            evaluations=individual_evaluations,
        )

    def _create_next_generation(
        self,
        population: Population,
        scores: list[IndividualScore],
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

        selected = self.selector.select(
            individuals=population.individuals,
            scores=scores,
            count=selected_count,
        )

        new_individuals = list(elites)

        for index, parent in enumerate(
            selected,
            start=elite_count + 1,
        ):
            new_individuals.append(
                self._mutate_individual(
                    parent,
                    index,
                )
            )

        # Reassign IDs to keep every generation internally consistent.
        new_individuals = [
            Individual(
                id=f"agent_{index:03d}",
                genome=individual.genome,
            )
            for index, individual in enumerate(
                new_individuals,
                start=1,
            )
        ]

        return Population(
            generation=population.generation + 1,
            individuals=new_individuals,
        )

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