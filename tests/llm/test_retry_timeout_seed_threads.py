"""Tests for the retryable-TimeoutError fix, seed cache keys, and the
thread-safety guarantees of the executor client chain.

Background: a bare ``TimeoutError`` from ``urlopen`` (read timeout;
``socket.timeout`` is an alias since 3.10) used to escape the
``LLMError`` retry path entirely and killed E16's llama arm. These tests
pin the fixed contract:

- ``OpenAICompatibleClient`` converts a read ``TimeoutError`` into a
  retryable ``LLMError``.
- ``is_retryable(TimeoutError)`` is True (defense in depth).
- ``RetryingLLMClient`` actually retries a timed-out call.
- ``cache_key`` is unchanged for seedless calls (historical caches keep
  resolving) and differs when seeds differ.
- Budget consumption is atomic under a ThreadPool, the cache survives
  concurrent get/put, and ``last_response_data`` is thread-local.

Offline only: no provider call, no network.
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest

from evoagent.agents.executor import AgentExecutionResult
from evoagent.llm.budget import (
    BudgetExhaustedError,
    BudgetedLLMClient,
    ExecutionBudget,
)
from evoagent.llm.cache import CachingLLMClient, LLMCache, cache_key
from evoagent.llm.client import LLMClient, LLMError, OpenAICompatibleClient
from evoagent.llm.config import LLMSettings
from evoagent.llm.failures import (
    FailureCategory,
    FailureLayer,
    FailureRecorder,
)
from evoagent.llm.latency import LatencyRecorder
from evoagent.llm.retry import RetryingLLMClient, is_retryable


# ---------------------------------------------------------------------------
# TimeoutError is retryable
# ---------------------------------------------------------------------------


def test_is_retryable_timeout_error():
    assert is_retryable(TimeoutError("timed out")) is True


def test_is_retryable_still_rejects_permanent_errors():
    assert is_retryable(LLMError("bad request", retryable=False)) is False
    assert is_retryable(ValueError("boom")) is False


def test_openai_client_converts_read_timeout_to_retryable_llm_error():
    client = OpenAICompatibleClient(
        LLMSettings(base_url="http://127.0.0.1:9/v1", timeout_seconds=0.01)
    )
    with patch(
        "evoagent.llm.client.url_request.urlopen",
        side_effect=TimeoutError("timed out"),
    ):
        with pytest.raises(LLMError) as excinfo:
            client.complete(
                model="m",
                system_prompt="s",
                user_prompt="u",
                temperature=0.0,
                max_tokens=8,
            )
    assert excinfo.value.retryable is True
    assert "timed out" in str(excinfo.value)


def test_retrying_client_retries_a_timed_out_call():
    class FlakyTimeoutClient(LLMClient):
        def __init__(self) -> None:
            self.calls = 0

        def complete(self, **kwargs) -> str:
            self.calls += 1
            if self.calls == 1:
                raise TimeoutError("timed out")
            return "ok"

    inner = FlakyTimeoutClient()
    retrying = RetryingLLMClient(inner, max_retries=2, sleep_fn=lambda _s: None)
    assert (
        retrying.complete(
            model="m",
            system_prompt="s",
            user_prompt="u",
            temperature=0.0,
            max_tokens=8,
        )
        == "ok"
    )
    assert inner.calls == 2
    assert retrying.retries == 1


def test_retrying_client_still_reraises_permanent_errors_immediately():
    class PermanentClient(LLMClient):
        def __init__(self) -> None:
            self.calls = 0

        def complete(self, **kwargs) -> str:
            self.calls += 1
            raise LLMError("nope", retryable=False)

    inner = PermanentClient()
    retrying = RetryingLLMClient(inner, max_retries=3, sleep_fn=lambda _s: None)
    with pytest.raises(LLMError):
        retrying.complete(
            model="m",
            system_prompt="s",
            user_prompt="u",
            temperature=0.0,
            max_tokens=8,
        )
    assert inner.calls == 1


# ---------------------------------------------------------------------------
# Seed in the cache key
# ---------------------------------------------------------------------------


BASE_KEY_KWARGS = dict(
    model="m",
    system_prompt="s",
    user_prompt="u",
    temperature=0.7,
    max_tokens=128,
)


def test_cache_key_unchanged_for_seedless_calls():
    # The five-field SHA-256 is the historical contract every frozen
    # cache (including E16) was written with; a seedless key must stay
    # byte-identical to it.
    import hashlib
    import json

    expected = hashlib.sha256(
        json.dumps(
            {
                "model": "m",
                "system_prompt": "s",
                "user_prompt": "u",
                "temperature": 0.7,
                "max_tokens": 128,
            },
            sort_keys=True,
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()
    assert cache_key(**BASE_KEY_KWARGS) == expected


def test_cache_key_differs_when_seed_differs():
    k_none = cache_key(**BASE_KEY_KWARGS)
    k_1 = cache_key(**BASE_KEY_KWARGS, seed=1)
    k_2 = cache_key(**BASE_KEY_KWARGS, seed=2)
    assert len({k_none, k_1, k_2}) == 3


def test_seedless_and_seeded_calls_do_not_share_cache_entries(tmp_path: Path):
    cache = LLMCache(storage_path=tmp_path / "c.json")
    cache.put(cache_key(**BASE_KEY_KWARGS), "seedless-output")
    assert (
        cache.get(cache_key(**BASE_KEY_KWARGS, seed=1)) is None
    ), "a seeded call must not resolve a seedless entry"
    assert cache.get(cache_key(**BASE_KEY_KWARGS)) == "seedless-output"


class RecordingClient(LLMClient):
    def __init__(self, output: str = "out") -> None:
        self.output = output
        self.seeds: list[int | None] = []

    def complete(self, *, seed=None, **kwargs) -> str:
        self.seeds.append(seed)
        return self.output


def test_caching_client_forwards_seed_and_keys_by_it():
    inner = RecordingClient()
    caching = CachingLLMClient(inner, LLMCache())
    a = caching.complete(**BASE_KEY_KWARGS, seed=7)
    b = caching.complete(**BASE_KEY_KWARGS, seed=7)
    c = caching.complete(**BASE_KEY_KWARGS, seed=8)
    assert a == b == "out"
    assert c == "out"
    assert inner.seeds == [7, 8], "second seed-7 call must be a cache hit"
    assert caching.cache_hits == 1
    assert caching.cache_misses == 2


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------


def test_budget_consume_is_atomic_under_threadpool():
    budget = ExecutionBudget(max_calls=50)

    def attempt(_: int) -> bool:
        return budget.consume()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(200)))

    assert sum(results) == 50
    assert budget.used_calls == 50
    assert budget.exhausted is True


def test_budgeted_client_never_exceeds_max_calls_under_concurrency():
    inner = RecordingClient()
    budgeted = BudgetedLLMClient(
        inner, ExecutionBudget(max_calls=25)
    )

    def attempt(_: int) -> str:
        try:
            return budgeted.complete(**BASE_KEY_KWARGS)
        except BudgetExhaustedError:
            return "exhausted"

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(attempt, range(100)))

    assert outcomes.count("exhausted") == 75
    assert budgeted.budget.used_calls == 25
    assert budgeted.successful_calls == 25
    assert budgeted.failed_calls == 0


def test_llm_cache_survives_concurrent_puts(tmp_path: Path):
    cache = LLMCache(storage_path=tmp_path / "shared.json")

    def put(i: int) -> None:
        cache.put(f"key-{i}", f"value-{i}")

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(put, range(100)))

    assert len([i for i in range(100) if cache.get(f"key-{i}")]) == 100
    # The write-through file must be a valid, complete JSON mapping.
    import json

    on_disk = json.loads((tmp_path / "shared.json").read_text())
    assert len(on_disk) == 100


def test_last_response_data_is_thread_local():
    client = OpenAICompatibleClient(
        LLMSettings(base_url="http://127.0.0.1:9/v1")
    )
    seen: dict[int, dict | None] = {}

    def worker(i: int) -> None:
        client.last_response_data = {"tag": i}
        # Yield so other threads interleave their writes.
        barrier.wait()
        seen[i] = client.last_response_data

    barrier = threading.Barrier(4)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(worker, range(4)))

    assert seen == {i: {"tag": i} for i in range(4)}


def test_failure_recorder_is_thread_safe():
    recorder = FailureRecorder()

    def record(i: int) -> None:
        recorder.record(
            layer=FailureLayer.PROVIDER_CALL,
            category=FailureCategory.TIMEOUT,
            error_class="TimeoutError",
            message=f"timeout {i}",
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(record, range(250)))

    stats = recorder.stats()
    assert len(stats["failure_events"]) == 200  # capped at MAX
    assert (
        stats["failure_counts"]["provider_call:timeout"] == 200
    )


def test_latency_recorder_is_thread_safe():
    recorder = LatencyRecorder()

    def record(i: int) -> None:
        recorder.record(float(i))

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(record, range(200)))

    agg = recorder.aggregate()
    assert agg["count"] == 200
    assert agg["total_ms"] == sum(float(i) for i in range(200))


# ---------------------------------------------------------------------------
# end-to-end: executor run with seed
# ---------------------------------------------------------------------------


def test_executor_run_agent_passes_seed_and_records_success():
    from evoagent.agents.genome import AgentGenome
    from evoagent.agents.llm_executor import LLMExecutor
    from evoagent.benchmarks.task import BenchmarkTask

    inner = RecordingClient(output="#### 42")
    executor = LLMExecutor(
        client=inner,
        settings=LLMSettings(default_max_tokens=64),
    )
    genome = AgentGenome(
        model="qwen2.5:1.5b",
        system_prompt="sys",
        planning_strategy="plan_first",
        reasoning_strategy="structured",
        verification_strategy="self_check",
        temperature=0.0,
    )
    task = BenchmarkTask(
        id="t1",
        description="d",
        input="What is 42?",
        expected_output="42",
        category="reasoning",
        difficulty=1,
    )
    result = executor.execute("agent", genome, task, seed=42)
    assert isinstance(result, AgentExecutionResult)
    assert result.success is True
    assert result.output == "#### 42"
    assert inner.seeds == [42]
    assert executor.execution_stats()["successful_calls"] == 1
