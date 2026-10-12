import threading
import time
from typing import Callable

from evoagent.agents.agent import Agent
from evoagent.agents.executor import (
    AgentExecutionResult,
    AgentExecutor,
)
from evoagent.agents.genome import AgentGenome
from evoagent.agents.prompts import (
    build_system_prompt,
    build_user_prompt,
)
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.llm.budget import (
    BudgetedLLMClient,
    ExecutionBudget,
)
from evoagent.llm.cache import (
    CachingLLMClient,
    LLMCache,
)
from evoagent.llm.client import (
    LLMClient,
    OpenAICompatibleClient,
)
from evoagent.llm.config import (
    LLMExecutionConfig,
    LLMSettings,
)
from evoagent.llm.failures import (
    FailureCategory,
    FailureLayer,
    FailureRecorder,
)
from evoagent.llm.latency import LatencyRecorder
from evoagent.llm.retry import RetryingLLMClient
from evoagent.llm.tokens import TokenUsage, aggregate_token_usage, extract_usage


class LLMExecutor(AgentExecutor):
    """
    Executes agents against a real LLM provider.

    The executor keeps agent logic separate from provider implementation:
    it builds prompts and results here, and delegates the actual completion
    call to a pluggable LLMClient. Optionally the raw client is wrapped in
    retry, cache, and budget layers for safe, bounded, observable runs.
    """

    def __init__(
        self,
        client: LLMClient,
        settings: LLMSettings | None = None,
        execution: LLMExecutionConfig | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings or LLMSettings()
        self.execution = execution or LLMExecutionConfig()

        self._raw_client = client

        # Instrumentation (A6/A8/A9): failure events, latency, tokens.
        # Created before client composition so the retry layer can share
        # the same FailureRecorder for RETRY_EVENT records.
        self._failure_recorder = FailureRecorder()
        self._latency_recorder = LatencyRecorder()
        self._token_usages: list[TokenUsage] = []
        self._token_lock = threading.Lock()

        budgeted = BudgetedLLMClient(
            client,
            ExecutionBudget(max_calls=self.execution.max_calls),
        )

        if self.execution.use_cache:
            caching = CachingLLMClient(
                budgeted,
                LLMCache(storage_path=self.execution.cache_path),
            )
        else:
            caching = budgeted

        self.client = RetryingLLMClient(
            caching,
            max_retries=self.execution.max_retries,
            retry_delay_seconds=self.execution.retry_delay_seconds,
            sleep_fn=sleep_fn,
            failure_recorder=self._failure_recorder,
        )

        self._budgeted_client = budgeted
        self._caching_client = caching if self.execution.use_cache else None
        self._retrying_client = self.client

        # Recovery accounting (E1): prior-attempt usage is pre-charged so a
        # new process never resets the study budget. Historical failures are
        # tracked separately from this-run failures so validate_execution_stats
        # still rejects any *new* failed provider call.
        self._prior_successful_calls = 0
        self._historical_failed_calls = 0
        self._prior_budget_used = 0
        self._prior_accounting_reserve = 0
        self._prior_usage_seeded = False
        self._prior_usage_reason = ""

        self._instrument_raw_client()

    def seed_prior_usage(
        self,
        *,
        prior_successful_calls: int,
        prior_failed_calls: int,
        prior_budget_used: int,
        accounting_reserve_calls: int = 0,
        reason: str = "",
    ) -> None:
        """
        Pre-charge this executor with a prior attempt's call accounting.

        Must be called before any provider call. Enforces:
          * non-negative inputs
          * budget_used == successful + failed (BudgetedLLMClient invariant)
          * prior usage + reserve never exceeds max_calls (budget never reset)
          * executor has not yet consumed budget or recorded calls

        ``accounting_reserve_calls`` is a conservative allowance for prior
        usage that cannot be proven exactly. It is charged against the
        budget (so the ceiling can never be breached under worst-case
        accounting) but is reported separately, never as an observed
        historical failure.

        This-run ``failed_calls`` stays at 0 so post-run validation still
        fails on *new* provider failures; historical failures are exposed
        via ``historical_failed_calls`` and combined reporting.
        """
        if (
            prior_successful_calls < 0
            or prior_failed_calls < 0
            or prior_budget_used < 0
            or accounting_reserve_calls < 0
        ):
            raise ValueError(
                "prior usage counters must be non-negative "
                "(budget may never be reset)"
            )

        if prior_budget_used != prior_successful_calls + prior_failed_calls:
            raise ValueError(
                "budget invariant violated: prior_budget_used must equal "
                "prior_successful_calls + prior_failed_calls "
                f"({prior_budget_used} != {prior_successful_calls} + "
                f"{prior_failed_calls})"
            )

        total_prior = prior_budget_used + accounting_reserve_calls
        max_calls = self.execution.max_calls
        if max_calls is not None and total_prior > max_calls:
            raise ValueError(
                f"prior_budget_used ({prior_budget_used}) plus reserve "
                f"({accounting_reserve_calls}) = {total_prior} exceeds "
                f"max_calls ({max_calls}); budget must not be extended"
            )

        budgeted = self._budgeted_client
        if (
            budgeted.budget.used_calls != 0
            or budgeted.successful_calls != 0
            or budgeted.failed_calls != 0
            or self._retrying_client.retries != 0
        ):
            raise RuntimeError(
                "seed_prior_usage must be called before any provider call"
            )

        budgeted.budget.used_calls = total_prior
        budgeted.successful_calls = prior_successful_calls
        self._prior_successful_calls = prior_successful_calls
        self._historical_failed_calls = prior_failed_calls
        self._prior_budget_used = prior_budget_used
        self._prior_accounting_reserve = accounting_reserve_calls
        self._prior_usage_seeded = True
        self._prior_usage_reason = reason

    def _instrument_raw_client(self) -> None:
        """
        Wrap the raw client's complete() to record latency and token usage.
        Failure events are recorded by _record_failure_from_exception.
        """
        raw = self._raw_client
        original_complete = raw.complete

        def instrumented_complete(**kwargs):
            start = time.perf_counter()
            try:
                output = original_complete(**kwargs)
            except Exception as exc:
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                self._latency_recorder.record(elapsed_ms)
                self._record_failure_from_exception(exc)
                raise
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            self._latency_recorder.record(elapsed_ms)
            return output

        # Preserve abstract interface: bind as method.
        raw.complete = instrumented_complete

    def _record_failure_from_exception(self, exc: Exception) -> None:
        from evoagent.llm.budget import BudgetExhaustedError
        from evoagent.llm.client import LLMError

        # Each exception object is recorded at most once. Provider-call
        # failures are recorded by instrumented_complete as they leave the
        # raw client; run_agent records only exceptions that never reached
        # the raw client (e.g. BudgetExhaustedError) or non-provider errors.
        if getattr(exc, "_evoagent_failure_recorded", False):
            return

        if isinstance(exc, BudgetExhaustedError):
            category = FailureCategory.BUDGET_EXHAUSTED
            retryable = False
        elif isinstance(exc, LLMError):
            message = str(exc).lower()
            if "timeout" in message or "timed out" in message:
                category = FailureCategory.TIMEOUT
            elif "http" in message:
                category = FailureCategory.HTTP_ERROR
            elif "connection" in message:
                category = FailureCategory.CONNECTION_FAILED
            elif "invalid" in message or "non-text" in message:
                category = FailureCategory.INVALID_RESPONSE
            elif getattr(exc, "retryable", False):
                category = FailureCategory.RETRYABLE_ATTEMPT
            else:
                category = FailureCategory.NON_RETRYABLE
            retryable = getattr(exc, "retryable", False)
        else:
            category = FailureCategory.NON_RETRYABLE
            retryable = False

        self._failure_recorder.record(
            layer=FailureLayer.PROVIDER_CALL,
            category=category,
            error_class=type(exc).__name__,
            message=str(exc),
            retryable=retryable,
        )
        setattr(exc, "_evoagent_failure_recorded", True)

    def execute(
        self,
        agent_id: str,
        genome: AgentGenome,
        task: BenchmarkTask,
        seed: int | None = None,
    ) -> AgentExecutionResult:
        """
        Execute a genome-based agent against a benchmark task.
        """

        agent = Agent.from_genome(agent_id, genome)

        return self.run_agent(agent, task, seed=seed)

    def run_agent(
        self,
        agent: Agent,
        task: BenchmarkTask,
        seed: int | None = None,
    ) -> AgentExecutionResult:
        """
        Execute a pre-constructed Agent against a benchmark task.

        ``seed``, when provided, is forwarded to the provider and
        participates in the response cache key, making sampling
        reproducible per (genome, task, seed).
        """

        try:
            config = agent.config
            max_tokens = (
                config.max_tokens
                if config.max_tokens is not None
                else self.settings.default_max_tokens
            )

            complete_kwargs = {
                "model": config.model,
                "system_prompt": build_system_prompt(config),
                "user_prompt": build_user_prompt(task),
                "temperature": config.temperature,
                "max_tokens": max_tokens,
            }
            if seed is not None:
                complete_kwargs["seed"] = seed

            output = self.client.complete(**complete_kwargs)

            # Attempt to capture token usage from the raw client if it
            # supports complete_with_metadata. Never fabricate tokens.
            raw = getattr(self, "_raw_client", None)
            if raw is not None and hasattr(raw, "last_response_data"):
                usage = extract_usage(getattr(raw, "last_response_data", None))
                with self._token_lock:
                    self._token_usages.append(usage)
            else:
                with self._token_lock:
                    self._token_usages.append(
                        TokenUsage(
                            available=False,
                            unavailable_reason="provider_response_missing_usage",
                        )
                    )

            return AgentExecutionResult(
                agent_id=agent.id,
                task_id=task.id,
                output=output,
                success=True,
            )
        except Exception as exc:
            self._record_failure_from_exception(exc)
            return AgentExecutionResult(
                agent_id=agent.id,
                task_id=task.id,
                output="",
                success=False,
                error=str(exc),
            )

    def record_token_usage(self, usage: TokenUsage) -> None:
        """
        Record a TokenUsage sample (used by instrumented callers/tests).
        """
        with self._token_lock:
            self._token_usages.append(usage)

    def execution_stats(self) -> dict:
        """
        Report call accounting for the composed client chain.

        Values are cumulative for the lifetime of the executor, covering
        successful and failed provider calls, retries, cache hits/misses,
        budget consumption, failure events, latency aggregates, and token
        usage.
        """
        stats = {
            "successful_calls": self._budgeted_client.successful_calls,
            "failed_calls": self._budgeted_client.failed_calls,
            "retries": self._retrying_client.retries,
            "cache_hits": 0,
            "cache_misses": 0,
            "budget_max_calls": self.execution.max_calls,
            "budget_used_calls": self._budgeted_client.budget.used_calls,
            "budget_remaining": self._budgeted_client.budget.remaining,
            "budget_exhausted": self._budgeted_client.budget.exhausted,
        }

        if self._prior_usage_seeded:
            stats["prior_successful_calls"] = self._prior_successful_calls
            stats["historical_failed_calls"] = self._historical_failed_calls
            stats["prior_budget_used_calls"] = self._prior_budget_used
            stats["prior_accounting_reserve_calls"] = (
                self._prior_accounting_reserve
            )
            stats["prior_usage_seeded"] = True
            stats["prior_usage_reason"] = self._prior_usage_reason
            stats["recovery_run_successful_calls"] = (
                self._budgeted_client.successful_calls
                - self._prior_successful_calls
            )

        if self._caching_client is not None:
            stats["cache_hits"] = self._caching_client.cache_hits
            stats["cache_misses"] = self._caching_client.cache_misses

        # A6: failure events and counts.
        failure_stats = self._failure_recorder.stats()
        stats["failure_events"] = failure_stats["failure_events"]
        stats["failure_counts"] = failure_stats["failure_counts"]

        # A8: latency aggregates.
        stats["latency"] = self._latency_recorder.aggregate()

        # A9: token usage aggregate.
        with self._token_lock:
            token_samples = list(self._token_usages)
        token_agg = aggregate_token_usage(token_samples)
        stats["tokens"] = token_agg.model_dump()

        return stats

    def set_cache_path(self, storage_path: str | None) -> None:
        """
        Replace the active response cache with one backed by storage_path.

        Multi-phase studies (e.g., research runs with per-seed cache
        isolation and a shared-baseline cache) use this to rotate the
        cache file between phases while keeping the single execution
        budget and the cumulative cache hit/miss statistics. A storage
        path of None switches to a fresh in-memory cache. This is a
        no-op when caching is disabled.
        """

        if self._caching_client is None:
            return

        self._caching_client.cache = LLMCache(storage_path=storage_path)

    @classmethod
    def from_env(
        cls,
        execution: LLMExecutionConfig | None = None,
    ) -> "LLMExecutor":
        """
        Build an executor backed by the default OpenAI-compatible client,
        configured from environment variables and the execution guardrails.
        """

        settings = LLMSettings.from_env()
        execution = execution or LLMExecutionConfig()

        if execution.timeout_seconds is not None:
            settings = settings.model_copy(
                update={"timeout_seconds": execution.timeout_seconds}
            )

        return cls(
            client=OpenAICompatibleClient(settings),
            settings=settings,
            execution=execution,
        )
