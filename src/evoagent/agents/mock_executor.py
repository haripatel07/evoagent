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
        seed: int | None = None,
    ) -> AgentExecutionResult:
        # seed is accepted for interface parity with LLMExecutor; the mock
        # is fully deterministic and does not sample.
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
        Generate deterministic output based on genome quality.

        The mock environment intentionally creates a fitness landscape
        where stronger combinations of genome traits perform better.
        """

        quality = 0

        if genome.planning_strategy == "plan_first":
            quality += 1

        if genome.reasoning_strategy == "structured":
            quality += 1

        if genome.verification_strategy == "self_check":
            quality += 1

        if 0.2 <= genome.temperature <= 0.6:
            quality += 1

        # Four strong traits produce a perfect solution.
        if quality >= 4:
            return task.expected_output

        # Three strong traits solve some tasks.
        if quality == 3 and task.difficulty <= 1:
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