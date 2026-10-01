"""
Phase D4 tests: A2 LLM-guided mutation, A12 random-search baseline,
A13 ablation / frozen genes.

All LLM paths use stub clients only — no network, no real models.
"""

import json

import pytest
from pydantic import ValidationError

from evoagent.agents.genome import AgentGenome
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.evolution.factory import PopulationFactory
from evoagent.evolution.llm_mutation import LLGuidedMutator
from evoagent.evolution.mutation import (
    ABLATION_GENES,
    GenomeMutator,
    MutationStrategy,
    validate_frozen_genes,
)
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.random_search import (
    RandomSearchResult,
    run_random_search,
)
from evoagent.experiments.runner import ExperimentRunner
from evoagent.llm.budget import (
    BudgetExhaustedError,
    BudgetedLLMClient,
    ExecutionBudget,
)
from evoagent.llm.client import LLMError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _genome(**overrides):
    base = {
        "model": "mock-model",
        "system_prompt": "You are a coding assistant.",
        "planning_strategy": "direct",
        "reasoning_strategy": "concise",
        "verification_strategy": "none",
        "temperature": 0.5,
    }
    base.update(overrides)
    return AgentGenome.model_validate(base)


def _llm_genome_json(**overrides):
    base = {
        "model": "mock-model",
        "system_prompt": "You are a coding assistant.",
        "planning_strategy": "plan_first",
        "reasoning_strategy": "structured",
        "verification_strategy": "self_check",
        "temperature": 0.7,
    }
    base.update(overrides)
    return json.dumps(base)


class StubClient:
    """Deterministic stub: returns a fixed response or raises once."""

    def __init__(self, response=None, exception=None):
        self._response = response
        self._exception = exception
        self.calls = 0

    def complete(self, **kwargs):
        self.calls += 1
        if self._exception is not None:
            raise self._exception
        return self._response


class CountingExecutor(MockExecutor):
    def __init__(self):
        super().__init__()
        self.calls = 0

    def execute(self, agent_id, genome, task):
        self.calls += 1
        return super().execute(agent_id, genome, task)


# ---------------------------------------------------------------------------
# A2: LLM-guided mutation
# ---------------------------------------------------------------------------

def test_llm_guided_success_no_fallback():
    client = StubClient(response=_llm_genome_json())
    mutator = LLGuidedMutator(client=client, authorized=True, seed=42)
    result = mutator.mutate(_genome())

    assert client.calls == 1
    assert result.planning_strategy == "plan_first"
    assert result.reasoning_strategy == "structured"
    assert result.verification_strategy == "self_check"
    assert result.temperature == 0.7
    stats = mutator.stats()
    assert stats["llm_guided_mutation_calls"] == 1
    assert stats["llm_guided_mutation_fallbacks"] == 0
    assert stats["random_mutation_calls"] == 0


def test_llm_guided_strips_markdown_fences_without_fallback():
    fenced = "```json\n" + _llm_genome_json() + "\n```"
    client = StubClient(response=fenced)
    mutator = LLGuidedMutator(client=client, authorized=True, seed=42)
    result = mutator.mutate(_genome())

    assert mutator.llm_guided_mutation_fallbacks == 0
    assert result.planning_strategy == "plan_first"


def test_llm_guided_provider_error_increments_fallback():
    client = StubClient(
        exception=LLMError("provider down", retryable=True)
    )
    mutator = LLGuidedMutator(client=client, authorized=True, seed=42)
    result = mutator.mutate(_genome())

    assert isinstance(result, AgentGenome)
    stats = mutator.stats()
    assert stats["llm_guided_mutation_calls"] == 1
    assert stats["llm_guided_mutation_fallbacks"] == 1
    assert stats["random_mutation_calls"] == 1


def test_llm_guided_invalid_json_increments_fallback():
    client = StubClient(response="not-json{{")
    mutator = LLGuidedMutator(client=client, authorized=True, seed=42)
    result = mutator.mutate(_genome())

    assert isinstance(result, AgentGenome)
    assert mutator.llm_guided_mutation_fallbacks == 1
    assert mutator.random_mutation_calls == 1


def test_llm_guided_non_object_json_increments_fallback():
    client = StubClient(response="[1, 2, 3]")
    mutator = LLGuidedMutator(client=client, authorized=True, seed=42)
    result = mutator.mutate(_genome())

    assert isinstance(result, AgentGenome)
    assert mutator.llm_guided_mutation_fallbacks == 1


def test_llm_guided_schema_invalid_increments_fallback():
    client = StubClient(response=json.dumps({"temperature": 0.5}))
    mutator = LLGuidedMutator(client=client, authorized=True, seed=42)
    result = mutator.mutate(_genome())

    assert isinstance(result, AgentGenome)
    assert mutator.llm_guided_mutation_fallbacks == 1


def test_llm_guided_budget_exhaustion_propagates_without_fallback():
    client = StubClient(response=_llm_genome_json())
    budgeted = BudgetedLLMClient(client, ExecutionBudget(max_calls=1))
    mutator = LLGuidedMutator(client=budgeted, authorized=True, seed=42)
    genome = _genome()

    first = mutator.mutate(genome)
    assert isinstance(first, AgentGenome)

    with pytest.raises(BudgetExhaustedError):
        mutator.mutate(genome)

    stats = mutator.stats()
    assert stats["llm_guided_mutation_calls"] == 2
    assert stats["llm_guided_mutation_fallbacks"] == 0
    assert stats["random_mutation_calls"] == 0
    assert client.calls == 1


def test_llm_guided_frozen_genes_reapplied_from_parent():
    parent = _genome(
        planning_strategy="direct",
        reasoning_strategy="concise",
        verification_strategy="none",
        temperature=0.5,
    )
    client = StubClient(
        response=_llm_genome_json(
            planning_strategy="plan_first",
            reasoning_strategy="structured",
            verification_strategy="self_check",
            temperature=0.9,
        )
    )
    mutator = LLGuidedMutator(
        client=client,
        authorized=True,
        seed=42,
        frozen_genes={
            "planning_strategy": "direct",
            "temperature": 0.5,
        },
    )
    result = mutator.mutate(parent)

    assert mutator.llm_guided_mutation_fallbacks == 0
    assert result.planning_strategy == parent.planning_strategy
    assert result.temperature == parent.temperature
    assert result.reasoning_strategy == "structured"
    assert result.verification_strategy == "self_check"


def test_llm_guided_fallback_deterministic_with_seed():
    genome = _genome()
    results = []
    for _ in range(2):
        mutator = LLGuidedMutator(
            client=StubClient(
                exception=LLMError("down", retryable=False)
            ),
            authorized=True,
            seed=123,
        )
        results.append(mutator.mutate(genome))
    assert results[0] == results[1]


def test_llm_guided_stats_shape():
    mutator = LLGuidedMutator(
        client=StubClient(response="bad"),
        authorized=True,
        seed=42,
    )
    mutator.mutate(_genome())
    stats = mutator.stats()
    assert set(stats) == {
        "llm_guided_mutation_calls",
        "llm_guided_mutation_fallbacks",
        "random_mutation_calls",
    }
    assert stats["llm_guided_mutation_calls"] == 1
    assert stats["llm_guided_mutation_fallbacks"] == 1


def test_genome_mutator_llm_guided_strategy_never_networks():
    """Base GenomeMutator with LLM_GUIDED falls back to independent."""
    mutator = GenomeMutator(
        mutation_rate=1.0,
        seed=42,
        strategy=MutationStrategy.LLM_GUIDED,
    )
    parent = _genome()
    child = mutator.mutate(parent)
    assert isinstance(child, AgentGenome)
    assert child.planning_strategy != parent.planning_strategy


# ---------------------------------------------------------------------------
# A12: random-search baseline
# ---------------------------------------------------------------------------

def test_random_search_k_equals_population_times_generations():
    result = run_random_search(
        population_size=4,
        generations=3,
        benchmark_path="benchmarks/review1_tasks.yaml",
        seed=42,
    )
    assert result.k == 12
    assert len(result.sampled_individuals) == 12
    assert len(result.fitness_scores) == 12


def test_random_search_evaluation_budget_is_k_times_tasks():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    result = run_random_search(
        population_size=3,
        generations=2,
        benchmark_path="benchmarks/review1_tasks.yaml",
        seed=42,
    )
    assert result.task_count == len(tasks)
    assert result.evaluation_budget == result.k * len(tasks)
    assert result.evaluation_budget == 3 * 2 * len(tasks)


def test_random_search_deterministic_ids():
    result = run_random_search(
        population_size=2,
        generations=2,
        benchmark_path="benchmarks/review1_tasks.yaml",
        seed=42,
    )
    expected = [f"rs_{n:03d}" for n in range(1, result.k + 1)]
    assert [ind.id for ind in result.sampled_individuals] == expected


def test_random_search_same_seed_is_deterministic():
    kwargs = dict(
        population_size=3,
        generations=2,
        benchmark_path="benchmarks/review1_tasks.yaml",
        seed=42,
    )
    first = run_random_search(**kwargs)
    second = run_random_search(**kwargs)

    assert first.fitness_scores == second.fitness_scores
    assert first.best_fitness == second.best_fitness
    assert first.best_individual.id == second.best_individual.id
    assert [g.model_dump() for g in (i.genome for i in first.sampled_individuals)] == [
        g.model_dump() for g in (i.genome for i in second.sampled_individuals)
    ]


def test_random_search_different_seeds_can_differ():
    base = dict(
        population_size=5,
        generations=2,
        benchmark_path="benchmarks/review1_tasks.yaml",
    )
    first = run_random_search(seed=42, **base)
    second = run_random_search(seed=7, **base)
    genomes_a = {json.dumps(i.genome.model_dump(), sort_keys=True)
                 for i in first.sampled_individuals}
    genomes_b = {json.dumps(i.genome.model_dump(), sort_keys=True)
                 for i in second.sampled_individuals}
    assert genomes_a != genomes_b


def test_random_search_defaults_to_mock_executor():
    result = run_random_search(
        population_size=2,
        generations=1,
        benchmark_path="benchmarks/review1_tasks.yaml",
        seed=42,
    )
    assert result.k == 2
    assert all(isinstance(s, float) for s in result.fitness_scores)


def test_random_search_equal_evaluation_budget_to_evolution():
    population_size = 4
    generations = 2
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    task_count = len(tasks)
    expected = population_size * generations * task_count

    evo_executor = CountingExecutor()
    ExperimentRunner(
        ExperimentConfig(
            population_size=population_size,
            generations=generations,
            seed=42,
        ),
        executor=evo_executor,
    ).run()

    rs_executor = CountingExecutor()
    result = run_random_search(
        population_size=population_size,
        generations=generations,
        benchmark_path="benchmarks/review1_tasks.yaml",
        seed=42,
        executor=rs_executor,
    )

    assert evo_executor.calls == expected
    assert rs_executor.calls == expected
    assert result.evaluation_budget == expected
    assert result.k == population_size * generations


def test_random_search_best_is_max_of_scores():
    result = run_random_search(
        population_size=4,
        generations=2,
        benchmark_path="benchmarks/review1_tasks.yaml",
        seed=42,
    )
    assert result.best_fitness == max(result.fitness_scores)
    if result.best_individual is not None:
        best_index = result.sampled_individuals.index(result.best_individual)
        assert result.fitness_scores[best_index] == result.best_fitness


def test_random_search_mean_fitness_property():
    result = RandomSearchResult(
        sampled_individuals=[],
        fitness_scores=[0.25, 0.5, 1.0],
        best_fitness=1.0,
        best_individual=None,
        k=3,
        task_count=5,
    )
    assert result.mean_fitness == pytest.approx((0.25 + 0.5 + 1.0) / 3)
    assert result.evaluation_budget == 15


def test_random_search_mean_fitness_empty_is_zero():
    result = RandomSearchResult(
        sampled_individuals=[],
        fitness_scores=[],
        best_fitness=0.0,
        best_individual=None,
        k=0,
        task_count=0,
    )
    assert result.mean_fitness == 0.0


def test_random_search_to_dict_declares_baseline_only():
    result = run_random_search(
        population_size=2,
        generations=2,
        benchmark_path="benchmarks/review1_tasks.yaml",
        seed=42,
    )
    dumped = result.to_dict()
    assert dumped["method"] == "random_search"
    assert dumped["k"] == 4
    assert dumped["sampled_count"] == 4
    assert dumped["evaluation_budget"] == 4 * result.task_count
    if dumped["best_fitness"] > 0:
        assert dumped["best_individual_id"] is not None
        assert dumped["best_genome"] is not None
    else:
        assert dumped["best_individual_id"] is None
        assert dumped["best_genome"] is None
    assert "no selection" in dumped["note"].lower()
    assert "equal evaluation budget" in dumped["note"].lower()


# ---------------------------------------------------------------------------
# A13: ablation / frozen genes
# ---------------------------------------------------------------------------

def test_ablation_genes_are_the_four_mutable_loci():
    assert ABLATION_GENES == frozenset(
        {
            "planning_strategy",
            "reasoning_strategy",
            "verification_strategy",
            "temperature",
        }
    )


def test_validate_frozen_genes_accepts_none_and_empty():
    assert validate_frozen_genes(None) is None
    assert validate_frozen_genes({}) == {}


def test_validate_frozen_genes_accepts_all_ablation_genes():
    valid = {
        "planning_strategy": "plan_first",
        "reasoning_strategy": "structured",
        "verification_strategy": "self_check",
        "temperature": 0.4,
    }
    assert validate_frozen_genes(valid) == valid


def test_validate_frozen_genes_rejects_unknown_name():
    with pytest.raises(ValueError, match="Unknown frozen gene"):
        validate_frozen_genes({"model": "gpt-x"})


def test_validate_frozen_genes_rejects_non_ablation_fields():
    with pytest.raises(ValueError, match="Unknown frozen gene"):
        validate_frozen_genes({"system_prompt": "fixed"})


def test_genome_mutator_rejects_unknown_frozen_gene():
    with pytest.raises(ValueError, match="Unknown frozen gene"):
        GenomeMutator(mutation_rate=0.5, seed=42, frozen_genes={"bogus": 1})


def test_population_factory_rejects_unknown_fixed_gene():
    with pytest.raises(ValueError, match="Unknown frozen gene"):
        PopulationFactory(seed=42, fixed_genes={"model": "x"})


def test_experiment_config_rejects_unknown_frozen_gene():
    with pytest.raises(ValidationError, match="Unknown frozen gene"):
        ExperimentConfig(frozen_genes={"bogus": 1})


def test_experiment_config_accepts_valid_frozen_genes():
    config = ExperimentConfig(
        frozen_genes={
            "planning_strategy": "plan_first",
            "temperature": 0.3,
        }
    )
    assert config.frozen_genes == {
        "planning_strategy": "plan_first",
        "temperature": 0.3,
    }


def test_frozen_temperature_never_mutates_at_full_rate():
    parent = _genome(temperature=0.5)
    mutator = GenomeMutator(
        mutation_rate=1.0,
        seed=42,
        frozen_genes={"temperature": 0.5},
    )
    for _ in range(50):
        child = mutator.mutate(parent)
        assert child.temperature == 0.5


def test_unfrozen_planning_flips_at_full_rate():
    parent = _genome(planning_strategy="direct")
    mutator = GenomeMutator(mutation_rate=1.0, seed=42)
    for _ in range(20):
        child = mutator.mutate(parent)
        assert child.planning_strategy == "plan_first"


def test_all_ablation_genes_frozen_freezes_genome():
    parent = _genome()
    frozen = {
        "planning_strategy": parent.planning_strategy,
        "reasoning_strategy": parent.reasoning_strategy,
        "verification_strategy": parent.verification_strategy,
        "temperature": parent.temperature,
    }
    mutator = GenomeMutator(mutation_rate=1.0, seed=42, frozen_genes=frozen)
    for _ in range(20):
        assert mutator.mutate(parent) == parent


def test_frozen_single_strategy_skips_only_frozen_locus():
    parent = _genome(temperature=0.5, planning_strategy="direct")
    mutator = GenomeMutator(
        mutation_rate=1.0,
        seed=42,
        strategy=MutationStrategy.SINGLE,
        frozen_genes={"temperature": 0.5},
    )
    for _ in range(30):
        child = mutator.mutate(parent)
        assert child.temperature == 0.5
        # At least one non-frozen locus changes across the sequence.
    changes = [
        mutator.mutate(parent) != parent for _ in range(30)
    ]
    assert any(changes)


def test_population_factory_applies_fixed_genes_to_all_members():
    factory = PopulationFactory(
        seed=42,
        fixed_genes={
            "planning_strategy": "plan_first",
            "temperature": 0.3,
        },
    )
    population = factory.create(size=6)
    assert population.size() == 6
    for individual in population.individuals:
        assert individual.genome.planning_strategy == "plan_first"
        assert individual.genome.temperature == 0.3


def test_runner_frozen_gene_held_across_generations():
    config = ExperimentConfig(
        population_size=4,
        generations=3,
        seed=42,
        frozen_genes={"planning_strategy": "plan_first"},
        record_best_genomes=True,
    )
    result = ExperimentRunner(config).run()
    assert len(result.generations) == 3
    for gen in result.generations:
        assert gen.best_genome is not None
        assert gen.best_genome["planning_strategy"] == "plan_first"
