"""
Phase D3 tests: A8 latency, A9 token usage, A10 cost metadata, A11 tool usage.
"""

import pytest

from evoagent.agents.genome import AgentGenome
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.llm.config import LLMExecutionConfig
from evoagent.llm.latency import LatencyRecorder
from evoagent.llm.tokens import (
    UNAVAILABLE_MISSING_USAGE,
    UNAVAILABLE_NO_CALLS,
    TokenUsage,
    aggregate_token_usage,
    extract_usage,
)
from evoagent.llm.cost import (
    LOCAL_EXECUTION_COST,
    PROVIDER_MONETARY_COST_LOCAL,
    cost_metadata,
)
from evoagent.llm.tool_usage import (
    TOOL_USAGE_STATUS,
    tool_usage_metadata,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _genome():
    return AgentGenome(
        model="mock-model",
        system_prompt="You are a coding assistant.",
        planning_strategy="direct",
        reasoning_strategy="concise",
        verification_strategy="none",
        temperature=0.5,
    )


def _task():
    return BenchmarkTask(
        id="instr_001",
        description="Return the expected answer.",
        input="What is the answer?",
        expected_output="42",
        category="instruction",
        difficulty=1,
    )


class ScriptedClient:
    """Optional last_response_data simulates a provider usage payload."""

    def __init__(self, failures=None, success_output="ok", response_data=None):
        self._failures = list(failures or [])
        self._success_output = success_output
        self._response_data = response_data
        if response_data is not None:
            self.last_response_data = response_data
        self.calls = 0

    def complete(self, **kwargs):
        self.calls += 1
        if self._failures:
            raise self._failures.pop(0)
        return self._success_output


def _make_executor(client, *, max_retries=0, max_calls=None, use_cache=False):
    return LLMExecutor(
        client=client,
        execution=LLMExecutionConfig(
            max_calls=max_calls,
            max_retries=max_retries,
            retry_delay_seconds=0.0,
            use_cache=use_cache,
        ),
        sleep_fn=lambda _s: None,
    )


def _run_one(executor):
    return executor.execute(
        agent_id="agent_001",
        genome=_genome(),
        task=_task(),
    )


# ---------------------------------------------------------------------------
# A8: latency metrics
# ---------------------------------------------------------------------------

def test_latency_empty_aggregate():
    rec = LatencyRecorder()
    agg = rec.aggregate()
    assert agg == {
        "count": 0,
        "mean_ms": None,
        "median_ms": None,
        "p95_ms": None,
        "max_ms": None,
        "total_ms": 0.0,
    }


def test_latency_records_and_aggregates():
    rec = LatencyRecorder()
    for ms in (10.0, 20.0, 30.0):
        rec.record(ms)
    agg = rec.aggregate()
    assert agg["count"] == 3
    assert agg["mean_ms"] == pytest.approx(20.0, abs=0.001)
    assert agg["median_ms"] == pytest.approx(20.0, abs=0.001)
    assert agg["max_ms"] == pytest.approx(30.0, abs=0.001)
    assert agg["total_ms"] == pytest.approx(60.0, abs=0.001)
    assert agg["p95_ms"] is not None


def test_latency_ignores_negative_samples():
    rec = LatencyRecorder()
    rec.record(-5.0)
    rec.record(1.0)
    assert rec.aggregate()["count"] == 1


def test_latency_timed_records_on_exception():
    from evoagent.llm.client import LLMError

    rec = LatencyRecorder()
    with pytest.raises(LLMError):
        rec.timed(lambda: (_ for _ in ()).throw(LLMError("timeout")))
    assert rec.aggregate()["count"] == 1


def test_executor_records_latency_on_success():
    client = ScriptedClient(success_output="ok")
    executor = _make_executor(client)
    _run_one(executor)
    stats = executor.execution_stats()
    assert stats["latency"]["count"] == 1
    assert stats["latency"]["mean_ms"] is not None
    assert stats["latency"]["mean_ms"] >= 0.0


def test_executor_records_latency_on_failure():
    from evoagent.llm.client import LLMError

    client = ScriptedClient(failures=[LLMError("Request timed out.", retryable=True)])
    executor = _make_executor(client, max_retries=0)
    _run_one(executor)
    stats = executor.execution_stats()
    # Timeout attempt still produces a latency sample.
    assert stats["latency"]["count"] == 1


def test_executor_retry_attempts_independently_timed():
    from evoagent.llm.client import LLMError

    client = ScriptedClient(
        failures=[
            LLMError("Request timed out.", retryable=True),
            LLMError("Request timed out.", retryable=True),
        ],
        success_output="recovered",
    )
    executor = _make_executor(client, max_retries=2)
    _run_one(executor)
    stats = executor.execution_stats()
    # Each raw attempt (2 failures + 1 success) is timed independently.
    assert stats["latency"]["count"] == 3
    assert stats["successful_calls"] == 1


def test_cache_hits_not_recorded_as_latency():
    """Cache hits bypass the raw client instrumentation."""
    client = ScriptedClient(success_output="ok")
    executor = _make_executor(client, use_cache=True, max_calls=10)
    _run_one(executor)
    _run_one(executor)  # cache hit if cache_path/default works, else still a call
    stats = executor.execution_stats()
    # At minimum: samples only come from raw-client invocations; if the
    # second call was a cache hit it must not add a latency sample.
    assert stats["latency"]["count"] <= stats["cache_hits"] + stats["cache_misses"]
    if stats["cache_hits"] > 0:
        assert stats["latency"]["count"] == stats["cache_misses"]
    # Explicit: no negative or fabricated samples.
    assert stats["latency"]["total_ms"] >= 0.0


# ---------------------------------------------------------------------------
# A9: token usage
# ---------------------------------------------------------------------------

def test_extract_usage_from_valid_payload():
    usage = extract_usage(
        {
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 5,
                "total_tokens": 15,
            }
        }
    )
    assert usage.available is True
    assert usage.prompt_tokens == 10
    assert usage.completion_tokens == 5
    assert usage.total_tokens == 15
    assert usage.unavailable_reason is None


def test_extract_usage_missing_payload():
    usage = extract_usage(None)
    assert usage.available is False
    assert usage.unavailable_reason == UNAVAILABLE_MISSING_USAGE
    assert usage.prompt_tokens is None


def test_extract_usage_missing_usage_field():
    usage = extract_usage({"choices": []})
    assert usage.available is False
    assert usage.unavailable_reason == UNAVAILABLE_MISSING_USAGE


def test_extract_usage_invalid_fields_never_estimates():
    usage = extract_usage(
        {"usage": {"prompt_tokens": "10", "completion_tokens": 5, "total_tokens": 15}}
    )
    assert usage.available is False
    assert usage.unavailable_reason == UNAVAILABLE_MISSING_USAGE
    assert usage.prompt_tokens is None


def test_aggregate_empty_list():
    agg = aggregate_token_usage([])
    assert agg.available is False
    assert agg.unavailable_reason == UNAVAILABLE_NO_CALLS


def test_aggregate_all_unavailable():
    agg = aggregate_token_usage(
        [
            TokenUsage(available=False, unavailable_reason=UNAVAILABLE_MISSING_USAGE),
            TokenUsage(available=False, unavailable_reason=UNAVAILABLE_MISSING_USAGE),
        ]
    )
    assert agg.available is False
    assert agg.unavailable_reason == UNAVAILABLE_MISSING_USAGE


def test_aggregate_sums_available():
    agg = aggregate_token_usage(
        [
            TokenUsage(available=True, prompt_tokens=10, completion_tokens=5, total_tokens=15),
            TokenUsage(available=True, prompt_tokens=3, completion_tokens=2, total_tokens=5),
        ]
    )
    assert agg.available is True
    assert agg.prompt_tokens == 13
    assert agg.completion_tokens == 7
    assert agg.total_tokens == 20


def test_executor_tokens_unavailable_without_usage():
    client = ScriptedClient(success_output="ok")  # no last_response_data
    executor = _make_executor(client)
    _run_one(executor)
    stats = executor.execution_stats()
    assert stats["tokens"]["available"] is False
    assert stats["tokens"]["unavailable_reason"] == UNAVAILABLE_MISSING_USAGE


def test_executor_tokens_available_with_usage():
    client = ScriptedClient(
        success_output="ok",
        response_data={
            "choices": [{"message": {"content": "ok"}}],
            "usage": {
                "prompt_tokens": 7,
                "completion_tokens": 3,
                "total_tokens": 10,
            },
        },
    )
    executor = _make_executor(client)
    _run_one(executor)
    stats = executor.execution_stats()
    assert stats["tokens"]["available"] is True
    assert stats["tokens"]["prompt_tokens"] == 7
    assert stats["tokens"]["completion_tokens"] == 3
    assert stats["tokens"]["total_tokens"] == 10


def test_executor_no_calls_token_unavailable_reason():
    client = ScriptedClient(success_output="ok")
    executor = _make_executor(client)
    stats = executor.execution_stats()
    assert stats["tokens"]["available"] is False
    assert stats["tokens"]["unavailable_reason"] == UNAVAILABLE_NO_CALLS


def test_record_token_usage_manual():
    client = ScriptedClient(success_output="ok")
    executor = _make_executor(client)
    executor.record_token_usage(
        TokenUsage(available=True, prompt_tokens=1, completion_tokens=1, total_tokens=2)
    )
    stats = executor.execution_stats()
    assert stats["tokens"]["available"] is True
    assert stats["tokens"]["total_tokens"] == 2


# ---------------------------------------------------------------------------
# A10: cost metadata
# ---------------------------------------------------------------------------

def test_cost_metadata_local_conventions():
    meta = cost_metadata()
    assert meta["provider_monetary_cost"] == PROVIDER_MONETARY_COST_LOCAL
    assert meta["local_execution_cost"] == LOCAL_EXECUTION_COST
    assert meta["provider_monetary_cost"] == "not_applicable_local_ollama"
    assert meta["local_execution_cost"] == "not_measured"
    assert meta["wall_clock_seconds"] is None


def test_cost_metadata_with_wall_clock():
    meta = cost_metadata(wall_clock_seconds=12.5)
    assert meta["wall_clock_seconds"] == 12.5
    assert "$" not in str(meta["provider_monetary_cost"])
    assert "usd" not in str(meta["provider_monetary_cost"]).lower()


def test_cost_metadata_no_dollar_estimates():
    meta = cost_metadata(wall_clock_seconds=1.0)
    dumped = repr(meta)
    assert "$" not in dumped
    assert "0.00" not in meta["provider_monetary_cost"]
    assert "0.00" not in meta["local_execution_cost"]


def test_cost_exported_from_package():
    from evoagent.llm import cost_metadata as exported

    assert exported is cost_metadata


# ---------------------------------------------------------------------------
# A11: tool usage metadata
# ---------------------------------------------------------------------------

def test_tool_usage_not_evaluable_status():
    meta = tool_usage_metadata()
    assert meta["status"] == TOOL_USAGE_STATUS
    assert meta["status"] == "not_evaluable_agent_architecture_has_no_tools"
    assert meta["tool_calls"] == 0


def test_tool_usage_zero_is_architectural_constant():
    meta = tool_usage_metadata()
    assert "NOT" in meta["tool_calls_note"]
    assert "ineffective" in meta["tool_calls_note"]
    assert "no tool layer" in meta["tool_calls_note"].lower()


def test_tool_usage_documentation_present():
    meta = tool_usage_metadata()
    assert meta["documentation"]
    assert "not measurable" in meta["documentation"].lower()


def test_tool_usage_exported_from_package():
    from evoagent.llm import tool_usage_metadata as exported

    assert exported is tool_usage_metadata
