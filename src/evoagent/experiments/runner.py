import json
from pathlib import Path

from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.evolution.engine import EvolutionEngine
from evoagent.evolution.factory import PopulationFactory
from evoagent.evolution.mutation import GenomeMutator
from evoagent.evolution.result import EvolutionResult
from evoagent.evolution.selection import TournamentSelector
from evoagent.experiments.config import ExperimentConfig


class ExperimentRunner:
    """
    Runs a complete EvoAgent experiment.
    """

    def __init__(self, config: ExperimentConfig) -> None:
        self.config = config

    def run(self) -> EvolutionResult:
        """
        Execute the configured experiment.
        """

        tasks = load_benchmark(
            self.config.benchmark_path
        )

        population = PopulationFactory(
            seed=self.config.seed
        ).create(
            size=self.config.population_size
        )

        engine = EvolutionEngine(
            executor=MockExecutor(),
            evaluator=Evaluator(),
            fitness_calculator=FitnessCalculator(),
            selector=TournamentSelector(
                tournament_size=self.config.tournament_size,
                seed=self.config.seed,
            ),
            mutator=GenomeMutator(
                mutation_rate=self.config.mutation_rate,
                seed=self.config.seed,
            ),
            elite_count=1,
        )

        return engine.run(
            population=population,
            tasks=tasks,
            generations=self.config.generations,
        )

    @staticmethod
    def save_result(
        result: EvolutionResult,
        path: str | Path,
    ) -> None:
        """
        Save experiment results as JSON.
        """

        path = Path(path)
        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        with path.open(
            "w",
            encoding="utf-8",
        ) as file:
            json.dump(
                result.model_dump(),
                file,
                indent=2,
            )