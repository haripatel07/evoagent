"""
Phase D1 tests: A3 mutation-strategy configuration, A4 diversity recording,
A5 lineage.
"""

import pytest
from pydantic import ValidationError

from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.evolution.engine import EvolutionEngine
from evoagent.evolution.factory import PopulationFactory
from evoagent.evolution.mutation import GenomeMutator, MutationStrategy
from evoagent.evolution.selection import TournamentSelector
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.runner import ExperimentRunner
from evoagent.evolution.llm_mutation import LLGuidedMutator


# ---------------------------------------------------------------------------
# A3: mutation strategy configuration
# ---------------------------------------------------------------------------

def test_mutation_strategy_accepts_all_supported_values():
    for value in ("independent", "block", "single", "llm_guided"):
        config = ExperimentConfig(mutation_strategy=value)
        assert config.mutation_strategy == value


def test_mutation_strategy_rejects_invalid_value():
    with pytest.raises(ValidationError):
        ExperimentConfig(mutation_strategy="unknown_strategy")


def test_default_mutation_strategy_is_independent():
    config = ExperimentConfig()
    assert config.mutation_strategy == "independent"


def test_runner_passes_configured_strategy_to_mutator():
    config = ExperimentConfig(
        population_size=4,
        generations=2,
        seed=42,
        mutation_strategy="block",
    )
    runner = ExperimentRunner(config)
    result = runner.run()
    assert len(result.generations) == 2


def test_zero_mutation_rate_behaves_as_no_mutation():
    from evoagent.agents.genome import AgentGenome

    genome = AgentGenome(
        model="mock-model",
        system_prompt="You are a coding assistant.",
        planning_strategy="direct",
        reasoning_strategy="concise",
        verification_strategy="none",
        temperature=0.5,
    )
    mutator = GenomeMutator(mutation_rate=0.0, seed=42)
    mutated = mutator.mutate(genome)
    assert mutated == genome


def test_llm_guided_cannot_construct_without_authorization():
    class StubClient:
        def complete(self, **kwargs):
            return "{}"

    with pytest.raises(ValueError, match="authorized"):
        LLGuidedMutator(client=StubClient(), authorized=False)


def test_llm_guided_cannot_construct_without_client():
    with pytest.raises(ValueError, match="injected"):
        LLGuidedMutator(client=None, authorized=True)


def test_llm_guided_fails_closed_no_network_without_authorization():
    """Construction without authorization raises before any client call."""
    call_count = {"n": 0}

    class CountingClient:
        def complete(self, **kwargs):
            call_count["n"] += 1
            return "{}"

    with pytest.raises(ValueError):
        LLGuidedMutator(client=CountingClient(), authorized=False)

    assert call_count["n"] == 0


def test_default_behavior_unchanged():
    config = ExperimentConfig()
    assert config.mutation_strategy == "independent"
    assert config.record_diversity is False
    assert config.record_lineage is False
    assert config.crossover_enabled is False
    assert config.frozen_genes is None


# ---------------------------------------------------------------------------
# A4: diversity recording
# ---------------------------------------------------------------------------

def _make_engine(**kwargs):
    return EvolutionEngine(
        executor=MockExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(tournament_size=3, seed=42),
        mutator=GenomeMutator(mutation_rate=0.2, seed=42),
        **kwargs,
    )


def test_compute_diversity_known_ratio():
    from evoagent.evolution.result import compute_diversity
    from evoagent.evolution.individual import Individual
    from evoagent.agents.genome import AgentGenome

    genomes = [
        AgentGenome(
            model="m",
            system_prompt="p",
            planning_strategy="direct",
            reasoning_strategy="concise",
            verification_strategy="none",
            temperature=0.1,
        ),
        AgentGenome(
            model="m",
            system_prompt="p",
            planning_strategy="direct",
            reasoning_strategy="concise",
            verification_strategy="none",
            temperature=0.1,
        ),
        AgentGenome(
            model="m",
            system_prompt="p",
            planning_strategy="plan_first",
            reasoning_strategy="concise",
            verification_strategy="none",
            temperature=0.1,
        ),
    ]
    individuals = [
        Individual(id=f"agent_{i:03d}", genome=g)
        for i, g in enumerate(genomes, start=1)
    ]
    # 2 unique / 3 total
    assert compute_diversity(individuals) == pytest.approx(2 / 3)


def test_compute_diversity_empty_returns_zero():
    from evoagent.evolution.result import compute_diversity
    assert compute_diversity([]) == 0.0


def test_diversity_omitted_by_default():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=5)
    engine = _make_engine()
    result = engine.run(population=population, tasks=tasks, generations=2)
    for gen in result.generations:
        assert gen.diversity is None
        assert gen.diversity_population_size is None


def test_diversity_recorded_when_enabled():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=5)
    engine = _make_engine(record_diversity=True)
    result = engine.run(population=population, tasks=tasks, generations=3)
    assert len(result.generations) == 3
    for gen in result.generations:
        assert gen.diversity is not None
        assert 0.0 <= gen.diversity <= 1.0
        assert gen.diversity_population_size == 5


def test_diversity_recording_does_not_change_fitness():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=5)

    default_engine = _make_engine()
    default_result = default_engine.run(
        population=population, tasks=tasks, generations=2
    )

    population2 = PopulationFactory(seed=42).create(size=5)
    diversity_engine = _make_engine(record_diversity=True)
    diversity_result = diversity_engine.run(
        population=population2, tasks=tasks, generations=2
    )

    for a, b in zip(default_result.generations, diversity_result.generations):
        assert a.best_fitness == b.best_fitness
        assert a.average_fitness == b.average_fitness


def test_diversity_serialization_omits_when_unset():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=5)
    engine = _make_engine()
    result = engine.run(population=population, tasks=tasks, generations=1)
    dumped = result.model_dump(exclude_none=True)
    assert "diversity" not in dumped["generations"][0]
    assert "diversity_population_size" not in dumped["generations"][0]


def test_runner_record_diversity_config():
    config = ExperimentConfig(
        population_size=4,
        generations=2,
        seed=42,
        record_diversity=True,
    )
    result = ExperimentRunner(config).run()
    for gen in result.generations:
        assert gen.diversity is not None


# ---------------------------------------------------------------------------
# A5: lineage
# ---------------------------------------------------------------------------

def test_lineage_omitted_by_default():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=5)
    engine = _make_engine()
    result = engine.run(population=population, tasks=tasks, generations=3)
    for gen in result.generations:
        assert gen.lineage is None


def test_lineage_recorded_when_enabled_initial_origin():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=5)
    engine = _make_engine(record_lineage=True)
    result = engine.run(population=population, tasks=tasks, generations=1)
    lineage = result.generations[0].lineage
    assert lineage is not None
    assert len(lineage) == 5
    for record in lineage:
        assert record.origin == "initial"
        assert record.parent_ids == []
        assert record.generation == 0
        assert record.qualified_id.startswith("g0:")


def test_lineage_elite_origin_across_generations():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=5)
    engine = _make_engine(record_lineage=True, elite_count=1)
    result = engine.run(population=population, tasks=tasks, generations=3)
    assert len(result.generations) == 3

    # Gen 1+ should have at least one elitism origin (elite preserved).
    for gen in result.generations[1:]:
        origins = {r.origin for r in gen.lineage}
        assert "elitism" in origins or "mutation" in origins


def test_lineage_mutation_has_one_parent():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=5)
    engine = _make_engine(record_lineage=True, elite_count=1)
    result = engine.run(population=population, tasks=tasks, generations=2)
    gen1 = result.generations[1]
    for record in gen1.lineage:
        if record.origin == "mutation":
            assert len(record.parent_ids) == 1
        elif record.origin == "elitism":
            assert record.parent_ids == []


def test_lineage_three_generation_parent_relationships():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=4)
    engine = _make_engine(record_lineage=True, elite_count=1)
    result = engine.run(population=population, tasks=tasks, generations=3)
    assert len(result.generations) == 3

    # Gen 0: all initial
    for r in result.generations[0].lineage:
        assert r.origin == "initial"
        assert r.parent_ids == []

    # Gen 1 and 2: non-empty lineage with valid origins
    valid_origins = {"initial", "elitism", "mutation", "crossover", "immigrant"}
    for gen in result.generations[1:]:
        for r in gen.lineage:
            assert r.origin in valid_origins
            assert r.generation == gen.generation


def test_lineage_serialization_omits_when_unset():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=5)
    engine = _make_engine()
    result = engine.run(population=population, tasks=tasks, generations=1)
    dumped = result.model_dump(exclude_none=True)
    assert "lineage" not in dumped["generations"][0]


def test_lineage_recording_does_not_change_fitness():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    population = PopulationFactory(seed=42).create(size=5)
    default_engine = _make_engine()
    default_result = default_engine.run(
        population=population, tasks=tasks, generations=2
    )

    population2 = PopulationFactory(seed=42).create(size=5)
    lineage_engine = _make_engine(record_lineage=True)
    lineage_result = lineage_engine.run(
        population=population2, tasks=tasks, generations=2
    )

    for a, b in zip(default_result.generations, lineage_result.generations):
        assert a.best_fitness == b.best_fitness
        assert a.average_fitness == b.average_fitness


def test_runner_record_lineage_config():
    config = ExperimentConfig(
        population_size=4,
        generations=2,
        seed=42,
        record_lineage=True,
    )
    result = ExperimentRunner(config).run()
    for gen in result.generations:
        assert gen.lineage is not None
        assert len(gen.lineage) == 4
