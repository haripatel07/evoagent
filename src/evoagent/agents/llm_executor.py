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
from evoagent.llm.retry import RetryingLLMClient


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
        )

        self._budgeted_client = budgeted
        self._caching_client = caching if self.execution.use_cache else None
        self._retrying_client = self.client

    def execute(
        self,
        agent_id: str,
        genome: AgentGenome,
        task: BenchmarkTask,
    ) -> AgentExecutionResult:
        """
        Execute a genome-based agent against a benchmark task.
        """

        agent = Agent.from_genome(agent_id, genome)

        return self.run_agent(agent, task)

    def run_agent(
        self,
        agent: Agent,
        task: BenchmarkTask,
    ) -> AgentExecutionResult:
        """
        Execute a pre-constructed Agent against a benchmark task.
        """

        try:
            config = agent.config
            max_tokens = (
                config.max_tokens
                if config.max_tokens is not None
                else self.settings.default_max_tokens
            )

            output = self.client.complete(
                model=config.model,
                system_prompt=build_system_prompt(config),
                user_prompt=build_user_prompt(task),
                temperature=config.temperature,
                max_tokens=max_tokens,
            )

            return AgentExecutionResult(
                agent_id=agent.id,
                task_id=task.id,
                output=output,
                success=True,
            )
        except Exception as exc:
            return AgentExecutionResult(
                agent_id=agent.id,
                task_id=task.id,
                output="",
                success=False,
                error=str(exc),
            )

    def execution_stats(self) -> dict:
        """
        Report call accounting for the composed client chain.

        Values are cumulative for the lifetime of the executor, covering
        successful and failed provider calls, retries, cache hits/misses,
        and budget consumption.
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

        if self._caching_client is not None:
            stats["cache_hits"] = self._caching_client.cache_hits
            stats["cache_misses"] = self._caching_client.cache_misses

        return stats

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
