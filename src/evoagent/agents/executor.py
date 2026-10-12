from abc import ABC, abstractmethod

from evoagent.agents.genome import AgentGenome
from evoagent.benchmarks.task import BenchmarkTask


class AgentExecutionResult:
    """
    Result produced after executing an agent on a benchmark task.
    """

    def __init__(
        self,
        agent_id: str,
        task_id: str,
        output: str,
        success: bool = True,
        error: str | None = None,
    ) -> None:
        self.agent_id = agent_id
        self.task_id = task_id
        self.output = output
        self.success = success
        self.error = error


class AgentExecutor(ABC):
    """
    Abstract interface for executing an AgentGenome.
    """

    @abstractmethod
    def execute(
        self,
        agent_id: str,
        genome: AgentGenome,
        task: BenchmarkTask,
        seed: int | None = None,
    ) -> AgentExecutionResult:
        """
        Execute an agent against a benchmark task.

        ``seed``, when provided, requests reproducible sampling for the
        underlying provider (ignored by deterministic executors).
        """
        raise NotImplementedError