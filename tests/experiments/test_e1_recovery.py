"""Offline tests for E1 recovery accounting (no provider calls)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.experiments.e1_recovery import (
    EvidenceSource,
    RecoveryBudgetError,
    assert_recovery_within_budget,
    build_recovery_manifest,
    combined_execution_stats,
    default_recovery_planned_calls,
    inspect_cache_file,
    seed_executor_from_manifest,
)
from evoagent.experiments.runner_support import validate_execution_stats
from evoagent.llm.cache import cache_key
from evoagent.llm.client import LLMClient, LLMError
from evoagent.llm.config import LLMExecutionConfig, LLMSettings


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


class FailThenStubClient(LLMClient):
    """First call fails (retryable), then succeeds."""

    def __init__(self) -> None:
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
        if self.calls == 1:
            raise LLMError("HTTP 500 from provider", retryable=True)
        return "ok"


def make_executor(
    client: LLMClient,
    *,
    max_calls: int = 669,
    use_cache: bool = True,
    cache_path: str | None = None,
) -> LLMExecutor:
    return LLMExecutor(
        client=client,
        settings=LLMSettings(
            base_url="http://127.0.0.1:11434/v1",
            default_max_tokens=64,
        ),
        execution=LLMExecutionConfig(
            max_calls=max_calls,
            max_retries=2,
            retry_delay_seconds=0.0,
            use_cache=use_cache,
            cache_path=cache_path,
            timeout_seconds=60.0,
        ),
        sleep_fn=lambda _s: None,
    )


def write_cache(path: Path, entries: int) -> None:
    payload = {
        f"key_{index:04d}": f"value_{index}" for index in range(entries)
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


def make_manifest(tmp_path: Path, *, failed: int = 1, seeds=(42, 43, 44)):
    for seed, count in zip(seeds, (144, 126, 126)):
        write_cache(tmp_path / f"e1_cache_seed_{seed}.json", count)
    return build_recovery_manifest(
        cache_dir=tmp_path,
        seeds=list(seeds),
        max_budget_calls=669,
        historical_failed_calls=failed,
        provider_http_200=398,
        provider_http_500=1,
        provider_failure_timestamp="2026-09-23T12:27:52+05:30",
        provider_failure_message="HTTP 500 during failed attempt",
        prior_retries=None,
    )


def test_recovered_cache_state_from_disk(tmp_path: Path):
    manifest = make_manifest(tmp_path)

    counts = {
        state.path.split("/")[-1]: state.entry_count
        for state in manifest.cache_files
        if "seed_" in state.path
    }
    assert counts["e1_cache_seed_42.json"] == 144
    assert counts["e1_cache_seed_43.json"] == 126
    assert counts["e1_cache_seed_44.json"] == 126
    assert manifest.prior_successful_calls == 396
    assert manifest.completed_seeds == [42, 43, 44]

    baseline = next(
        state for state in manifest.cache_files if "baseline" in state.path
    )
    assert baseline.exists is False
    assert "baseline" in manifest.pending_phases


def test_provider_call_accounting_invariant(tmp_path: Path):
    manifest = make_manifest(tmp_path)

    prior = manifest.prior_attempt
    assert manifest.prior_successful_calls == 396
    assert prior.successful_calls.source == EvidenceSource.PROVEN

    # Lower bound is observed; the point estimate is reconstructed.
    assert int(prior.failed_calls_lower_bound.value) == 1
    assert prior.failed_calls_lower_bound.source == EvidenceSource.PROVEN
    assert manifest.prior_failed_calls == 1
    assert prior.failed_calls.source == EvidenceSource.RECONSTRUCTED

    assert manifest.prior_budget_used == 397
    assert prior.budget_used.source == EvidenceSource.RECONSTRUCTED
    assert manifest.remaining_budget == 272

    # Conservative bound reserves one charge per unexplained HTTP 200.
    assert int(prior.failed_calls_upper_bound.value) == 3
    assert int(prior.budget_used_upper_bound.value) == 399
    assert int(prior.accounting_reserve_calls.value) == 2
    assert manifest.prior_budget_used_conservative == 399
    assert manifest.conservative_remaining_budget == 270
    assert (
        int(prior.budget_remaining_lower_bound.value)
        == manifest.conservative_remaining_budget
    )


def test_conservative_accounting_covers_unexplained_http_200s(
    tmp_path: Path,
):
    manifest = make_manifest(tmp_path)
    log = manifest.provider_log_evidence

    assert int(log["http_200_total"]["value"]) == 398
    assert int(log["cache_entry_total"]["value"]) == 396
    assert int(log["http_200_minus_cache"]["value"]) == 2
    assert log["http_200_minus_cache"]["source"] == "RECONSTRUCTED"

    note = " ".join(log["discrepancy_notes"])
    assert "only POST /v1/chat/completions" in note
    assert "UNKNOWN" in note
    assert "health checks" in note  # explicit: NOT EvoAgent health checks
    assert "GET/HEAD" in note  # explicitly rejected as an explanation

    # Reserve exactly mirrors the unexplained delta.
    reserve = int(
        manifest.prior_attempt.accounting_reserve_calls.value
    )
    assert reserve == int(log["http_200_minus_cache"]["value"])


def test_unknown_journal_fails_closed(tmp_path: Path):
    for seed, count in zip((42, 43, 44), (144, 126, 126)):
        write_cache(tmp_path / f"e1_cache_seed_{seed}.json", count)

    manifest = build_recovery_manifest(
        cache_dir=tmp_path,
        seeds=[42, 43, 44],
        max_budget_calls=669,
        historical_failed_calls=1,
        provider_http_200=None,
        provider_http_500=1,
        prior_retries=None,
    )

    assert manifest.prior_attempt.budget_used_upper_bound.source == (
        EvidenceSource.UNKNOWN
    )
    assert manifest.conservative_remaining_budget is None
    with pytest.raises(RecoveryBudgetError, match="conservative prior usage"):
        assert_recovery_within_budget(manifest, planned_new_calls=1)


def test_cache_hits_consume_zero_new_budget(tmp_path: Path):
    cache_path = tmp_path / "hit_cache.json"
    key = cache_key(
        model="m",
        system_prompt="sys",
        user_prompt="usr",
        temperature=0.0,
        max_tokens=64,
    )
    cache_path.write_text(json.dumps({key: "cached-output"}), encoding="utf-8")

    client = StubLLMClient()
    executor = make_executor(client, cache_path=str(cache_path))
    executor.seed_prior_usage(
        prior_successful_calls=10,
        prior_failed_calls=1,
        prior_budget_used=11,
        reason="test",
    )
    before = executor.execution_stats()["budget_used_calls"]

    output = executor.client.complete(
        model="m",
        system_prompt="sys",
        user_prompt="usr",
        temperature=0.0,
        max_tokens=64,
    )
    stats = executor.execution_stats()

    assert output == "cached-output"
    assert client.calls == 0
    assert stats["budget_used_calls"] == before
    assert stats["cache_hits"] == 1


def test_prior_attempts_cannot_reset_budget(tmp_path: Path):
    manifest = make_manifest(tmp_path)
    executor = make_executor(StubLLMClient())

    with pytest.raises(ValueError, match="non-negative"):
        executor.seed_prior_usage(
            prior_successful_calls=-1,
            prior_failed_calls=0,
            prior_budget_used=-1,
        )

    with pytest.raises(ValueError, match="invariant"):
        executor.seed_prior_usage(
            prior_successful_calls=10,
            prior_failed_calls=0,
            prior_budget_used=11,
        )

    with pytest.raises(ValueError, match="exceeds"):
        executor.seed_prior_usage(
            prior_successful_calls=700,
            prior_failed_calls=1,
            prior_budget_used=701,
        )

    executor.seed_prior_usage(
        prior_successful_calls=manifest.prior_successful_calls,
        prior_failed_calls=manifest.prior_failed_calls,
        prior_budget_used=manifest.prior_budget_used,
        reason="recovery",
    )
    stats = executor.execution_stats()
    assert stats["budget_used_calls"] == 397
    assert stats["budget_remaining"] == 272

    with pytest.raises(RuntimeError, match="before any provider call"):
        executor.seed_prior_usage(
            prior_successful_calls=1,
            prior_failed_calls=0,
            prior_budget_used=1,
        )


def test_incomplete_telemetry_remains_unknown(tmp_path: Path):
    manifest = make_manifest(tmp_path)

    assert manifest.prior_attempt.retries.source == EvidenceSource.UNKNOWN
    assert manifest.prior_attempt.retries.value is None
    joined = " ".join(manifest.unknowns)
    assert "retry count" in joined
    assert "successful retry" in joined


def test_historical_failure_preserved(tmp_path: Path):
    manifest = make_manifest(tmp_path)

    assert len(manifest.historical_attempt_failures) == 1
    failure = manifest.historical_attempt_failures[0]
    assert failure.http_status == 500
    assert failure.budget_charged is True
    assert failure.timestamp == "2026-09-23T12:27:52+05:30"

    executor = make_executor(StubLLMClient())
    block = seed_executor_from_manifest(executor, manifest)
    assert block["classification"] == "AUTHORIZED_RUN_FAILED"
    assert len(block["historical_attempt_failures"]) == 1
    conservative = block["conservative_accounting"]
    assert conservative["prior_budget_used_point_estimate"] == 397
    assert conservative["prior_budget_used_conservative"] == 399
    assert conservative["accounting_reserve_calls"] == 2
    assert conservative["remaining_conservative"] == 270

    stats = executor.execution_stats()
    assert stats["historical_failed_calls"] == 1
    assert stats["failed_calls"] == 0
    assert stats["prior_budget_used_calls"] == 397
    assert stats["prior_accounting_reserve_calls"] == 2
    assert stats["budget_used_calls"] == 399
    assert stats["budget_remaining"] == 270
    validate_execution_stats(stats, error_type=RuntimeError)


def test_completed_seed_caches_replay_without_provider(tmp_path: Path):
    cache_path = tmp_path / "replay.json"
    keys = []
    for index in range(5):
        key = cache_key(
            model="m",
            system_prompt=f"sys{index}",
            user_prompt=f"usr{index}",
            temperature=0.1 * index,
            max_tokens=64,
        )
        keys.append(key)
    write_cache_map = {key: f"out{index}" for index, key in enumerate(keys)}
    cache_path.write_text(json.dumps(write_cache_map), encoding="utf-8")

    client = StubLLMClient()
    executor = make_executor(client, cache_path=str(cache_path))
    executor.seed_prior_usage(
        prior_successful_calls=5,
        prior_failed_calls=1,
        prior_budget_used=6,
        reason="replay",
    )

    for index, key in enumerate(keys):
        _ = key
        output = executor.client.complete(
            model="m",
            system_prompt=f"sys{index}",
            user_prompt=f"usr{index}",
            temperature=0.1 * index,
            max_tokens=64,
        )
        assert output == f"out{index}"

    stats = executor.execution_stats()
    assert client.calls == 0
    assert stats["cache_hits"] == 5
    assert stats["budget_used_calls"] == 6
    assert stats["failed_calls"] == 0
    validate_execution_stats(stats, error_type=RuntimeError)


def test_baseline_pending_in_manifest(tmp_path: Path):
    manifest = make_manifest(tmp_path)
    assert manifest.pending_phases == ["baseline"]

    write_cache(tmp_path / "e1_cache_baseline.json", 18)
    refreshed = build_recovery_manifest(
        cache_dir=tmp_path,
        seeds=[42, 43, 44],
        max_budget_calls=669,
        historical_failed_calls=1,
        provider_http_200=None,
        provider_http_500=1,
        prior_retries=None,
    )
    assert "baseline" not in refreshed.pending_phases


def test_remaining_budget_calculation(tmp_path: Path):
    manifest = make_manifest(tmp_path)

    assert manifest.max_budget_calls == 669
    assert manifest.prior_budget_used == 397
    assert manifest.remaining_budget == 272
    assert (
        int(manifest.prior_attempt.budget_remaining.value) == 272
    )
    assert manifest.prior_attempt.budget_remaining.source == (
        EvidenceSource.RECONSTRUCTED
    )

    # The figure recovery may plan against is the conservative one.
    assert manifest.prior_budget_used_conservative == 399
    assert manifest.conservative_remaining_budget == 270
    assert (
        int(manifest.prior_attempt.budget_remaining_lower_bound.value) == 270
    )
    assert manifest.prior_attempt.budget_remaining_lower_bound.source == (
        EvidenceSource.RECONSTRUCTED
    )


def test_over_budget_recovery_rejected(tmp_path: Path):
    manifest = make_manifest(tmp_path)

    # Conservative remaining is 270, not the favorable 272.
    assert_recovery_within_budget(manifest, planned_new_calls=270)
    with pytest.raises(RecoveryBudgetError, match="exceed remaining"):
        assert_recovery_within_budget(manifest, planned_new_calls=271)

    planned = default_recovery_planned_calls(manifest)
    assert planned == 18 + 1 + 3 + 2
    assert planned <= manifest.conservative_remaining_budget

    unknown_manifest = make_manifest(tmp_path)
    unknown_manifest.prior_attempt.budget_used.source = EvidenceSource.UNKNOWN
    with pytest.raises(RecoveryBudgetError, match="budget_used is UNKNOWN"):
        assert_recovery_within_budget(
            unknown_manifest, planned_new_calls=1
        )

    unknown_upper = make_manifest(tmp_path)
    unknown_upper.prior_attempt.budget_used_upper_bound.source = (
        EvidenceSource.UNKNOWN
    )
    with pytest.raises(RecoveryBudgetError, match="conservative prior usage"):
        assert_recovery_within_budget(unknown_upper, planned_new_calls=1)


def test_missing_cache_evidence_fails_closed(tmp_path: Path):
    write_cache(tmp_path / "e1_cache_seed_42.json", 10)

    with pytest.raises(RecoveryBudgetError, match="missing/empty"):
        build_recovery_manifest(
            cache_dir=tmp_path,
            seeds=[42, 43, 44],
            max_budget_calls=669,
            historical_failed_calls=1,
            prior_retries=None,
        )


def test_zero_historical_failures_rejected(tmp_path: Path):
    for seed, count in zip((42, 43, 44), (1, 1, 1)):
        write_cache(tmp_path / f"e1_cache_seed_{seed}.json", count)

    with pytest.raises(RecoveryBudgetError, match="failed_calls"):
        build_recovery_manifest(
            cache_dir=tmp_path,
            seeds=[42, 43, 44],
            max_budget_calls=669,
            historical_failed_calls=0,
            prior_retries=None,
        )


def test_combined_stats_merge_preserves_history(tmp_path: Path):
    manifest = make_manifest(tmp_path)

    # Real path: stats come from an executor pre-charged by
    # seed_executor_from_manifest, so they are already cumulative.
    recovery_stats = {
        "prior_usage_seeded": True,
        "successful_calls": 396 + 19,
        "recovery_run_successful_calls": 19,
        "failed_calls": 0,
        "budget_used_calls": 399 + 19,
        "budget_max_calls": 669,
        "cache_hits": 500,
        "cache_misses": 19,
        "retries": 0,
    }

    combined = combined_execution_stats(recovery_stats, manifest)

    assert combined["successful_calls"] == 396 + 19
    assert combined["recovery_run_successful_calls"] == 19
    assert combined["failed_calls"] == 1
    assert combined["historical_failed_calls"] == 1
    assert combined["historical_failed_calls_conservative"] == 3
    assert combined["recovery_run_failed_calls"] == 0
    assert combined["prior_budget_used_calls"] == 397
    assert combined["prior_budget_used_conservative"] == 399
    assert combined["prior_accounting_reserve_calls"] == 2
    assert combined["budget_used_calls"] == 399 + 19
    assert combined["budget_remaining"] == 669 - (399 + 19)
    assert combined["budget_exhausted"] is False
    assert "never discarded" in combined["accounting_note"]


def test_combined_stats_merge_from_unseeded_stats(tmp_path: Path):
    manifest = make_manifest(tmp_path)
    recovery_stats = {
        "successful_calls": 19,
        "failed_calls": 0,
        "budget_used_calls": 19,
        "budget_max_calls": 669,
    }

    combined = combined_execution_stats(recovery_stats, manifest)

    assert combined["successful_calls"] == 396 + 19
    assert combined["budget_used_calls"] == 399 + 19
    assert combined["failed_calls"] == 1


def test_new_provider_failure_still_fails_validation(tmp_path: Path):
    executor = make_executor(FailThenStubClient(), use_cache=False)
    executor.seed_prior_usage(
        prior_successful_calls=10,
        prior_failed_calls=1,
        prior_budget_used=11,
        reason="test",
    )

    executor.client.complete(
        model="m",
        system_prompt="sys",
        user_prompt="usr",
        temperature=0.0,
        max_tokens=64,
    )
    stats = executor.execution_stats()

    # Retry succeeds after one failed attempt → this-run failed_calls=1.
    assert stats["failed_calls"] == 1
    with pytest.raises(RuntimeError, match="failed provider calls"):
        validate_execution_stats(stats, error_type=RuntimeError)


def test_inspect_cache_file_is_read_only(tmp_path: Path):
    path = tmp_path / "e1_cache_seed_42.json"
    write_cache(path, 3)
    before = path.read_bytes()

    state = inspect_cache_file(path)
    assert state.entry_count == 3
    assert state.md5 is not None
    assert path.read_bytes() == before


class DeterministicStubClient(LLMClient):
    """Prompt-dependent, deterministic stub: safe for offline replay."""

    def __init__(self) -> None:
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
        digest = hashlib.sha256(
            f"{model}|{system_prompt}|{user_prompt}|"
            f"{temperature}|{max_tokens}".encode("utf-8")
        ).hexdigest()[:16]
        return f"answer-{digest}"


def _replay_config(cache_template: str):
    from evoagent.experiments.research import (
        BaselineConfig,
        ResearchExperimentConfig,
        build_research_llm_guardrails,
    )

    guardrails = build_research_llm_guardrails(
        tasks_count=18,
        population_size=3,
        generations=2,
        cache_path=cache_template,
        runs=2,
        baseline_evaluations=1,
    )
    config = ResearchExperimentConfig(
        benchmark_path="benchmarks/research_tasks.yaml",
        seed=42,
        runs=2,
        population_size=3,
        generations=2,
        mutation_rate=0.2,
        tournament_size=3,
        elite_count=1,
        temperature_min=0.0,
        temperature_max=1.0,
        mutation_strategy="independent",
        record_diversity=True,
        record_lineage=True,
        crossover_enabled=False,
        model="qwen2.5:1.5b",
        baseline=BaselineConfig(),
        llm=guardrails,
    )
    return config, guardrails


def test_replay_reconstructs_evolution_with_only_baseline_calls(
    tmp_path: Path,
):
    """Step 6 + Step 8: preserved caches rebuild the study offline.

    Run 1 populates the per-seed caches (the "prior attempt"). The baseline
    cache is then removed, mirroring the real state (baseline never ran).
    Run 2 replays the whole study: evolution and probe must be served from
    the preserved caches, and only the 18 baseline evaluations may reach
    the provider.
    """
    from evoagent.experiments.research import run_research_experiment

    cache_template = str(tmp_path / "e1_cache.json")
    config, guardrails = _replay_config(cache_template)

    first_client = DeterministicStubClient()
    first = LLMExecutor(
        client=first_client,
        settings=LLMSettings(
            base_url="http://127.0.0.1:11434/v1",
            default_max_tokens=64,
        ),
        execution=guardrails,
        sleep_fn=lambda _s: None,
    )
    report_one = run_research_experiment(
        config=config,
        executor=first,
        model="qwen2.5:1.5b",
        environment={},
    )
    assert first_client.calls > 0

    baseline_cache = tmp_path / "e1_cache_baseline.json"
    assert baseline_cache.exists()
    baseline_entries = json.loads(baseline_cache.read_text(encoding="utf-8"))
    assert len(baseline_entries) == 18
    baseline_cache.unlink()  # baseline never ran in the failed attempt

    seed_entries = 0
    for seed in (42, 43):
        entries = json.loads(
            (tmp_path / f"e1_cache_seed_{seed}.json").read_text(
                encoding="utf-8"
            )
        )
        seed_entries += len(entries)
    assert seed_entries > 0

    manifest = build_recovery_manifest(
        cache_dir=tmp_path,
        seeds=[42, 43],
        max_budget_calls=guardrails.max_calls,
        historical_failed_calls=1,
        provider_http_200=seed_entries,
        provider_http_500=1,
        prior_retries=None,
    )
    assert manifest.pending_phases == ["baseline"]

    second_client = DeterministicStubClient()
    second = LLMExecutor(
        client=second_client,
        settings=LLMSettings(
            base_url="http://127.0.0.1:11434/v1",
            default_max_tokens=64,
        ),
        execution=guardrails,
        sleep_fn=lambda _s: None,
    )
    block = seed_executor_from_manifest(second, manifest)

    report_two = run_research_experiment(
        config=config,
        executor=second,
        model="qwen2.5:1.5b",
        environment={},
    )

    # Only the pending baseline reached the provider: 18 task evaluations.
    assert second_client.calls == 18
    stats = second.execution_stats()
    assert stats["cache_misses"] == 18
    assert stats["cache_hits"] > 0
    assert stats["failed_calls"] == 0
    validate_execution_stats(stats, error_type=RuntimeError)

    # Evolution results are reconstructed from cache, byte for byte.
    assert (
        report_one["metadata"]["fitness_progression"]
        == report_two["metadata"]["fitness_progression"]
    )
    assert (
        report_one["baseline"]["overall_mean_score"]
        == report_two["baseline"]["overall_mean_score"]
    )
    assert (
        report_one["initial_population"]["overall_mean_score"]
        == report_two["initial_population"]["overall_mean_score"]
    )
    assert (
        report_one["evolved_population"]["overall_mean_score"]
        == report_two["evolved_population"]["overall_mean_score"]
    )
    assert (
        report_one["improvement"] == report_two["improvement"]
    )
    assert block["classification"] == "AUTHORIZED_RUN_FAILED"

    final = combined_execution_stats(stats, manifest)
    assert final["budget_used_calls"] <= guardrails.max_calls
    assert final["budget_exhausted"] is False
    assert final["historical_failed_calls"] == 1


def test_baseline_pending_is_18_calls_for_t18(tmp_path: Path):
    from evoagent.benchmarks.loader import load_benchmark

    manifest = make_manifest(tmp_path)
    tasks = load_benchmark("benchmarks/research_tasks.yaml")

    assert len(tasks) == 18
    assert "baseline" in manifest.pending_phases
    assert default_recovery_planned_calls(
        manifest, baseline_tasks=len(tasks)
    ) == 18 + 1 + 3 + 2
    assert default_recovery_planned_calls(
        manifest, baseline_tasks=len(tasks)
    ) <= manifest.conservative_remaining_budget


PROTECTED_MD5 = {
    "results/review1_result.json": "930630393618d801032eec055f37b13f",
    "benchmarks/review1_tasks.yaml": "b0bf8ed6eddb84a22f02d5cdcbc6276b",
    "results/diagnostic_result.json": "00e0e2955d2d12950eb4d7380e947cf6",
    "results/research_result.json": "e65cc0736612e9c58ca2218264f51c1f",
    "results/phase12_opencode_pilot/result.json": (
        "1f38298cf8df6cff30e05f882606937f"
    ),
    "results/final/e0_calibration/result.json": (
        "ab26a63abfa62e9edb67106791d69642"
    ),
    "results/final/e1_research_fresh/e1_cache_seed_42.json": (
        "7eba3590ec76d1403ac512ef30ad5866"
    ),
    "results/final/e1_research_fresh/e1_cache_seed_43.json": (
        "e0350e165f8bb2909f2ea89909bd4616"
    ),
    "results/final/e1_research_fresh/e1_cache_seed_44.json": (
        "f3862dc01ba6d0cda9c85e4d0faff5f7"
    ),
    "results/final/e1_research/e1_cache_seed_42.json": (
        "57d5875177281382d667e88e8860760e"
    ),
    "results/final/e1_research/e1_cache_seed_43.json": (
        "71c73dbdfa31d8a680929cf8b5bda8ed"
    ),
    "results/final/e1_research/e1_cache_seed_44.json": (
        "157e7186badd3c65879f554fe00e8a20"
    ),
}


def test_protected_artifacts_remain_untouched():
    root = Path(__file__).resolve().parents[2]

    for relative, expected in PROTECTED_MD5.items():
        path = root / relative
        assert path.exists(), f"protected artifact missing: {relative}"
        assert hashlib.md5(path.read_bytes()).hexdigest() == expected, (
            f"protected artifact changed: {relative}"
        )

    # The baseline cache is created only by an authorized recovery run; if
    # present it must hold exactly the 18 T18 evaluations (never a mix-in
    # of seed-cache entries).
    baseline = root / "results/final/e1_research_fresh/e1_cache_baseline.json"
    if baseline.exists():
        entries = json.loads(baseline.read_text(encoding="utf-8"))
        assert len(entries) == 18


def test_prior_usage_reserve_cannot_exceed_ceiling():
    executor = make_executor(StubLLMClient(), max_calls=669)
    executor.seed_prior_usage(
        prior_successful_calls=396,
        prior_failed_calls=1,
        prior_budget_used=397,
        accounting_reserve_calls=2,
        reason="conservative",
    )
    stats = executor.execution_stats()
    assert stats["budget_used_calls"] == 399
    assert stats["budget_remaining"] == 270
    assert stats["prior_accounting_reserve_calls"] == 2

    with pytest.raises(ValueError, match="exceeds"):
        make_executor(
            StubLLMClient(), max_calls=669
        ).seed_prior_usage(
            prior_successful_calls=396,
            prior_failed_calls=1,
            prior_budget_used=397,
            accounting_reserve_calls=273,
        )


def test_executed_recovery_artifact_is_consistent():
    """Post-execution evidence checks (skipped until the artifact exists)."""
    root = Path(__file__).resolve().parents[2]
    path = root / "results/final/e1_research_fresh/result.json"
    if not path.exists():
        pytest.skip("recovery not executed yet")

    report = json.loads(path.read_text(encoding="utf-8"))
    metadata = report["metadata"]
    stats = metadata["llm_execution"]

    assert metadata["status"] == "COMPLETED_VIA_RECOVERY"
    assert metadata["recovery"]["recovery_status"] == "EXECUTED"
    assert metadata["recovery"]["classification"] == "AUTHORIZED_RUN_FAILED"
    assert metadata["recovery"]["manifest_status_at_execution_start"] == (
        "PREPARED_NOT_EXECUTED"
    )

    # Historical evidence is preserved, never merged away.
    assert stats["historical_failed_calls"] == 1
    assert stats["recovery_run_failed_calls"] == 0
    assert stats["failed_calls"] == 1
    assert stats["prior_accounting_reserve_calls"] == 2
    assert stats["prior_budget_used_calls"] == 397

    # Recovery-run view is what validation judges, and it is clean.
    run_view = metadata["llm_execution_recovery_run"]
    assert run_view["failed_calls"] == 0
    validate_execution_stats(run_view, error_type=RuntimeError)

    # Budget ceiling never breached; only baseline was new provider work.
    assert stats["budget_max_calls"] == 669
    assert stats["budget_used_calls"] <= 669
    assert stats["cache_misses"] == 18
    assert stats["cache_hits"] >= 396

    # No invented telemetry.
    integrity = metadata["recovery_integrity"]
    assert integrity["historical_retry_count"] == "UNKNOWN_NOT_FABRICATED"
    assert integrity["seed_caches_unmodified"] is True
    assert integrity["historical_http_500"]["http_status"] == 500
    assert integrity["historical_partial_attempt_is_completed_result"] is False
