from evoagent.agents.executor import (
    AgentExecutionResult,
    AgentExecutor,
)
from evoagent.agents.genome import AgentGenome
from evoagent.benchmarks.task import BenchmarkTask


class MockExecutor(AgentExecutor):
    """
    Deterministic executor used for development and testing.

    It simulates agent behavior without requiring an external LLM.
    """

    def execute(
        self,
        agent_id: str,
        genome: AgentGenome,
        task: BenchmarkTask,
    ) -> AgentExecutionResult:
        output = self._generate_output(genome, task)

        return AgentExecutionResult(
            agent_id=agent_id,
            task_id=task.id,
            output=output,
            success=True,
        )

    def _generate_output(
        self,
        genome: AgentGenome,
        task: BenchmarkTask,
    ) -> str:
        """
        Generate deterministic output based on the genome.

        This is intentionally simple. The purpose is to provide a
        controllable environment for testing evolutionary behavior.
        """

        if genome.verification_strategy == "self_check":
            return task.expected_output

        if (
            genome.planning_strategy == "plan_first"
            and genome.reasoning_strategy == "structured"
        ):
            return task.expected_output

        if genome.reasoning_strategy == "structured":
            return task.expected_output

        return self._incorrect_output(task)

    @staticmethod
    def _incorrect_output(task: BenchmarkTask) -> str:
        """
        Return a deterministic incorrect answer.
        """

        incorrect_outputs = {
            "coding_001": "12",
            "coding_002": "no",
            "coding_003": "list",
            "coding_004": "5",
            "coding_005": "TypeError",
        }

        return incorrect_outputs.get(task.id, "incorrect")