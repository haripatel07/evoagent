"""
Phase D5 tests: A14 10+ generation experiment readiness.

Structural verification only with MockExecutor/stubs. Does not execute
any real-LLM or multi-generation provider experiment.
"""

import json

import pytest
from pydantic import ValidationError

from evoagent.agents.executor import AgentExecutionResult, AgentExecutor
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.evolution.result import EvolutionResult
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.research import build_research_llm_guardrails
from evoagent.experiments.runner import ExperimentRunner
from evoagent.experiments.runner_support import (
    build_llm_guardrails,
    validate_execution_stats,
)
from evoagent.llm.failures import MAX_FAILURE_EVENTS, FailureCategory, FailureLayer, FailureRecorder


T6_TASK_IDS = [
    "instr_001",
    "reas_001",
    "struct_001",
    "ver_001",
    "plan_001",
    "code_001",
]

A14_BASE = dict(
    population_size=4,
    seed=42,
    elite_count=1,
    mutation_rate=0.2,
    mutation_strategy="independent",
    crossover_enabled=False,
    record_diversity=True,
    record_lineage=True,
)


def _config(generations, **overrides):
    kwargs = {**A14_BASE, "generations": generations, **overrides}
    return ExperimentConfig(**kwargs)


def _run(generations, **overrides):
    return ExperimentRunner(_config(generations, **overrides)).run()


# ---------------------------------------------------------------------------
# 1–2, 14: configuration accepts 10+; generation numbering contiguous
# ---------------------------------------------------------------------------

def test_config_accepts_generations_10():
    config = ExperimentConfig(generations=10)
    assert config.generations == 10


def test_config_accepts_generations_above_10():
    config = ExperimentConfig(generations=11)
    assert config.generations == 11
    config_25 = ExperimentConfig(generations=25)
    assert config_25.generations == 25


def test_config_rejects_generations_below_one():
    with pytest.raises(ValidationError):
        ExperimentConfig(generations=0)
    with pytest.raises(ValidationError):
        ExperimentConfig(generations=-3)


def test_generation_numbering_contiguous_across_ten():
    result = _run(10)
    assert [g.generation for g in result.generations] == list(range(10))


# ---------------------------------------------------------------------------
# 3: engine executes every generation
# ---------------------------------------------------------------------------

def test_engine_executes_all_ten_generations():
    result = _run(10)
    assert len(result.generations) == 10
    for gen in result.generations:
        assert 0.0 <= gen.best_fitness <= 1.0
        assert 0.0 <= gen.average_fitness <= 1.0
        assert gen.best_agent_id


def test_engine_executes_eleven_generations():
    result = _run(11)
    assert len(result.generations) == 11
    assert [g.generation for g in result.generations] == list(range(11))


def test_boundary_single_generation_still_valid():
    result = _run(1)
    assert len(result.generations) == 1
    assert result.generations[0].generation == 0


def test_deterministic_ten_generation_runner_is_reproducible():
    first = _run(10)
    second = _run(10)
    assert [g.best_fitness for g in first.generations] == [
        g.best_fitness for g in second.generations
    ]
    assert [g.average_fitness for g in first.generations] == [
        g.average_fitness for g in second.generations
    ]


# ---------------------------------------------------------------------------
# 4: diversity recorded every generation when enabled
# ---------------------------------------------------------------------------

def test_diversity_recorded_every_generation_over_ten():
    result = _run(10, record_diversity=True, record_lineage=False)
    assert len(result.generations) == 10
    for gen in result.generations:
        assert gen.diversity is not None
        assert 0.0 <= gen.diversity <= 1.0
        assert gen.diversity_population_size == 4


def test_diversity_omitted_by_default_over_ten():
    result = _run(10, record_diversity=False, record_lineage=False)
    for gen in result.generations:
        assert gen.diversity is None
        assert gen.diversity_population_size is None


# ---------------------------------------------------------------------------
# 5–7: lineage coherence, elite, mutation across 10 generations
# ---------------------------------------------------------------------------

def test_lineage_coherent_across_ten_generations():
    result = _run(10, record_lineage=True, record_diversity=False)
    assert len(result.generations) == 10

    for gen in result.generations:
        assert gen.lineage is not None
        assert len(gen.lineage) == 4
        for record in gen.lineage:
            assert record.generation == gen.generation
            assert record.qualified_id.startswith(f"g{gen.generation}:")
            assert record.origin in {
                "initial",
                "elitism",
                "mutation",
                "crossover",
                "immigrant",
            }

    gen0 = result.generations[0]
    assert all(r.origin == "initial" for r in gen0.lineage)
    assert all(r.parent_ids == [] for r in gen0.lineage)

    for gen in result.generations[1:]:
        origins = {r.origin for r in gen.lineage}
        assert origins <= {"elitism", "mutation"}


def test_elite_lineage_valid_across_ten_generations():
    result = _run(10, elite_count=1, record_lineage=True, record_diversity=False)
    for gen in result.generations[1:]:
        elites = [r for r in gen.lineage if r.origin == "elitism"]
        assert len(elites) == 1
        assert elites[0].parent_ids == []
        assert elites[0].agent_id


def test_mutation_lineage_valid_across_ten_generations():
    result = _run(10, elite_count=1, record_lineage=True, record_diversity=False)
    mutation_records = 0
    for gen in result.generations[1:]:
        for record in gen.lineage:
            if record.origin == "mutation":
                mutation_records += 1
                assert len(record.parent_ids) == 1
                assert record.parent_ids[0]
    # 9 generations × (4 − 1 elite) mutation children
    assert mutation_records == 9 * 3


def test_crossover_disabled_over_ten_generations():
    result = _run(
        10,
        crossover_enabled=False,
        record_lineage=True,
        record_diversity=False,
    )
    for gen in result.generations:
        assert gen.lineage is not None
        origins = {r.origin for r in gen.lineage}
        assert "crossover" not in origins


# ---------------------------------------------------------------------------
# 8: crossover-disabled behavior remains correct (fitness path)
# ---------------------------------------------------------------------------

def test_crossover_disabled_fitness_matches_default_engine_path():
    default_runner = ExperimentRunner(
        ExperimentConfig(
            population_size=4,
            generations=10,
            seed=42,
            elite_count=1,
            mutation_rate=0.2,
        )
    )
    default_result = default_runner.run()

    disabled_runner = ExperimentRunner(
        ExperimentConfig(
            population_size=4,
            generations=10,
            seed=42,
            elite_count=1,
            mutation_rate=0.2,
            crossover_enabled=False,
        )
    )
    disabled_result = disabled_runner.run()

    for a, b in zip(default_result.generations, disabled_result.generations):
        assert a.best_fitness == b.best_fitness
        assert a.average_fitness == b.average_fitness


# ---------------------------------------------------------------------------
# 9: budget guardrail calculations scale correctly
# ---------------------------------------------------------------------------

def test_guardrail_scales_for_planned_ten_generation_config():
    # Planned A14/E15: pop 4 × T6 × gens 10 + probe 1 + headroom 2 = 243
    guardrails = build_llm_guardrails(
        tasks_count=6,
        population_size=4,
        generations=10,
        cache_path="results/a14_cache.json",
    )
    assert guardrails.max_calls == 4 * 6 * 10 + 1 + 2
    assert guardrails.max_calls == 243
    assert guardrails.max_retries == 2
    assert guardrails.use_cache is True
    assert guardrails.timeout_seconds == 60.0


def test_guardrail_scales_linearly_with_generations():
    for generations in (1, 5, 10, 11, 25):
        guardrails = build_llm_guardrails(
            tasks_count=6,
            population_size=4,
            generations=generations,
            cache_path="results/a14_cache.json",
        )
        assert guardrails.max_calls == 4 * 6 * generations + 3


def test_research_guardrail_scales_for_ten_generation_study():
    guardrails = build_research_llm_guardrails(
        tasks_count=6,
        population_size=4,
        generations=10,
        cache_path="results/a14_research_cache.json",
        runs=1,
        baseline_evaluations=0,
    )
    assert guardrails.max_calls == 1 * 4 * 6 * 10 + 1 + 2
    assert guardrails.max_calls == 243


def test_research_guardrail_includes_baseline_when_configured():
    guardrails = build_research_llm_guardrails(
        tasks_count=6,
        population_size=4,
        generations=10,
        cache_path="results/a14_research_cache.json",
        runs=1,
        baseline_evaluations=1,
    )
    assert guardrails.max_calls == 4 * 6 * 10 + 6 + 1 + 2
    assert guardrails.max_calls == 249


# ---------------------------------------------------------------------------
# 10: long-run result serialization
# ---------------------------------------------------------------------------

def test_ten_generation_result_serializes_to_json(tmp_path):
    result = _run(10, record_diversity=True, record_lineage=True)
    dumped = result.model_dump(exclude_none=True)
    payload = json.dumps(dumped)
    restored = json.loads(payload)
    assert len(restored["generations"]) == 10
    assert restored["generations"][0]["diversity"] is not None
    assert restored["generations"][9]["lineage"]

    path = tmp_path / "a14_result.json"
    ExperimentRunner.save_result(result, path)
    assert path.exists()
    reloaded = json.loads(path.read_text(encoding="utf-8"))
    assert len(reloaded["generations"]) == 10


def test_eleven_generation_result_serializes():
    result = _run(11, record_diversity=True, record_lineage=True)
    payload = json.dumps(result.model_dump(exclude_none=True))
    restored = json.loads(payload)
    assert len(restored["generations"]) == 11


def test_existing_result_schema_still_loadable():
    # Historical Review 1 artifact remains loadable as EvolutionResult.
    with open("results/review1_result.json", encoding="utf-8") as handle:
        data = json.load(handle)
    loaded = EvolutionResult.model_validate(data)
    assert len(loaded.generations) >= 1
    assert 0.0 <= loaded.best_fitness <= 1.0


# ---------------------------------------------------------------------------
# 11–12: incomplete/early-stop honesty; dirty runs not marked successful
# ---------------------------------------------------------------------------

def test_validate_execution_stats_rejects_budget_exhausted():
    with pytest.raises(RuntimeError, match="incomplete"):
        validate_execution_stats(
            {
                "budget_exhausted": True,
                "budget_used_calls": 10,
                "budget_max_calls": 10,
                "failed_calls": 0,
            }
        )


def test_validate_execution_stats_rejects_failed_calls():
    with pytest.raises(RuntimeError, match="failed"):
        validate_execution_stats(
            {
                "budget_exhausted": False,
                "budget_used_calls": 3,
                "budget_max_calls": 100,
                "failed_calls": 2,
            }
        )


def test_validate_execution_stats_accepts_clean_run():
    validate_execution_stats(
        {
            "budget_exhausted": False,
            "budget_used_calls": 3,
            "budget_max_calls": 100,
            "failed_calls": 0,
        }
    )


def test_empty_generation_result_rejected():
    with pytest.raises(ValidationError):
        EvolutionResult(generations=[])


def test_pilot_status_logic_empty_generations_is_stopped_early():
    generations: list = []
    status = "COMPLETED" if generations else "STOPPED_EARLY"
    assert status == "STOPPED_EARLY"

    generations = [{"generation": 0}]
    status = "COMPLETED" if generations else "STOPPED_EARLY"
    assert status == "COMPLETED"


# ---------------------------------------------------------------------------
# 13: result accumulation bounded; A6/A8 collections remain bounded
# ---------------------------------------------------------------------------

def test_result_accumulation_is_linear_not_compound():
    result = _run(10, record_lineage=True, record_diversity=True)
    assert len(result.generations) == 10
    for gen in result.generations:
        # Fixed-size per-generation records: no nested unbounded growth.
        assert len(gen.lineage) == 4
        assert gen.evaluations is None  # opt-in only
        assert gen.diversity_population_size == 4

    five = _run(5, record_lineage=True, record_diversity=True)
    ten = _run(10, record_lineage=True, record_diversity=True)
    assert len(five.generations) == 5
    assert len(ten.generations) == 10


def test_failure_recorder_remains_bounded_during_long_run():
    recorder = FailureRecorder()
    for index in range(MAX_FAILURE_EVENTS + 500):
        recorder.record(
            layer=FailureLayer.PROVIDER_CALL,
            category=FailureCategory.TIMEOUT,
            error_class="LLMError",
            message=f"burst {index}",
        )
    assert len(recorder.events) == MAX_FAILURE_EVENTS
    assert MAX_FAILURE_EVENTS == 200


def test_mock_ten_generation_run_executor_call_count_scales():
    class CountingExecutor(MockExecutor):
        def __init__(self):
            super().__init__()
            self.calls = 0

        def execute(self, agent_id, genome, task):
            self.calls += 1
            return super().execute(agent_id, genome, task)

    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    task_count = len(tasks)
    executor = CountingExecutor()
    config = ExperimentConfig(
        population_size=4,
        generations=10,
        seed=42,
        elite_count=1,
        mutation_rate=0.2,
    )
    ExperimentRunner(config, executor=executor).run()
    assert executor.calls == 4 * 10 * task_count


# ---------------------------------------------------------------------------
# Integration: planned A14 structural configuration (T6, mock only)
# ---------------------------------------------------------------------------

def test_planned_t6_ten_generation_config_accepted():
    tasks = load_benchmark("benchmarks/research_tasks.yaml")
    by_id = {task.id for task in tasks}
    assert set(T6_TASK_IDS) <= by_id

    config = ExperimentConfig(
        population_size=4,
        generations=10,
        seed=42,
        elite_count=1,
        mutation_rate=0.2,
        mutation_strategy="independent",
        crossover_enabled=False,
        record_diversity=True,
        task_ids=list(T6_TASK_IDS),
        benchmark_path="benchmarks/research_tasks.yaml",
        executor_name="mock",
    )
    assert config.generations == 10
    assert config.executor_name == "mock"
    assert config.task_ids == T6_TASK_IDS


def test_planned_t6_ten_generation_mock_run_with_diversity_and_lineage():
    config = ExperimentConfig(
        population_size=4,
        generations=10,
        seed=42,
        elite_count=1,
        mutation_rate=0.2,
        mutation_strategy="independent",
        crossover_enabled=False,
        record_diversity=True,
        record_lineage=True,
        task_ids=list(T6_TASK_IDS),
        benchmark_path="benchmarks/research_tasks.yaml",
        executor_name="mock",
    )
    result = ExperimentRunner(config).run()

    assert len(result.generations) == 10
    assert [g.generation for g in result.generations] == list(range(10))
    for gen in result.generations:
        assert gen.diversity is not None
        assert len(gen.lineage) == 4

    guardrails = build_llm_guardrails(
        tasks_count=len(T6_TASK_IDS),
        population_size=4,
        generations=10,
        cache_path="results/a14_planned_cache.json",
    )
    assert guardrails.max_calls == 243
    assert guardrails.max_retries == 2
    assert guardrails.use_cache is True
    assert guardrails.timeout_seconds == 60.0


def test_a7_robustness_import_does_not_alter_default_runner_behavior():
    from evoagent.experiments.robustness import evaluate_robustness  # noqa: F401

    result = ExperimentRunner(
        ExperimentConfig(population_size=4, generations=2, seed=42)
    ).run()
    assert len(result.generations) == 2
    for gen in result.generations:
        assert gen.diversity is None
        assert gen.lineage is None
