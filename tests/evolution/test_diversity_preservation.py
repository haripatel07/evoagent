"""Diversity preservation (E8 / RQ-S4): immigrant injection — offline only.

Every test uses the deterministic MockExecutor: zero provider calls, zero
network, zero model pulls. Status of the mechanism itself:
IMPLEMENTED + TESTED, EMPIRICALLY UNVERIFIED — no live-LLM run has ever
exercised it, and no E8 experiment has been executed.
"""

import socket

import pytest

from evoagent.agents.genome import AgentGenome
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.evolution.engine import EvolutionEngine
from evoagent.evolution.factory import (
    IMMIGRANT_SEED_STRIDE,
    PopulationFactory,
    immigrant_factory_builder,
)
from evoagent.evolution.mutation import GenomeMutator
from evoagent.evolution.scoring import IndividualScore
from evoagent.evolution.selection import TournamentSelector
from evoagent.experiments.config import ExperimentConfig

PRESERVATION_KEYS = (
    "preservation_triggered",
    "immigrant_count",
    "diversity_before",
    "diversity_after",
)

# Frozen genes make every genome identical, so the created population's
# diversity is exactly 1/population and preservation triggers are
# deterministic instead of luck-dependent.
FIXED_GENES = {
    "planning_strategy": "direct",
    "reasoning_strategy": "structured",
    "verification_strategy": "none",
    "temperature": 0.5,
}


def tasks():
    return load_benchmark("benchmarks/review1_tasks.yaml")


def make_engine_raw(**kwargs):
    """Engine built exactly as before preservation existed (no new kwargs)."""

    return EvolutionEngine(
        executor=MockExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(tournament_size=3, seed=42),
        mutator=GenomeMutator(
            mutation_rate=kwargs.pop("mutation_rate", 0.0),
            seed=42,
        ),
        elite_count=kwargs.pop("elite_count", 1),
        record_diversity=True,
        record_lineage=True,
        **kwargs,
    )


def make_engine(
    *,
    preservation=False,
    threshold=0.5,
    rate=0.25,
    elite=1,
    mutation_rate=0.0,
    seed=42,
):
    return EvolutionEngine(
        executor=MockExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(tournament_size=3, seed=seed),
        mutator=GenomeMutator(mutation_rate=mutation_rate, seed=seed),
        elite_count=elite,
        record_diversity=True,
        record_lineage=True,
        diversity_preservation=preservation,
        diversity_threshold=threshold,
        immigrant_rate=rate,
        immigrant_factory_builder=(
            immigrant_factory_builder(seed) if preservation else None
        ),
    )


def homogeneous(size=4, seed=42):
    return PopulationFactory(
        seed=seed,
        fixed_genes=FIXED_GENES,
    ).create(size=size)


def origins_of(generation):
    return [record.origin for record in generation.lineage or []]


# ---------------------------------------------------------------------------
# 1, 14: disabled preservation changes nothing
# ---------------------------------------------------------------------------


def test_disabled_preservation_is_identical_to_the_legacy_engine():
    benchmark = tasks()

    legacy = make_engine_raw().run(
        population=homogeneous(), tasks=benchmark, generations=4,
    )
    explicit_off = make_engine(preservation=False).run(
        population=homogeneous(), tasks=benchmark, generations=4,
    )

    # Byte-identical result: adding the preservation parameters with their
    # defaults cannot alter any existing behavior.
    assert legacy.model_dump(exclude_none=True) == (
        explicit_off.model_dump(exclude_none=True)
    )


def test_disabled_preservation_metadata_is_absent():
    result = make_engine(preservation=False).run(
        population=homogeneous(),
        tasks=tasks(),
        generations=3,
    )

    for generation in result.generations:
        assert generation.preservation_triggered is None
        assert generation.immigrant_count is None
        assert generation.diversity_before is None
        assert generation.diversity_after is None
        dump = generation.model_dump(exclude_none=True)
        for key in PRESERVATION_KEYS:
            assert key not in dump


# ---------------------------------------------------------------------------
# 2, 3, 18: threshold behavior
# ---------------------------------------------------------------------------


def test_no_immigrants_when_diversity_is_at_or_above_threshold():
    # Homogeneous population: diversity is exactly 0.25 for 4 individuals.
    # threshold == diversity means diversity < threshold is False.
    result = make_engine(preservation=True, threshold=0.25).run(
        population=homogeneous(4),
        tasks=tasks(),
        generations=3,
    )

    for generation in result.generations[1:]:
        assert generation.preservation_triggered is False
        assert generation.immigrant_count == 0
        assert generation.diversity_before == 0.25
        assert generation.diversity_after == 0.25

    assert "immigrant" not in {
        origin
        for generation in result.generations
        for origin in origins_of(generation)
    }


def test_preservation_triggers_when_diversity_is_below_threshold():
    result = make_engine(preservation=True, threshold=0.5).run(
        population=homogeneous(4),
        tasks=tasks(),
        generations=3,
    )

    first = result.generations[1]
    assert first.diversity_before == 0.25
    assert first.diversity_before < 0.5
    assert first.preservation_triggered is True
    assert first.immigrant_count == 1
    assert "immigrant" in origins_of(first)
    # The recorded generation diversity is computed after the step.
    assert first.diversity == first.diversity_after


def test_threshold_boundary_is_strictly_less_than():
    benchmark = tasks()

    at_boundary = make_engine(preservation=True, threshold=0.25).run(
        population=homogeneous(4), tasks=benchmark, generations=2,
    )
    assert at_boundary.generations[1].diversity_before == 0.25
    assert at_boundary.generations[1].preservation_triggered is False

    just_above = make_engine(preservation=True, threshold=0.2500001).run(
        population=homogeneous(4), tasks=benchmark, generations=2,
    )
    assert just_above.generations[1].diversity_before == 0.25
    assert just_above.generations[1].preservation_triggered is True
    assert just_above.generations[1].immigrant_count == 1


# ---------------------------------------------------------------------------
# 4, 5, 15, 16, 17: immigrant count formula and slot clamping
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("size", "rate", "expected_k", "threshold"),
    [
        (4, 0.25, 1, 0.5),   # round(1.0) = 1
        (8, 0.25, 2, 0.5),   # round(2.0) = 2
        (3, 0.25, 1, 0.5),   # round(0.75) = 1
        (2, 0.25, 1, 0.6),   # round(0.5) = 0 -> max(1, ...) = 1
        (8, 0.5, 4, 0.5),    # round(4.0) = 4
    ],
)
def test_immigrant_count_is_round_of_rate_times_population(
    size, rate, expected_k, threshold,
):
    result = make_engine(
        preservation=True, threshold=threshold, rate=rate,
    ).run(
        population=homogeneous(size),
        tasks=tasks(),
        generations=2,
    )

    first = result.generations[1]
    assert first.preservation_triggered is True
    assert first.immigrant_count == expected_k
    assert origins_of(first).count("immigrant") == expected_k


def test_immigrant_count_is_clamped_to_non_elite_slots():
    # pop 8, elite 6, rate 0.5 -> k = 4, but only 2 non-elite slots exist.
    result = make_engine(
        preservation=True, threshold=0.5, rate=0.5, elite=6,
    ).run(
        population=homogeneous(8),
        tasks=tasks(),
        generations=2,
    )

    first = result.generations[1]
    assert first.preservation_triggered is True
    assert first.immigrant_count == 2
    assert origins_of(first).count("immigrant") == 2
    assert origins_of(first).count("elitism") == 6


def test_population_one_edge_case_never_injects():
    # A single individual always has diversity 1.0, so no valid threshold
    # can be crossed; the run must still work with elite 0 and elite 1
    # (elite == population previously crashed the selector).
    for elite in (0, 1):
        result = make_engine(preservation=True, elite=elite).run(
            population=homogeneous(1),
            tasks=tasks(),
            generations=3,
        )

        assert len(result.generations) == 3
        for generation in result.generations[1:]:
            assert generation.diversity_before == 1.0
            assert generation.preservation_triggered is False
            assert generation.immigrant_count == 0


def test_elite_count_zero_edge_case():
    result = make_engine(preservation=True, elite=0, threshold=0.5).run(
        population=homogeneous(4),
        tasks=tasks(),
        generations=3,
    )

    first = result.generations[1]
    assert first.preservation_triggered is True
    assert first.immigrant_count == 1
    # No elites: every slot is replaceable, and the deterministic tie-break
    # (equal fitness for identical genomes) selects the lowest slot index.
    assert first.lineage[0].origin == "immigrant"
    assert "elitism" not in {
        origin
        for generation in result.generations
        for origin in origins_of(generation)
    }


def test_elite_count_equal_to_population_edge_case():
    # elite == population: nothing is selected, nothing is replaceable,
    # and the run must complete (the selector refuses a zero count).
    result = make_engine(preservation=True, elite=4, threshold=0.5).run(
        population=homogeneous(4),
        tasks=tasks(),
        generations=3,
    )

    assert len(result.generations) == 3
    for generation in result.generations[1:]:
        assert generation.preservation_triggered is False
        assert generation.immigrant_count == 0
        assert generation.diversity_before == 0.25
        assert set(origins_of(generation)) == {"elitism"}


# ---------------------------------------------------------------------------
# 6, 7: worst non-elite replaced, elites untouched
# ---------------------------------------------------------------------------


def test_worst_fitness_non_elite_slot_is_replaced():
    benchmark = tasks()
    population = homogeneous(4)
    scores = [
        {"agent_001": 0.9, "agent_002": 0.8, "agent_003": 0.1, "agent_004": 0.2},
    ][0]
    score_list = [
        IndividualScore(individual_id=individual_id, fitness=fitness)
        for individual_id, fitness in scores.items()
    ]

    engine = make_engine(preservation=True, threshold=0.5, rate=0.25, elite=1)
    next_population = engine._create_next_generation(
        population, score_list, apply_preservation=True,
    )

    # Reproduce the seeded selection to know each child slot's parent.
    selector = TournamentSelector(tournament_size=3, seed=42)
    selected = selector.select(
        individuals=population.individuals,
        scores=score_list,
        count=3,
    )
    proxies = [
        (scores[parent.id], slot)
        for slot, parent in enumerate(selected, start=1)
    ]
    worst_slot = min(proxies)[1]

    provenance = engine._provenance
    immigrant_slots = [
        index
        for index in range(len(next_population.individuals))
        if provenance[f"agent_{index + 1:03d}"]["origin"] == "immigrant"
    ]

    assert immigrant_slots == [worst_slot]

    # The elite (highest fitness) survives untouched.
    elite = next_population.individuals[0]
    assert provenance["agent_001"]["origin"] == "elitism"
    assert elite.genome == population.get("agent_001").genome

    # Every other non-elite slot keeps its mutation lineage.
    for index in range(len(next_population.individuals)):
        if index in immigrant_slots or index == 0:
            continue
        assert provenance[f"agent_{index + 1:03d}"]["origin"] == "mutation"


def test_elites_are_never_replaced_across_triggered_generations():
    result = make_engine(preservation=True, threshold=0.5, elite=2).run(
        population=homogeneous(6),
        tasks=tasks(),
        generations=4,
    )

    for generation in result.generations[1:]:
        assert origins_of(generation).count("elitism") == 2
        # Never more immigrants than the non-elite slots.
        assert generation.immigrant_count <= 6 - 2


# ---------------------------------------------------------------------------
# 8, 9, 10: immigrant lineage and genome validity
# ---------------------------------------------------------------------------


def test_immigrants_have_origin_immigrant_and_no_parents():
    result = make_engine(preservation=True, threshold=0.5).run(
        population=homogeneous(4),
        tasks=tasks(),
        generations=4,
    )

    immigrants = [
        record
        for generation in result.generations
        for record in generation.lineage or []
        if record.origin == "immigrant"
    ]

    assert immigrants, "expected at least one immigrant event"
    for record in immigrants:
        assert record.origin == "immigrant"
        assert record.parent_ids == []
        assert record.qualified_id.startswith(f"g{record.generation}:")


def test_immigrant_genomes_are_valid_agent_genomes():
    engine = make_engine(preservation=True)

    immigrants = engine._build_immigrants(3, generation=1)

    assert len(immigrants) == 3
    for immigrant in immigrants:
        assert isinstance(immigrant.genome, AgentGenome)
        assert immigrant.genome.model == "mock-model"
        roundtrip = AgentGenome.model_validate(immigrant.genome.model_dump())
        assert roundtrip == immigrant.genome


def test_immigrants_are_not_llm_products_and_are_valid_individuals():
    engine = make_engine(preservation=True)
    immigrant = engine._build_immigrants(1, generation=2)[0]

    # PopulationFactory genomes only: fixed prompt, strategy genes, temperature.
    assert immigrant.genome.system_prompt == "You are a coding assistant."
    assert immigrant.id


# ---------------------------------------------------------------------------
# 11, 12: determinism and lineage identity
# ---------------------------------------------------------------------------


def test_immigrants_are_deterministic_under_a_fixed_seed():
    first = make_engine(preservation=True)._build_immigrants(4, generation=1)
    second = make_engine(preservation=True)._build_immigrants(4, generation=1)

    assert [i.genome.model_dump() for i in first] == [
        i.genome.model_dump() for i in second
    ]

    # And a full run repeats byte-for-byte.
    benchmark = tasks()
    run_a = make_engine(preservation=True).run(
        population=homogeneous(), tasks=benchmark, generations=4,
    )
    run_b = make_engine(preservation=True).run(
        population=homogeneous(), tasks=benchmark, generations=4,
    )
    assert run_a.model_dump(exclude_none=True) == (
        run_b.model_dump(exclude_none=True)
    )


def test_generations_use_distinct_immigrant_streams_and_unique_lineage_ids():
    builder = immigrant_factory_builder(42)

    gen1_a = builder(1).create(size=4)
    gen1_b = builder(1).create(size=4)
    gen2 = builder(2).create(size=4)

    # Same generation: identical (deterministic). Different generation:
    # a distinct derived seed draws a distinct stream.
    assert [i.genome.model_dump_json() for i in gen1_a.individuals] == [
        i.genome.model_dump_json() for i in gen1_b.individuals
    ]
    assert [i.genome.model_dump_json() for i in gen1_a.individuals] != [
        i.genome.model_dump_json() for i in gen2.individuals
    ]

    result = make_engine(preservation=True, threshold=0.5).run(
        population=homogeneous(4),
        tasks=tasks(),
        generations=5,
    )
    qualified_ids = [
        record.qualified_id
        for generation in result.generations
        for record in generation.lineage or []
    ]
    assert len(qualified_ids) == len(set(qualified_ids)) == 4 * 5
    assert IMMIGRANT_SEED_STRIDE > 0


# ---------------------------------------------------------------------------
# 13: metadata serialization
# ---------------------------------------------------------------------------


def test_preservation_metadata_is_serialized():
    result = make_engine(preservation=True, threshold=0.5).run(
        population=homogeneous(4),
        tasks=tasks(),
        generations=3,
    )

    first = result.generations[1]
    dump = first.model_dump(exclude_none=True)
    for key in PRESERVATION_KEYS:
        assert key in dump

    assert dump["preservation_triggered"] is True
    assert dump["immigrant_count"] == 1
    assert dump["diversity_before"] == 0.25
    assert dump["diversity_after"] == 0.5
    assert dump["diversity"] == dump["diversity_after"]

    # Generation 0 is never a preservation target: fields stay None and
    # disappear from an exclude_none dump.
    generation_zero = result.generations[0]
    assert generation_zero.preservation_triggered is None
    assert generation_zero.immigrant_count is None
    for key in PRESERVATION_KEYS:
        assert key not in generation_zero.model_dump(exclude_none=True)


# ---------------------------------------------------------------------------
# 19, 20: invalid configuration is rejected
# ---------------------------------------------------------------------------


def test_invalid_diversity_threshold_is_rejected():
    with pytest.raises(ValueError, match="diversity_threshold"):
        make_engine(preservation=True, threshold=1.5)

    with pytest.raises(ValueError, match="diversity_threshold"):
        make_engine(preservation=True, threshold=-0.1)

    with pytest.raises(ValueError):
        ExperimentConfig(diversity_threshold=1.5)

    with pytest.raises(ValueError):
        ExperimentConfig(diversity_threshold=-0.1)


def test_invalid_immigrant_rate_is_rejected():
    with pytest.raises(ValueError, match="immigrant_rate"):
        make_engine(preservation=True, rate=-0.01)

    with pytest.raises(ValueError, match="immigrant_rate"):
        make_engine(preservation=True, rate=1.5)

    with pytest.raises(ValueError):
        ExperimentConfig(immigrant_rate=-0.01)

    with pytest.raises(ValueError):
        ExperimentConfig(immigrant_rate=1.5)


def test_preservation_without_an_immigrant_factory_is_refused():
    with pytest.raises(ValueError, match="immigrant_factory_builder"):
        EvolutionEngine(
            executor=MockExecutor(),
            evaluator=Evaluator(),
            fitness_calculator=FitnessCalculator(),
            selector=TournamentSelector(tournament_size=3, seed=42),
            mutator=GenomeMutator(mutation_rate=0.2, seed=42),
            diversity_preservation=True,
            immigrant_factory_builder=None,
        )


# ---------------------------------------------------------------------------
# 21: no LLM / no network
# ---------------------------------------------------------------------------


def test_preservation_run_makes_no_llm_or_network_calls(monkeypatch):
    calls = {"count": 0}

    class CountingExecutor(MockExecutor):
        def execute(self, agent_id, genome, task):
            calls["count"] += 1
            return super().execute(
                agent_id=agent_id, genome=genome, task=task,
            )

    def refuse(*_args, **_kwargs):
        raise AssertionError("network access attempted during offline test")

    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)

    benchmark = tasks()
    engine = EvolutionEngine(
        executor=CountingExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(tournament_size=3, seed=42),
        mutator=GenomeMutator(mutation_rate=0.0, seed=42),
        elite_count=1,
        record_diversity=True,
        record_lineage=True,
        diversity_preservation=True,
        diversity_threshold=0.5,
        immigrant_rate=0.25,
        immigrant_factory_builder=immigrant_factory_builder(42),
    )

    result = engine.run(
        population=homogeneous(4), tasks=benchmark, generations=3,
    )

    assert len(result.generations) == 3
    # Exactly population x tasks x generations evaluations; immigrants and
    # the preservation step add nothing.
    assert calls["count"] == 4 * len(benchmark) * 3


# ---------------------------------------------------------------------------
# 22: 10-generation integration + final-generation safety
# ---------------------------------------------------------------------------


def test_ten_generation_integration_with_preservation_enabled():
    result = make_engine(preservation=True, threshold=0.5).run(
        population=homogeneous(4),
        tasks=tasks(),
        generations=10,
    )

    assert len(result.generations) == 10
    assert result.generations[0].preservation_triggered is None

    triggered = 0
    for generation in result.generations[1:]:
        assert generation.preservation_triggered is not None
        assert generation.immigrant_count is not None
        assert generation.diversity_before is not None
        assert generation.diversity_after is not None
        assert generation.immigrant_count == (
            1 if generation.preservation_triggered else 0
        )
        # The recorded diversity is always the post-step population.
        assert generation.diversity == generation.diversity_after
        immigrants = [
            record
            for record in generation.lineage
            if record.origin == "immigrant"
        ]
        assert len(immigrants) == generation.immigrant_count
        if generation.preservation_triggered:
            triggered += 1

    assert triggered >= 1

    qualified_ids = [
        record.qualified_id
        for generation in result.generations
        for record in generation.lineage
    ]
    assert len(qualified_ids) == len(set(qualified_ids)) == 4 * 10

    allowed = {"initial", "elitism", "mutation", "crossover", "immigrant"}
    for generation in result.generations:
        assert set(origins_of(generation)) <= allowed


def test_preservation_never_runs_for_the_discarded_final_population():
    generations = 3
    requested_for: list[int] = []

    def counting_builder(generation: int):
        requested_for.append(generation)
        return PopulationFactory(seed=42 + IMMIGRANT_SEED_STRIDE * (generation + 1))

    engine = EvolutionEngine(
        executor=MockExecutor(),
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(tournament_size=3, seed=42),
        mutator=GenomeMutator(mutation_rate=0.0, seed=42),
        elite_count=1,
        record_diversity=True,
        record_lineage=True,
        diversity_preservation=True,
        diversity_threshold=1.0,  # always below threshold while diversity < 1
        immigrant_rate=0.25,
        immigrant_factory_builder=counting_builder,
    )

    result = engine.run(
        population=homogeneous(4), tasks=tasks(), generations=generations,
    )

    assert len(result.generations) == generations
    # Generations 1..(generations-1) may be preserved; the population
    # created after the last evaluated generation never is.
    assert requested_for, "expected at least one preservation step"
    assert all(1 <= generation <= generations - 1 for generation in requested_for)
    assert generations not in requested_for
    assert engine._pending_preservation is None
