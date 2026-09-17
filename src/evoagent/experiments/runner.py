import json
from pathlib import Path

from evoagent.agents.executor import AgentExecutor
from evoagent.agents.llm_executor import LLMExecutor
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

    def __init__(
        self,
        config: ExperimentConfig,
        executor: AgentExecutor | None = None,
    ) -> None:
        self.config = config
        self.executor = executor
        self.used_executor: AgentExecutor | None = None

    def run(self) -> EvolutionResult:
        """
        Execute the configured experiment.
        """

        tasks = load_benchmark(
            self.config.benchmark_path
        )

        population = PopulationFactory(
            seed=self.config.seed,
            model=self.config.model,
            temperature_min=self.config.temperature_min,
            temperature_max=self.config.temperature_max,
        ).create(
            size=self.config.population_size
        )

        engine = EvolutionEngine(
            executor=self._build_executor(),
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
            elite_count=self.config.elite_count,
            record_best_genomes=self.config.record_best_genomes,
            record_evaluations=self.config.record_evaluations,
        )

        return engine.run(
            population=population,
            tasks=tasks,
            generations=self.config.generations,
        )

    def _build_executor(self) -> AgentExecutor:
        """
        Build the executor for the configured experiment.

        An explicitly injected executor always takes precedence. Otherwise
        the executor is selected from the experiment configuration. The
        default executor is the deterministic MockExecutor.
        """

        if self.executor is not None:
            self.used_executor = self.executor
            return self.executor

        if self.config.executor_name == "llm":
            self.used_executor = LLMExecutor.from_env(
                execution=self.config.llm
            )
            return self.used_executor

        self.used_executor = MockExecutor()
        return self.used_executor

    @staticmethod
    def save_result(
        result: EvolutionResult,
        path: str | Path,
    ) -> None:
        """
        Save experiment results as JSON.

        None-valued fields (for example unset metadata) are omitted so the
        deterministic Review 1 output remains byte-for-byte identical.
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
                result.model_dump(exclude_none=True),
                file,
                indent=2,
            )
