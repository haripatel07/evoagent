import json
from pathlib import Path

import pytest

from evoagent.agents.executor import (
    AgentExecutionResult,
    AgentExecutor,
)
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import (
    RESEARCH_BENCHMARK_PATH,
    load_research_benchmark,
)
from evoagent.experiments.research import (
    DEFAULT_RESEARCH_BENCHMARK_PATH,
    DEFAULT_RESEARCH_GENERATIONS,
    DEFAULT_RESEARCH_POPULATION_SIZE,
    DEFAULT_RESEARCH_SEED,
    BaselineConfig,
    ResearchExperimentConfig,
    ResearchExperimentError,
    benchmark_identifier,
    build_research_llm_guardrails,
    run_research_experiment,
)
from evoagent.llm.client import LLMClient
from evoagent.llm.config import LLMExecutionConfig, LLMSettings

RESEARCH_CATEGORIES = {
    "instruction_following",
    "reasoning",
    "structured_output",
    "verification",
    "planning",
    "code_reasoning",
}


class StubLLMClient(LLMClient):
    def __init__(self, output: str = "42") -> None:
        self.output = output
        self.calls = 0

    def complete(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        self.calls += 1
        return self.output


def make_llm_executor(
    client: StubLLMClient,
    *,
    max_calls: int = 5000,
    use_cache: bool = False,
    cache_path: str | None = None,
    api_key: str | None = None,
) -> LLMExecutor:
    return LLMExecutor(
        client=client,
        settings=LLMSettings(
            base_url="http://research-provider.example/v1",
            api_key=api_key,
            default_max_tokens=64,
        ),
        execution=LLMExecutionConfig(
            max_calls=max_calls,
            max_retries=1,
            retry_delay_seconds=0.0,
            use_cache=use_cache,
            cache_path=cache_path,
        ),
    )


def small_config(**overrides) -> ResearchExperimentConfig:
    values = {
        "population_size": 2,
        "generations": 2,
    }
    values.update(overrides)
    return ResearchExperimentConfig(**values)


def test_research_config_defaults():
    config = ResearchExperimentConfig()

    assert config.benchmark_path == DEFAULT_RESEARCH_BENCHMARK_PATH
    assert config.seed == DEFAULT_RESEARCH_SEED
    assert config.population_size == DEFAULT_RESEARCH_POPULATION_SIZE
    assert config.generations == DEFAULT_RESEARCH_GENERATIONS
    assert config.runs == 1
    assert config.record_evaluations is True
    assert config.llm is None
    assert isinstance(config.baseline, BaselineConfig)


def test_research_config_run_seeds_are_explicit_and_offset():
    config = ResearchExperimentConfig(seed=7, runs=3)

    assert config.run_seeds == [7, 8, 9]


def test_research_guardrails_cover_whole_study():
    tasks = load_research_benchmark()

    config = build_research_llm_guardrails(
        tasks_count=len(tasks),
        population_size=10,
        generations=5,
        cache_path="results/research_cache.json",
    )

    expected = 10 * len(tasks) * 5 + len(tasks) + 3
    assert config.max_calls == expected
    assert config.use_cache is True
    assert config.max_retries == 2
    assert config.timeout_seconds == 60.0


def test_research_guardrails_scale_with_runs():
    config = build_research_llm_guardrails(
        tasks_count=18,
        population_size=10,
        generations=5,
        cache_path="results/research_cache.json",
        runs=3,
    )

    expected = 3 * 10 * 18 * 5 + 18 + 3
    assert config.max_calls == expected


def test_research_rejects_mock_executor():
    with pytest.raises(ResearchExperimentError) as exc_info:
        run_research_experiment(
            config=small_config(),
            executor=MockExecutor(),
            environment={},
        )

    assert "MockExecutor" in str(exc_info.value)


def test_research_rejects_non_llm_executor():
    class RecordingExecutor(AgentExecutor):
        def execute(self, agent_id, genome, task):
            return AgentExecutionResult(
                agent_id=agent_id,
                task_id=task.id,
                output=task.expected_output,
                success=True,
            )

    with pytest.raises(ResearchExperimentError) as exc_info:
        run_research_experiment(
            config=small_config(),
            executor=RecordingExecutor(),
            environment={},
        )

    assert "LLMExecutor" in str(exc_info.value)


def test_research_requires_provider_model_without_executor():
    with pytest.raises(ResearchExperimentError) as exc_info:
        run_research_experiment(
            config=small_config(),
            environment={},
        )

    assert "EVOAGENT_LLM_MODEL" in str(exc_info.value)


def test_run_research_produces_complete_comparison_report():
    result = run_research_experiment(
        config=small_config(),
        executor=make_llm_executor(StubLLMClient()),
        model="research-test-model",
        environment={},
    )

    assert result["experiment_id"]
    assert "timestamp" in result

    benchmark = result["benchmark"]
    assert benchmark["benchmark_path"] == DEFAULT_RESEARCH_BENCHMARK_PATH
    assert benchmark["benchmark_id"].startswith(
        DEFAULT_RESEARCH_BENCHMARK_PATH.split("/")[-1] + ":"
    )

    baseline_categories = result["baseline"]["per_category"]
    assert set(baseline_categories) == RESEARCH_CATEGORIES

    initial_categories = result["initial_population"]["per_category"]
    assert set(initial_categories) == RESEARCH_CATEGORIES

    evolved_categories = result["evolved_population"]["per_category"]
    assert set(evolved_categories) == RESEARCH_CATEGORIES

    for category, stats in baseline_categories.items():
        assert stats["task_count"] == 3
        assert 0.0 <= stats["mean_score"] <= 1.0

    improvement = result["improvement"]
    assert "baseline_to_initial" in improvement
    assert "baseline_to_evolved" in improvement
    assert "initial_to_evolved" in improvement

    for metric in improvement.values():
        assert "absolute_improvement" in metric
        assert "relative_improvement" in metric

    repeated = result["repeated_runs"]
    assert repeated["count"] == 1
    assert repeated["run_seeds"] == [small_config().seed]
    assert "mean" in repeated["evolved_best_fitness"]
    assert "stdev" in repeated["evolved_best_fitness"]


def test_run_research_uses_default_params_when_config_omitted():
    client = StubLLMClient()
    executor = make_llm_executor(client)

    report = run_research_experiment(
        executor=executor,
        model="research-test-model",
        environment={},
    )

    metadata = report["metadata"]

    assert metadata["configuration"]["population_size"] == (
        DEFAULT_RESEARCH_POPULATION_SIZE
    )
    assert metadata["configuration"]["generations"] == (
        DEFAULT_RESEARCH_GENERATIONS
    )
    assert metadata["configuration"]["seed"] == DEFAULT_RESEARCH_SEED
    assert metadata["configuration"]["benchmark_path"] == (
        DEFAULT_RESEARCH_BENCHMARK_PATH
    )
    assert metadata["configuration"]["model"] == "research-test-model"

    assert len(metadata["fitness_progression"]) == 1
    progression = metadata["fitness_progression"][0]
    assert progression["seed"] == DEFAULT_RESEARCH_SEED
    assert len(progression["generations"]) == DEFAULT_RESEARCH_GENERATIONS


def test_run_research_supports_repeated_runs():
    client = StubLLMClient()
    executor = make_llm_executor(client)

    config = ResearchExperimentConfig(
        population_size=2,
        generations=2,
        seed=10,
        runs=3,
    )

    report = run_research_experiment(
        config=config,
        executor=executor,
        model="research-test-model",
        environment={},
    )

    repeated = report["repeated_runs"]
    assert repeated["count"] == 3
    assert repeated["run_seeds"] == [10, 11, 12]

    best = repeated["evolved_best_fitness"]
    assert best["count"] == 3
    assert 0.0 <= best["mean"] <= 1.0

    metadata = report["metadata"]
    assert metadata["configuration"]["runs"] == 3
    assert len(metadata["fitness_progression"]) == 3


def test_research_metadata_never_persists_secrets(tmp_path: Path):
    client = StubLLMClient()
    report_path = tmp_path / "research_report.json"

    report = run_research_experiment(
        config=small_config(),
        executor=make_llm_executor(
            client,
            api_key="sk-RESEARCH-SUPERSECRET",
        ),
        model="research-test-model",
        result_path=report_path,
        environment={},
    )

    assert report["metadata"]["provider"]["api_key_configured"] is True

    raw = report_path.read_text(encoding="utf-8")
    assert "sk-RESEARCH-SUPERSECRET" not in raw

    persisted = json.loads(raw)
    assert persisted["experiment_id"] == report["experiment_id"]
    assert "baseline" in persisted
    assert "evolved_population" in persisted


def test_benchmark_identifier_is_deterministic_and_path_aware():
    identifier = benchmark_identifier(RESEARCH_BENCHMARK_PATH)

    assert identifier["benchmark_path"] == RESEARCH_BENCHMARK_PATH
    assert identifier["benchmark_id"].startswith("research_tasks.yaml:")
    assert benchmark_identifier(RESEARCH_BENCHMARK_PATH) == identifier

    other = benchmark_identifier("benchmarks/code_ai_tasks.yaml")
    assert other["benchmark_id"].startswith("code_ai_tasks.yaml:")
    assert other["benchmark_id"] != identifier["benchmark_id"]


def test_default_experiment_config_unchanged_by_research_fields():
    from evoagent.experiments.config import ExperimentConfig

    config = ExperimentConfig()

    assert config.record_evaluations is False
    assert config.record_best_genomes is False
    assert config.executor_name == "mock"


def test_seed_and_baseline_cache_path_derivation():
    from evoagent.experiments.research import (
        _baseline_cache_path,
        _seed_cache_path,
    )

    base = "results/final/e1_research/e1_cache.json"

    assert _seed_cache_path(base, 42) == (
        "results/final/e1_research/e1_cache_seed_42.json"
    )
    assert _seed_cache_path(base, 43) == (
        "results/final/e1_research/e1_cache_seed_43.json"
    )
    assert _seed_cache_path(base, 44) == (
        "results/final/e1_research/e1_cache_seed_44.json"
    )
    assert _baseline_cache_path(base) == (
        "results/final/e1_research/e1_cache_baseline.json"
    )

    assert _seed_cache_path(None, 42) is None
    assert _baseline_cache_path(None) is None


def test_llm_executor_set_cache_path_isolates_phases(tmp_path: Path):
    client = StubLLMClient()
    executor = make_llm_executor(
        client,
        use_cache=True,
        cache_path=str(tmp_path / "phase_a.json"),
    )

    call = dict(
        model="m",
        system_prompt="s",
        user_prompt="u",
        temperature=0.5,
        max_tokens=10,
    )

    executor.client.complete(**call)  # miss in phase A
    executor.client.complete(**call)  # hit in phase A
    assert client.calls == 1

    executor.set_cache_path(str(tmp_path / "phase_b.json"))
    executor.client.complete(**call)  # miss: phase B cannot see phase A
    assert client.calls == 2
    executor.client.complete(**call)  # hit in phase B
    assert client.calls == 2

    assert (tmp_path / "phase_a.json").exists()
    assert (tmp_path / "phase_b.json").exists()

    stats = executor.execution_stats()
    assert stats["cache_hits"] == 2
    assert stats["cache_misses"] == 2
    assert stats["budget_used_calls"] == 2


def test_set_cache_path_is_noop_when_cache_disabled():
    executor = make_llm_executor(StubLLMClient(), use_cache=False)

    executor.set_cache_path("unused.json")  # must not raise


def test_run_research_isolates_cache_per_seed_with_shared_baseline(
    tmp_path: Path,
):
    from evoagent.agents.agent import Agent
    from evoagent.agents.prompts import (
        build_system_prompt,
        build_user_prompt,
    )
    from evoagent.benchmarks.loader import load_research_benchmark
    from evoagent.evolution.factory import PopulationFactory
    from evoagent.llm.cache import cache_key

    base = str(tmp_path / "e1_cache.json")
    client = StubLLMClient()
    executor = make_llm_executor(
        client,
        use_cache=True,
        cache_path=base,
    )

    config = ResearchExperimentConfig(
        population_size=2,
        generations=2,
        seed=42,
        runs=3,
    )

    report = run_research_experiment(
        config=config,
        executor=executor,
        model="research-test-model",
        environment={},
    )

    assert report["repeated_runs"]["run_seeds"] == [42, 43, 44]

    # One physical cache file per seed, plus one shared-baseline file.
    seed_entries: dict[int, dict] = {}
    for seed in (42, 43, 44):
        path = tmp_path / f"e1_cache_seed_{seed}.json"
        assert path.exists(), f"missing per-seed cache file for seed {seed}"
        seed_entries[seed] = json.loads(path.read_text(encoding="utf-8"))
        assert len(seed_entries[seed]) > 0

    baseline_path = tmp_path / "e1_cache_baseline.json"
    assert baseline_path.exists()
    baseline_entries = json.loads(baseline_path.read_text(encoding="utf-8"))
    tasks = load_research_benchmark()
    assert len(baseline_entries) == len(tasks)

    # The preflight probe (seed 42's first genome x first task) must live
    # only in seed 42's file — never in another seed's or the baseline's.
    probe_genome = PopulationFactory(
        seed=42,
        model="research-test-model",
        temperature_min=config.temperature_min,
        temperature_max=config.temperature_max,
    ).create(size=1).individuals[0].genome
    probe_agent = Agent.from_genome("probe", probe_genome)
    probe_key = cache_key(
        model="research-test-model",
        system_prompt=build_system_prompt(probe_agent.config),
        user_prompt=build_user_prompt(tasks[0]),
        temperature=probe_genome.temperature,
        max_tokens=(
            probe_agent.config.max_tokens
            if probe_agent.config.max_tokens is not None
            else executor.settings.default_max_tokens
        ),
    )

    assert probe_key in seed_entries[42]
    assert probe_key not in seed_entries[43]
    assert probe_key not in seed_entries[44]
    assert probe_key not in baseline_entries

    # Within-seed reuse (elite re-evaluations / probe overlap) still works.
    stats = executor.execution_stats()
    assert stats["cache_hits"] > 0
    assert stats["failed_calls"] == 0
    assert stats["budget_exhausted"] is False
    assert executor.execution.max_calls == 5000

    # Metadata reports the auto-built study guardrail (baseline once):
    # runs × pop × T × gens + T + probe + headroom = 3·2·18·2 + 18 + 3.
    assert report["metadata"]["llm_guardrails"]["max_calls"] == (
        3 * 2 * 18 * 2 + 18 + 3
    )