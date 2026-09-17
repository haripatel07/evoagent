from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.evolution.engine import EvolutionEngine
from evoagent.evolution.factory import PopulationFactory
from evoagent.evolution.mutation import GenomeMutator
from evoagent.evolution.selection import TournamentSelector


def create_engine(seed: int = 42) -> EvolutionEngine:
    return EvolutionEngine(
        executor=MockExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(
            tournament_size=3,
            seed=seed,
        ),
        mutator=GenomeMutator(
            mutation_rate=0.2,
            seed=seed,
        ),
    )


def test_engine_runs_multiple_generations():
    tasks = load_benchmark(
        "benchmarks/review1_tasks.yaml"
    )

    population = PopulationFactory(
        seed=42
    ).create(size=10)

    engine = create_engine()

    result = engine.run(
        population=population,
        tasks=tasks,
        generations=3,
    )

    assert len(result.generations) == 3


def test_generation_numbers_are_sequential():
    tasks = load_benchmark(
        "benchmarks/review1_tasks.yaml"
    )

    population = PopulationFactory(
        seed=42
    ).create(size=10)

    engine = create_engine()

    result = engine.run(
        population=population,
        tasks=tasks,
        generations=4,
    )

    generations = [
        generation.generation
        for generation in result.generations
    ]

    assert generations == [0, 1, 2, 3]


def test_fitness_is_between_zero_and_one():
    tasks = load_benchmark(
        "benchmarks/review1_tasks.yaml"
    )

    population = PopulationFactory(
        seed=42
    ).create(size=10)

    engine = create_engine()

    result = engine.run(
        population=population,
        tasks=tasks,
        generations=3,
    )

    for generation in result.generations:
        assert 0.0 <= generation.best_fitness <= 1.0
        assert 0.0 <= generation.average_fitness <= 1.0


def test_empty_tasks_are_rejected():
    population = PopulationFactory(
        seed=42
    ).create(size=5)

    engine = create_engine()

    try:
        engine.run(
            population=population,
            tasks=[],
            generations=3,
        )
        assert False
    except ValueError:
        pass


def test_invalid_generation_count_is_rejected():
    tasks = load_benchmark(
        "benchmarks/review1_tasks.yaml"
    )

    population = PopulationFactory(
        seed=42
    ).create(size=5)

    engine = create_engine()

    try:
        engine.run(
            population=population,
            tasks=tasks,
            generations=0,
        )
        assert False
    except ValueError:
        pass

def test_elitism_preserves_best_fitness():
    tasks = load_benchmark(
        "benchmarks/review1_tasks.yaml"
    )

    population = PopulationFactory(
        seed=42
    ).create(size=10)

    engine = EvolutionEngine(
        executor=MockExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(
            tournament_size=3,
            seed=42,
        ),
        mutator=GenomeMutator(
            mutation_rate=1.0,
            seed=42,
        ),
        elite_count=1,
    )

    result = engine.run(
        population=population,
        tasks=tasks,
        generations=5,
    )

    best_fitnesses = [
        generation.best_fitness
        for generation in result.generations
    ]

    for previous, current in zip(
        best_fitnesses,
        best_fitnesses[1:],
    ):
        assert current >= previous

def test_zero_elitism_is_allowed():
    engine = EvolutionEngine(
        executor=MockExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(seed=42),
        mutator=GenomeMutator(seed=42),
        elite_count=0,
    )

    assert engine.elite_count == 0


def test_negative_elitism_is_rejected():
    try:
        EvolutionEngine(
            executor=MockExecutor(),
            evaluator=Evaluator(),
            fitness_calculator=FitnessCalculator(),
            selector=TournamentSelector(seed=42),
            mutator=GenomeMutator(seed=42),
            elite_count=-1,
        )
        assert False
    except ValueError:
        pass


def test_best_genome_not_recorded_by_default():
    tasks = load_benchmark(
        "benchmarks/review1_tasks.yaml"
    )

    population = PopulationFactory(
        seed=42
    ).create(size=5)

    result = create_engine().run(
        population=population,
        tasks=tasks,
        generations=2,
    )

    for generation in result.generations:
        assert generation.best_genome is None


def test_best_genome_recorded_when_enabled():
    tasks = load_benchmark(
        "benchmarks/review1_tasks.yaml"
    )

    population = PopulationFactory(
        seed=42
    ).create(size=5)

    engine = EvolutionEngine(
        executor=MockExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(seed=42),
        mutator=GenomeMutator(seed=42),
        record_best_genomes=True,
    )

    result = engine.run(
        population=population,
        tasks=tasks,
        generations=2,
    )

    for generation in result.generations:
        assert generation.best_genome is not None
        assert "model" in generation.best_genome
        assert "temperature" in generation.best_genome


def test_evaluations_not_recorded_by_default():
    tasks = load_benchmark(
        "benchmarks/review1_tasks.yaml"
    )

    population = PopulationFactory(
        seed=42
    ).create(size=5)

    result = create_engine().run(
        population=population,
        tasks=tasks,
        generations=2,
    )

    for generation in result.generations:
        assert generation.evaluations is None


def test_evaluations_recorded_when_enabled():
    tasks = load_benchmark(
        "benchmarks/review1_tasks.yaml"
    )

    population = PopulationFactory(
        seed=42
    ).create(size=5)

    engine = EvolutionEngine(
        executor=MockExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(seed=42),
        mutator=GenomeMutator(seed=42),
        record_evaluations=True,
    )

    result = engine.run(
        population=population,
        tasks=tasks,
        generations=2,
    )

    for generation in result.generations:
        assert generation.evaluations is not None
        assert len(generation.evaluations) == 5

        for individual in generation.evaluations:
            assert individual.individual_id.startswith("agent_")
            assert len(individual.task_results) == len(tasks)


def test_recording_evaluations_does_not_change_fitness():
    tasks = load_benchmark(
        "benchmarks/review1_tasks.yaml"
    )

    population = PopulationFactory(
        seed=42
    ).create(size=5)

    default_result = create_engine().run(
        population=population,
        tasks=tasks,
        generations=2,
    )

    recorded_result = EvolutionEngine(
        executor=MockExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(seed=42),
        mutator=GenomeMutator(seed=42),
        record_evaluations=True,
    ).run(
        population=population,
        tasks=tasks,
        generations=2,
    )

    for default_gen, recorded_gen in zip(
        default_result.generations,
        recorded_result.generations,
    ):
        assert default_gen.best_fitness == recorded_gen.best_fitness
        assert default_gen.average_fitness == recorded_gen.average_fitness


def test_generation_result_serialization_omits_unset_evaluations():
    tasks = load_benchmark(
        "benchmarks/review1_tasks.yaml"
    )

    population = PopulationFactory(
        seed=42
    ).create(size=5)

    result = create_engine().run(
        population=population,
        tasks=tasks,
        generations=2,
    )

    dumped = result.model_dump(exclude_none=True)

    for generation in dumped["generations"]:
        assert "evaluations" not in generation


def test_generation_result_serialization_includes_recorded_evaluations():
    tasks = load_benchmark(
        "benchmarks/review1_tasks.yaml"
    )

    population = PopulationFactory(
        seed=42
    ).create(size=5)

    engine = EvolutionEngine(
        executor=MockExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(seed=42),
        mutator=GenomeMutator(seed=42),
        record_evaluations=True,
    )

    result = engine.run(
        population=population,
        tasks=tasks,
        generations=1,
    )

    dumped = result.model_dump(exclude_none=True)

    assert "evaluations" in dumped["generations"][0]
    assert len(dumped["generations"][0]["evaluations"]) == 5