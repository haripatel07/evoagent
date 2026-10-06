"""Offline (no LLM) tests for batch B2: E2 static baseline + E4 random search.

Covers guardrail arithmetic recomputed from source, the static genome
contract, K=12, the crash-safety contract (config before execution, honest
failure records, never COMPLETED when incomplete, no overwrites), and the
path isolation that keeps E1 untouchable.
"""

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark, validate_benchmark
from evoagent.experiments.b2_baselines import (
    COMBINED_B2_MAX_CALLS,
    E1_CACHE_NAMES,
    E2_MAX_CALLS,
    E4_MAX_CALLS,
    E4_RANDOM_SEARCH_K,
    STATIC_GENE_VALUES,
    PriorAttempt,
    RunPaths,
    assert_isolated_paths,
    assert_resume_config_matches,
    build_e2_guardrails,
    build_e4_guardrails,
    load_prior_attempt,
    run_e2_static,
    run_e4_random_search,
    static_baseline_genome,
)
from evoagent.experiments.random_search import run_random_search
from evoagent.experiments.runner_support import (
    build_llm_guardrails,
    validate_execution_stats,
)
from evoagent.llm.client import LLMClient
from evoagent.llm.config import LLMExecutionConfig, LLMSettings

ROOT = Path(__file__).resolve().parents[2]
BENCHMARK_PATH = "benchmarks/research_tasks.yaml"
MODEL = "qwen2.5:1.5b"

SHEET_E2 = {
    "experiment": "E2",
    "batch": "B2",
    "provider": "local Ollama only",
    "endpoint": "http://localhost:11434/v1",
    "model": MODEL,
    "seed": 42,
    "temperature_min": 0.0,
    "temperature_max": 1.0,
    "timeout_seconds": 60,
    "max_retries": 2,
    "maximum_calls": E2_MAX_CALLS,
    "expected_calls": 19,
    "cache": True,
    "cache_path": "results/final/e2_static/e2_cache.json",
    "output": "results/final/e2_static/",
    "cloud_fallback": "FORBIDDEN",
    "paid_fallback": "FORBIDDEN",
}

SHEET_E4 = {
    **SHEET_E2,
    "experiment": "E4",
    "k": E4_RANDOM_SEARCH_K,
    "maximum_calls": E4_MAX_CALLS,
    "expected_calls": 216,
    "cache_path": "results/final/e4_random_search/e4_cache.json",
    "output": "results/final/e4_random_search/",
}

AUTHORIZATION = {
    "granted": True,
    "session_date": "2026-09-27T00:00:00+00:00",
    "confirmation_string": "offline-test-authorization",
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


class FailingLLMClient(LLMClient):
    """Succeeds for the first ``succeed_for`` calls, then fails forever."""

    def __init__(self, succeed_for: int) -> None:
        self.succeed_for = succeed_for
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
        if self.calls > self.succeed_for:
            raise RuntimeError("simulated provider outage")
        return "42"


def make_executor(client, guardrails: LLMExecutionConfig) -> LLMExecutor:
    return LLMExecutor(
        client=client,
        settings=LLMSettings(
            base_url="http://localhost:11434/v1",
            default_max_tokens=64,
        ),
        execution=guardrails,
        sleep_fn=lambda _seconds: None,
    )


def tasks():
    return load_benchmark(BENCHMARK_PATH)


def e2_paths(tmp_path: Path) -> RunPaths:
    return RunPaths.build(tmp_path / "e2_static", "e2_cache.json")


def e4_paths(tmp_path: Path) -> RunPaths:
    return RunPaths.build(tmp_path / "e4_random_search", "e4_cache.json")


# ---------------------------------------------------------------------------
# Guardrails recomputed from source
# ---------------------------------------------------------------------------


def test_e2_guardrails_recomputed_from_source():
    guardrails = build_e2_guardrails("results/final/e2_static/e2_cache.json")

    assert guardrails.max_calls == E2_MAX_CALLS == 21
    # 1 genome x 18 tasks x 1 generation + probe 1 + retry headroom 2
    assert guardrails.max_calls == 1 * 18 * 1 + 1 + 2
    assert guardrails.max_retries == 2
    assert guardrails.use_cache is True
    assert guardrails.timeout_seconds == 60.0
    assert guardrails.cache_path == "results/final/e2_static/e2_cache.json"


def test_e4_guardrails_recomputed_from_source():
    guardrails = build_e4_guardrails(
        "results/final/e4_random_search/e4_cache.json"
    )

    assert guardrails.max_calls == E4_MAX_CALLS == 219
    # K = 12 genomes x 18 tasks x 1 generation + probe 1 + headroom 2
    assert guardrails.max_calls == 12 * 18 * 1 + 1 + 2
    assert guardrails.use_cache is True
    assert guardrails.cache_path == (
        "results/final/e4_random_search/e4_cache.json"
    )


def test_combined_b2_maximum_is_e2_plus_e4():
    assert COMBINED_B2_MAX_CALLS == 240
    assert (
        build_e2_guardrails("x/e2_cache.json").max_calls
        + build_e4_guardrails("y/e4_cache.json").max_calls
        == COMBINED_B2_MAX_CALLS
    )


def test_guardrail_builder_is_shared_with_e1_semantics():
    """B2 uses the same builder E1 used — same probe/retry headroom rules."""

    e2 = build_e2_guardrails("p/e2_cache.json")
    reference = build_llm_guardrails(18, 1, 1, cache_path="p/e2_cache.json")

    assert e2.model_dump() == reference.model_dump()


# ---------------------------------------------------------------------------
# Static genome + K contracts
# ---------------------------------------------------------------------------


def test_static_genome_matches_authorization_sheet():
    genome = static_baseline_genome(MODEL)

    assert genome.model == MODEL
    assert genome.planning_strategy == STATIC_GENE_VALUES["planning_strategy"]
    assert genome.reasoning_strategy == STATIC_GENE_VALUES["reasoning_strategy"]
    assert genome.verification_strategy == STATIC_GENE_VALUES[
        "verification_strategy"
    ]
    assert genome.temperature == 0.0


def test_e4_k_is_12_with_no_selection_or_mutation():
    result = run_random_search(
        population_size=12,
        generations=1,
        benchmark_path=BENCHMARK_PATH,
        seed=42,
        model=MODEL,
        executor=MockExecutor(),
    )

    assert result.k == E4_RANDOM_SEARCH_K == 12
    assert len(result.sampled_individuals) == 12
    assert len(result.evaluations) == 12
    assert result.task_count == 18
    assert result.evaluation_budget == 12 * 18 == 216
    assert sorted(ind.id for ind in result.sampled_individuals) == sorted(
        f"rs_{index:03d}" for index in range(1, 13)
    )
    assert "no selection" in result.to_dict()["note"].lower()


def test_task_set_is_t18_and_valid():
    loaded = tasks()
    categories = validate_benchmark(loaded)

    assert len(loaded) == 18
    assert len(categories) == 6


# ---------------------------------------------------------------------------
# Happy paths (stub executor, zero network)
# ---------------------------------------------------------------------------


def test_e2_end_to_end_persists_validated_result(tmp_path):
    paths = e2_paths(tmp_path)
    guardrails = build_e2_guardrails(str(paths.cache_path))
    executor = make_executor(StubLLMClient(), guardrails)

    report = run_e2_static(
        paths=paths,
        executor=executor,
        model=MODEL,
        tasks=tasks(),
        sheet=SHEET_E2,
        authorization=AUTHORIZATION,
        benchmark_path=BENCHMARK_PATH,
        root=ROOT,
    )

    assert report["status"] == "COMPLETED"
    assert report["experiment"] == "E2"
    assert report["batch"] == "B2"
    assert set(report["per_category"]) == {
        "code_reasoning",
        "instruction_following",
        "planning",
        "reasoning",
        "structured_output",
        "verification",
    }
    assert report["fitness"] == pytest.approx(report["overall_mean_score"])
    assert any("no RQ-1 conclusion" in note for note in report["notes"])
    assert any("never compared against historical mock data" in note.lower()
               for note in report["notes"])

    stats = report["llm_execution"]
    validate_execution_stats(stats, error_type=RuntimeError)
    # probe 1 + 18 static evaluations, inside the 21-call ceiling
    assert stats["budget_used_calls"] == 19
    assert stats["budget_used_calls"] <= E2_MAX_CALLS
    assert stats["failed_calls"] == 0
    assert stats["cache_misses"] == 19
    assert "latency" in stats and "tokens" in stats

    # config persisted, state completed, result written
    config = json.loads(paths.config_path.read_text(encoding="utf-8"))
    assert config["status"] == "PREPARED_NOT_EXECUTED"
    assert config["sheet"]["maximum_calls"] == E2_MAX_CALLS
    state = json.loads(paths.state_path.read_text(encoding="utf-8"))
    assert state["phase"] == "completed"
    assert paths.result_path.exists()
    assert not paths.failure_path.exists()


def test_e4_end_to_end_persists_validated_result(tmp_path):
    paths = e4_paths(tmp_path)
    guardrails = build_e4_guardrails(str(paths.cache_path))
    executor = make_executor(StubLLMClient(), guardrails)

    report = run_e4_random_search(
        paths=paths,
        executor=executor,
        model=MODEL,
        tasks=tasks(),
        sheet=SHEET_E4,
        authorization=AUTHORIZATION,
        benchmark_path=BENCHMARK_PATH,
        root=ROOT,
    )

    assert report["status"] == "COMPLETED"
    assert report["experiment"] == "E4"
    assert report["fitness"]["best"] >= report["fitness"]["mean"] or (
        report["fitness"]["best"] == 0.0
    )
    assert report["random_search"]["k"] == 12
    assert report["random_search"]["evaluation_count"] == 12
    assert report["random_search"]["evaluation_budget"] == 216
    assert len(report["per_category"]) == 6
    assert any("no RQ-1 conclusion" in note for note in report["notes"])

    stats = report["llm_execution"]
    validate_execution_stats(stats, error_type=RuntimeError)
    # probe 1 + K(12) x 18 evaluations, but the probe's key equals the
    # first sampled genome's first task (same factory seed), so exactly one
    # evaluation is served from cache: 216 provider calls inside 219.
    assert stats["budget_used_calls"] == 216
    assert stats["budget_used_calls"] <= E4_MAX_CALLS
    assert stats["failed_calls"] == 0
    assert stats["cache_misses"] == 216
    assert stats["cache_hits"] == 1

    state = json.loads(paths.state_path.read_text(encoding="utf-8"))
    assert state["phase"] == "completed"
    assert paths.result_path.exists()
    assert not paths.failure_path.exists()


# ---------------------------------------------------------------------------
# Crash safety
# ---------------------------------------------------------------------------


def test_completed_result_is_never_overwritten(tmp_path):
    paths = e2_paths(tmp_path)
    guardrails = build_e2_guardrails(str(paths.cache_path))
    run_e2_static(
        paths=paths,
        executor=make_executor(StubLLMClient(), guardrails),
        model=MODEL,
        tasks=tasks(),
        sheet=SHEET_E2,
        authorization=AUTHORIZATION,
        benchmark_path=BENCHMARK_PATH,
        root=ROOT,
    )

    before = paths.result_path.read_bytes()

    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        run_e2_static(
            paths=paths,
            executor=make_executor(StubLLMClient(), guardrails),
            model=MODEL,
            tasks=tasks(),
            sheet=SHEET_E2,
            authorization=AUTHORIZATION,
            benchmark_path=BENCHMARK_PATH,
            root=ROOT,
        )

    assert paths.result_path.read_bytes() == before


def test_probe_failure_is_reported_incompletely_not_completed(tmp_path):
    paths = e2_paths(tmp_path)
    guardrails = LLMExecutionConfig(
        max_calls=E2_MAX_CALLS,
        max_retries=0,
        retry_delay_seconds=0.0,
        use_cache=False,
        cache_path=str(paths.cache_path),
        timeout_seconds=60.0,
    )
    executor = make_executor(FailingLLMClient(succeed_for=0), guardrails)

    with pytest.raises(RuntimeError):
        run_e2_static(
            paths=paths,
            executor=executor,
            model=MODEL,
            tasks=tasks(),
            sheet=SHEET_E2,
            authorization=AUTHORIZATION,
            benchmark_path=BENCHMARK_PATH,
            root=ROOT,
        )

    # config was persisted before the first provider call
    assert paths.config_path.exists()
    config = json.loads(paths.config_path.read_text(encoding="utf-8"))
    assert config["status"] == "PREPARED_NOT_EXECUTED"

    # no result, honest failure record with the real counters
    assert not paths.result_path.exists()
    failure = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    assert failure["status"] == "INCOMPLETE_NOT_COMPLETED"
    assert failure["phase"] == "probe"
    assert failure["result_written"] is False
    stats = failure["llm_execution"]
    assert stats["failed_calls"] >= 1
    assert stats["budget_used_calls"] >= 1

    state = json.loads(paths.state_path.read_text(encoding="utf-8"))
    assert state["phase"] == "failed"


def test_mid_run_failure_keeps_partial_progress(tmp_path):
    paths = e2_paths(tmp_path)
    guardrails = LLMExecutionConfig(
        max_calls=E2_MAX_CALLS,
        max_retries=0,
        retry_delay_seconds=0.0,
        use_cache=False,
        cache_path=str(paths.cache_path),
        timeout_seconds=60.0,
    )
    # probe (1 call) + 6 evaluations succeed, then the provider dies
    executor = make_executor(FailingLLMClient(succeed_for=7), guardrails)

    with pytest.raises(RuntimeError):
        run_e2_static(
            paths=paths,
            executor=executor,
            model=MODEL,
            tasks=tasks(),
            sheet=SHEET_E2,
            authorization=AUTHORIZATION,
            benchmark_path=BENCHMARK_PATH,
            root=ROOT,
        )

    assert not paths.result_path.exists()
    failure = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    assert failure["status"] == "INCOMPLETE_NOT_COMPLETED"
    assert failure["phase"] == "validation"
    assert failure["partial"]["evaluated_tasks"] == 18
    assert len(failure["partial"]["scores_so_far"]) == 18
    assert failure["llm_execution"]["failed_calls"] == 12
    assert failure["llm_execution"]["successful_calls"] == 7
    # actual call counters are preserved, never zeroed or invented
    assert failure["llm_execution"]["budget_used_calls"] == 19

    state = json.loads(paths.state_path.read_text(encoding="utf-8"))
    assert state["phase"] == "failed"
    assert state["failure_phase"] == "validation"


def test_e4_failure_reports_partial_sampling(tmp_path):
    paths = e4_paths(tmp_path)
    guardrails = LLMExecutionConfig(
        max_calls=E4_MAX_CALLS,
        max_retries=0,
        retry_delay_seconds=0.0,
        use_cache=False,
        cache_path=str(paths.cache_path),
        timeout_seconds=60.0,
    )
    # probe (1) + first genome (18) succeed, then the provider dies
    executor = make_executor(FailingLLMClient(succeed_for=19), guardrails)

    with pytest.raises(RuntimeError):
        run_e4_random_search(
            paths=paths,
            executor=executor,
            model=MODEL,
            tasks=tasks(),
            sheet=SHEET_E4,
            authorization=AUTHORIZATION,
            benchmark_path=BENCHMARK_PATH,
            root=ROOT,
        )

    assert not paths.result_path.exists()
    failure = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    assert failure["status"] == "INCOMPLETE_NOT_COMPLETED"
    assert failure["phase"] == "validation"
    # every genome was attempted; the interruption shows up in the real
    # failure counters rather than a fabricated partial tally
    assert failure["partial"]["sampled_count"] == 12
    assert len(failure["partial"]["fitness_scores"]) == 12
    assert failure["llm_execution"]["failed_calls"] == 198
    assert failure["llm_execution"]["successful_calls"] == 19


# ---------------------------------------------------------------------------
# Path isolation (E1 untouchable)
# ---------------------------------------------------------------------------


def test_output_inside_e1_directory_is_refused(tmp_path):
    paths = RunPaths.build(tmp_path / "results" / "final" / "e1_research_fresh", "e2_cache.json")

    with pytest.raises(RuntimeError, match="protected"):
        assert_isolated_paths(paths, root=tmp_path)


def test_e1_cache_names_are_refused(tmp_path):
    for name in sorted(E1_CACHE_NAMES):
        paths = RunPaths.build(tmp_path / "e2_static", name)

        with pytest.raises(RuntimeError, match="never reused"):
            assert_isolated_paths(paths, root=tmp_path)


def test_cache_outside_output_directory_is_refused(tmp_path):
    output = tmp_path / "e2_static"
    paths = RunPaths(
        output_dir=output,
        cache_path=tmp_path / "elsewhere" / "e2_cache.json",
        config_path=output / "config.json",
        state_path=output / "state.json",
        result_path=output / "result.json",
        failure_path=output / "failure.json",
        resume_path=output / "resume.json",
    )

    with pytest.raises(RuntimeError, match="fresh isolated file"):
        assert_isolated_paths(paths, root=tmp_path)


def test_e1_artifacts_untouched_by_b2_work(tmp_path):
    expected = {
        "results/final/e1_research_fresh/e1_cache_seed_42.json":
            "7eba3590ec76d1403ac512ef30ad5866",
        "results/final/e1_research_fresh/e1_cache_seed_43.json":
            "e0350e165f8bb2909f2ea89909bd4616",
        "results/final/e1_research_fresh/e1_cache_seed_44.json":
            "f3862dc01ba6d0cda9c85e4d0faff5f7",
        "results/review1_result.json":
            "930630393618d801032eec055f37b13f",
        "results/diagnostic_result.json":
            "00e0e2955d2d12950eb4d7380e947cf6",
        "results/research_result.json":
            "e65cc0736612e9c58ca2218264f51c1f",
        "results/phase12_opencode_pilot/result.json":
            "1f38298cf8df6cff30e05f882606937f",
        "results/final/e0_calibration/result.json":
            "ab26a63abfa62e9edb67106791d69642",
    }

    for relative, digest in expected.items():
        path = ROOT / relative
        assert path.exists(), f"missing protected artifact: {relative}"
        assert hashlib.md5(path.read_bytes()).hexdigest() == digest, (
            f"protected artifact changed: {relative}"
        )


# ---------------------------------------------------------------------------
# Drivers stay faithful to the authorized sheet (tests never call main())
# ---------------------------------------------------------------------------


def _load_driver(name: str):
    path = ROOT / "scripts" / name
    spec = importlib.util.spec_from_file_location(name[:-3], path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_e2_driver_sheet_matches_authorization():
    """Tests must never execute the driver: main() makes provider calls."""

    module = _load_driver("run_e2_static.py")

    assert module.B2_AUTHORIZATION_GRANTED is False
    assert module.E2_SESSION_CONFIRMATION_RECEIVED == ""
    assert module.SHEET["maximum_calls"] == E2_MAX_CALLS
    assert module.SHEET["expected_calls"] == 19
    assert module.SHEET["static_genome"] == STATIC_GENE_VALUES
    assert module.SHEET["endpoint"] == "http://localhost:11434/v1"
    assert module.SHEET["model"] == MODEL
    assert module.SHEET["task_count"] == 18
    assert module.SHEET["seed"] == 42
    assert module.SHEET["mutation"] == "none"
    assert module.SHEET["crossover"] is False
    assert module.SHEET["cloud_fallback"] == "FORBIDDEN"
    assert module.SHEET["paid_fallback"] == "FORBIDDEN"
    # main() is deliberately not invoked here: it would make provider calls.


def test_e4_driver_sheet_matches_authorization():
    module = _load_driver("run_e4_random_search.py")

    assert module.B2_AUTHORIZATION_GRANTED is False
    assert module.E4_SESSION_CONFIRMATION_RECEIVED == ""
    assert module.SHEET["maximum_calls"] == E4_MAX_CALLS
    assert module.SHEET["expected_calls"] in (216, 217)
    assert module.SHEET["k"] == E4_RANDOM_SEARCH_K
    assert module.SHEET["separate_cache"] is True
    assert module.SHEET["selection"] == "none"
    assert module.SHEET["mutation"] == "none"
    assert module.SHEET["endpoint"] == "http://localhost:11434/v1"
    assert module.SHEET["model"] == MODEL
    assert module.SHEET["cloud_fallback"] == "FORBIDDEN"
    # main() is deliberately not invoked here: it would make provider calls.


def test_driver_caches_and_outputs_are_separate_from_each_other_and_e1():
    e2 = _load_driver("run_e2_static.py")
    e4 = _load_driver("run_e4_random_search.py")

    assert e2.CACHE_PATH != e4.CACHE_PATH
    assert Path(e2.OUTPUT_DIR) != Path(e4.OUTPUT_DIR)
    assert e2.CACHE_PATH != e4.CACHE_PATH

    for driver in (e2, e4):
        output = Path(driver.OUTPUT_DIR).resolve()
        for protected in (
            "results/final/e1_research_fresh",
            "results/final/e1_research",
            "results/final/e0_calibration",
        ):
            assert output != (ROOT / protected).resolve()
            assert (ROOT / protected).resolve() not in output.parents
        assert driver.CACHE_PATH.startswith("results/final/")
        assert "/e1_" not in driver.CACHE_PATH
        assert driver.SHEET["endpoint"] == "http://localhost:11434/v1"
        assert driver.SHEET["model"] == MODEL


# ---------------------------------------------------------------------------
# Post-execution artifacts (skipped until each experiment actually runs)
# ---------------------------------------------------------------------------


def test_e2_executed_artifact_is_consistent():
    path = ROOT / "results/final/e2_static/result.json"
    if not path.exists():
        pytest.skip("E2 not executed yet")

    report = json.loads(path.read_text(encoding="utf-8"))

    assert report["status"] == "COMPLETED"
    assert report["experiment"] == "E2"
    assert report["batch"] == "B2"
    assert report["genome"]["planning_strategy"] == "direct"
    assert report["genome"]["reasoning_strategy"] == "concise"
    assert report["genome"]["verification_strategy"] == "none"
    assert report["genome"]["temperature"] == 0.0
    assert len(report["per_category"]) == 6
    assert any("no RQ-1 conclusion" in note for note in report["notes"])

    stats = report["llm_execution"]
    validate_execution_stats(stats, error_type=RuntimeError)
    assert stats["budget_used_calls"] <= E2_MAX_CALLS
    assert stats["failed_calls"] == 0
    assert stats["cache_misses"] == stats["budget_used_calls"]

    # config was persisted before the result existed, and is never rewritten
    config = json.loads(
        (path.parent / "config.json").read_text(encoding="utf-8")
    )
    assert config["status"] == "PREPARED_NOT_EXECUTED"
    assert config["persisted_at"] <= report["timestamp"]
    assert config["llm_guardrails"]["max_calls"] == E2_MAX_CALLS

    state = json.loads((path.parent / "state.json").read_text(encoding="utf-8"))
    assert state["phase"] == "completed"
    assert not (path.parent / "failure.json").exists()

    # authorization record keeps both the canonical and the received string
    auth = report["authorization"]
    assert auth["granted"] is True
    assert "verification" in "".join(auth).lower() or auth[
        "confirmation_verification"
    ]


def test_e4_failure_record_is_honest():
    """failure.json (attempt 1) is always an honest incomplete record."""

    output = ROOT / "results/final/e4_random_search"
    if not (output / "failure.json").exists():
        pytest.skip("E4 not executed yet")

    failure = json.loads((output / "failure.json").read_text(encoding="utf-8"))
    assert failure["status"] == "INCOMPLETE_NOT_COMPLETED"
    assert failure["result_written"] is False

    stats = failure["llm_execution"]
    assert stats["failed_calls"] >= 1
    assert stats["budget_used_calls"] == (
        stats["successful_calls"] + stats["failed_calls"]
    )
    assert stats["budget_used_calls"] <= E4_MAX_CALLS
    assert stats["budget_exhausted"] is False

    # partial progress of attempt 1 is recorded honestly
    assert failure["partial"]["sampled_count"] == E4_RANDOM_SEARCH_K
    assert len(failure["partial"]["fitness_scores"]) == E4_RANDOM_SEARCH_K

    cache = json.loads((output / "e4_cache.json").read_text(encoding="utf-8"))
    state = json.loads((output / "state.json").read_text(encoding="utf-8"))
    result_path = output / "result.json"

    if not result_path.exists():
        # before any resume: the cache holds exactly attempt 1's successes
        assert len(cache) == stats["successful_calls"]
        assert state["phase"] == "failed"
        return

    # after an authorized resume: the cache spans both attempts and equals
    # the combined successful count, while attempt 1's record is untouched
    combined = json.loads(
        result_path.read_text(encoding="utf-8")
    )["llm_execution"]
    assert len(cache) == combined["successful_calls"]
    assert state["phase"] == "completed"


def test_e4_completed_result_documents_any_prior_failure():
    """A completed result never hides the failed attempt it resumed from."""

    output = ROOT / "results/final/e4_random_search"
    result_path = output / "result.json"
    if not result_path.exists():
        pytest.skip("E4 has no completed result yet")

    report = json.loads(result_path.read_text(encoding="utf-8"))
    assert report["status"] == "COMPLETED"
    assert report["experiment"] == "E4"

    failure_path = output / "failure.json"
    if not failure_path.exists():
        # clean single-attempt completion
        assert "resume" not in report
        return

    failure = json.loads(failure_path.read_text(encoding="utf-8"))
    resume = report["resume"]
    assert resume["prior_attempt_failure_preserved"] is True
    assert resume["config_unchanged"] is True
    assert resume["budget_never_reset"] is True
    assert resume["prior_attempt_failure_record"] == str(failure_path)
    assert resume["prior_budget_used_calls"] == failure["llm_execution"][
        "budget_used_calls"
    ]

    prior = report["prior_attempt"]
    assert prior["llm_execution"] == failure["llm_execution"]
    assert prior["partial"] == failure["partial"]

    # the combined view surfaces the historical failure; the validated
    # resume-run view has this-run failures only
    combined = report["llm_execution"]
    run_view = report["llm_execution_resume_run"]
    assert combined["failed_calls"] >= 1
    assert run_view["failed_calls"] == 0
    assert combined["budget_used_calls"] == (
        combined["successful_calls"] + combined["failed_calls"]
    )
    assert combined["budget_used_calls"] <= E4_MAX_CALLS
    validate_execution_stats(run_view, error_type=RuntimeError)
    with pytest.raises(RuntimeError):
        validate_execution_stats(combined, error_type=RuntimeError)

    assert report["llm_execution_validation"]["validated_view"] == (
        "llm_execution_resume_run"
    )
    # config.json and failure.json from attempt 1 both survive the resume
    config = json.loads((output / "config.json").read_text(encoding="utf-8"))
    assert config["status"] == "PREPARED_NOT_EXECUTED"
    assert (output / "resume.json").exists()


def test_combined_b2_usage_within_authorized_ceiling():
    e2_path = ROOT / "results/final/e2_static/result.json"
    e4_result = ROOT / "results/final/e4_random_search/result.json"
    e4_failure = ROOT / "results/final/e4_random_search/failure.json"
    if not e2_path.exists() or not (e4_result.exists() or e4_failure.exists()):
        pytest.skip("B2 not executed yet")

    e2 = json.loads(e2_path.read_text(encoding="utf-8"))["llm_execution"]
    e4_source = e4_result if e4_result.exists() else e4_failure
    e4 = json.loads(e4_source.read_text(encoding="utf-8"))["llm_execution"]

    total = e2["budget_used_calls"] + e4["budget_used_calls"]
    assert e2["budget_max_calls"] == E2_MAX_CALLS
    assert e4["budget_max_calls"] == E4_MAX_CALLS
    assert total <= COMBINED_B2_MAX_CALLS


# ---------------------------------------------------------------------------
# Resume (attempt 2) mechanics — offline, no provider
# ---------------------------------------------------------------------------


class FailOnceLLMClient(LLMClient):
    """Fails exactly once at raw call number ``fail_at_call``."""

    def __init__(self, fail_at_call: int) -> None:
        self.fail_at_call = fail_at_call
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
        if self.calls == self.fail_at_call:
            raise RuntimeError("simulated provider timeout")
        return "42"


def attempt1_failure(tmp_path: Path, fail_at_call: int = 100) -> RunPaths:
    """Run E4 attempt 1 so it fails on one call, exactly as observed."""

    paths = e4_paths(tmp_path)
    guardrails = build_e4_guardrails(str(paths.cache_path))
    executor = make_executor(FailOnceLLMClient(fail_at_call), guardrails)

    with pytest.raises(RuntimeError):
        run_e4_random_search(
            paths=paths,
            executor=executor,
            model=MODEL,
            tasks=tasks(),
            sheet=SHEET_E4,
            authorization=AUTHORIZATION,
            benchmark_path=BENCHMARK_PATH,
            root=ROOT,
        )
    return paths


def test_attempt1_failure_record_enables_resume(tmp_path: Path):
    paths = attempt1_failure(tmp_path)

    prior = load_prior_attempt(
        paths, experiment="E4", expected_max=E4_MAX_CALLS
    )

    assert prior.failed_calls == 1
    assert prior.budget_used_calls == 216
    assert prior.successful_calls == 215
    assert prior.cache_entries == 215
    assert prior.budget_remaining == 3
    assert prior.budget_max_calls == E4_MAX_CALLS


def test_prior_attempt_rejects_fabricated_counters():
    base = {
        "experiment": "E4",
        "status": "INCOMPLETE_NOT_COMPLETED",
        "result_written": False,
        "phase": "validation",
        "recorded_at": "2026-09-27T00:00:00+00:00",
        "llm_execution": {
            "successful_calls": 215,
            "failed_calls": 1,
            "budget_used_calls": 216,
            "budget_max_calls": E4_MAX_CALLS,
        },
    }
    good = PriorAttempt.from_failure(
        json.loads(json.dumps(base)),
        experiment="E4",
        expected_max=E4_MAX_CALLS,
        cache_entries=215,
    )
    assert good.budget_remaining == 3

    cases = [
        # (mutation, cache_entries, match)
        ({**base, "status": "COMPLETED"}, 215, "honest incomplete"),
        ({**base, "experiment": "E2"}, 215, "expected 'E4'"),
        ({**base, "result_written": True}, 215, "completed"),
        (
            {
                **base,
                "llm_execution": {
                    "successful_calls": 215,
                    "failed_calls": 0,
                    "budget_used_calls": 215,
                    "budget_max_calls": E4_MAX_CALLS,
                },
            },
            215,
            "at least one failed",
        ),
        (
            {
                **base,
                "llm_execution": {
                    "successful_calls": 214,
                    "failed_calls": 1,
                    "budget_used_calls": 216,
                    "budget_max_calls": E4_MAX_CALLS,
                },
            },
            214,
            "invariant",
        ),
        (
            {
                **base,
                "llm_execution": {
                    "successful_calls": 215,
                    "failed_calls": 1,
                    "budget_used_calls": 216,
                    "budget_max_calls": 669,
                },
            },
            215,
            "ceiling",
        ),
        (base, 214, "Preserved cache"),
    ]

    for payload, cache_entries, message in cases:
        with pytest.raises(RuntimeError, match=message):
            PriorAttempt.from_failure(
                payload,
                experiment="E4",
                expected_max=E4_MAX_CALLS,
                cache_entries=cache_entries,
            )


def test_resume_requires_an_existing_failure_record(tmp_path: Path):
    paths = e4_paths(tmp_path)
    paths.output_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(RuntimeError, match="failure.json"):
        load_prior_attempt(
            paths, experiment="E4", expected_max=E4_MAX_CALLS
        )


def test_resume_never_runs_when_a_result_already_exists(tmp_path: Path):
    paths = e4_paths(tmp_path)
    guardrails = build_e4_guardrails(str(paths.cache_path))
    executor = make_executor(StubLLMClient(), guardrails)

    run_e4_random_search(
        paths=paths,
        executor=executor,
        model=MODEL,
        tasks=tasks(),
        sheet=SHEET_E4,
        authorization=AUTHORIZATION,
        benchmark_path=BENCHMARK_PATH,
        root=ROOT,
    )
    assert paths.result_path.exists()

    with pytest.raises(FileExistsError):
        load_prior_attempt(
            paths, experiment="E4", expected_max=E4_MAX_CALLS
        )


def test_resume_rejects_a_changed_sheet(tmp_path: Path):
    paths = attempt1_failure(tmp_path)
    guardrails = build_e4_guardrails(str(paths.cache_path))
    config = json.loads(paths.config_path.read_text(encoding="utf-8"))

    assert_resume_config_matches(config, sheet=SHEET_E4, guardrails=guardrails)

    with pytest.raises(RuntimeError, match="sheet mismatch"):
        assert_resume_config_matches(
            config, sheet={**SHEET_E4, "seed": 7}, guardrails=guardrails
        )

    with pytest.raises(RuntimeError, match="guardrail mismatch"):
        assert_resume_config_matches(
            config,
            sheet=SHEET_E4,
            guardrails=guardrails.model_copy(update={"max_calls": 999}),
        )


def test_resume_prepays_prior_usage_and_completes(tmp_path: Path):
    paths = attempt1_failure(tmp_path)
    config_before = paths.config_path.read_bytes()
    failure_before = paths.failure_path.read_bytes()
    guardrails = build_e4_guardrails(str(paths.cache_path))

    executor = make_executor(StubLLMClient(), guardrails)
    report = run_e4_random_search(
        paths=paths,
        executor=executor,
        model=MODEL,
        tasks=tasks(),
        sheet=SHEET_E4,
        authorization=AUTHORIZATION,
        benchmark_path=BENCHMARK_PATH,
        root=ROOT,
        resume_authorization={
            "granted": True,
            "confirmation_string": "offline-resume-authorization",
        },
    )

    # attempt 1 artifacts survive untouched
    assert paths.config_path.read_bytes() == config_before
    assert paths.failure_path.read_bytes() == failure_before
    assert (
        json.loads(paths.failure_path.read_text(encoding="utf-8"))["status"]
        == "INCOMPLETE_NOT_COMPLETED"
    )

    resume = json.loads(paths.resume_path.read_text(encoding="utf-8"))
    assert resume["status"] == "RESUME_AUTHORIZED"
    assert resume["attempt"] == 2
    assert resume["config_unchanged"] is True
    assert resume["prior_attempt"]["budget_used_calls"] == 216
    assert resume["prior_attempt"]["budget_remaining_before_resume"] == 3

    assert report["status"] == "COMPLETED"
    assert report["experiment"] == "E4"
    assert len(report["per_category"]) == 6

    combined = report["llm_execution"]
    assert combined["budget_max_calls"] == E4_MAX_CALLS
    assert combined["budget_used_calls"] == 217
    assert combined["successful_calls"] == 216
    assert combined["failed_calls"] == 1  # historical failure stays visible
    assert combined["historical_failed_calls"] == 1
    assert combined["this_run_failed_calls"] == 0
    assert combined["budget_remaining"] == 2
    assert combined["cache_hits"] == 217  # attempt1 1 + attempt2 216
    assert combined["cache_misses"] == 217  # attempt1 216 + attempt2 1
    assert combined["budget_used_calls"] == (
        combined["successful_calls"] + combined["failed_calls"]
    )

    run_view = report["llm_execution_resume_run"]
    assert run_view["failed_calls"] == 0
    assert run_view["recovery_run_successful_calls"] == 1
    validate_execution_stats(run_view, error_type=RuntimeError)
    with pytest.raises(RuntimeError):
        validate_execution_stats(combined, error_type=RuntimeError)

    # attempt-1 latency/tokens are preserved, never merged or discarded
    prior_block = report["prior_attempt"]
    assert prior_block["llm_execution"]["latency"]["count"] == 216
    assert combined["latency_scope"] == "attempt_2_only"
    assert combined["attempt_1_latency"]["count"] == 216

    assert report["resume"]["prior_budget_used_calls"] == 216
    assert report["resume"]["budget_used_after_resume"] == 217
    assert report["resume"]["budget_remaining_after_resume"] == 2
    assert report["resume"]["cache_reused_from_attempt_1"] == 215

    state = json.loads(paths.state_path.read_text(encoding="utf-8"))
    assert state["phase"] == "completed"


def test_e4_resume_gate_is_closed_and_string_is_documented():
    """Ships closed: both gates False, session strings empty, evidence intact.

    The §11/§12 strings were typed once in the 2026-09-27 executing
    session and are preserved in USER_*_CONFIRMATION_RECEIVED and in the
    result.json authorization block; no main() call here.
    """

    module = _load_driver("run_e4_random_search.py")

    assert module.B2_AUTHORIZATION_GRANTED is False
    assert module.E4_RESUME_AUTHORIZATION_GRANTED is False
    assert module.E4_SESSION_CONFIRMATION_RECEIVED == ""
    assert module.E4_RESUME_SESSION_CONFIRMATION_RECEIVED == ""
    assert (
        module.USER_RESUME_CONFIRMATION_RECEIVED.strip()
        == module.RESUME_CONFIRMATION
    )
    assert "Exact match" in module.RESUME_CONFIRMATION_VERIFICATION
    assert "216 of 219" in module.RESUME_CONFIRMATION
    assert "config.json and failure.json from attempt 1 are preserved" in (
        module.RESUME_CONFIRMATION
    )

    # the exact strings in the drivers are the strings documented in the
    # authorization sheet (whitespace-normalized: the sheet wraps lines)
    docs = " ".join(
        (ROOT / "docs" / "authorization.md").read_text(encoding="utf-8").split()
    )
    assert " ".join(module.CONFIRMATION.split()) in docs
    assert " ".join(module.RESUME_CONFIRMATION.split()) in docs

    # main() is deliberately not invoked here: it would make provider calls.
