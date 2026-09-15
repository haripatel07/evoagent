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
from evoagent.llm.client import (
    LLMClient,
    OpenAICompatibleClient,
)
from evoagent.llm.config import LLMSettings


class LLMExecutor(AgentExecutor):
    """
    Executes agents against a real LLM provider.

    The executor keeps agent logic separate from provider implementation:
    it builds prompts and results here, and delegates the actual completion
    call to a pluggable LLMClient.
    """

    def __init__(
        self,
        client: LLMClient,
        settings: LLMSettings | None = None,
    ) -> None:
        self.client = client
        self.settings = settings or LLMSettings()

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

    @classmethod
    def from_env(cls) -> "LLMExecutor":
        """
        Build an executor backed by the default OpenAI-compatible client,
        configured from environment variables.
        """

        settings = LLMSettings.from_env()

        return cls(
            client=OpenAICompatibleClient(settings),
            settings=settings,
        )
