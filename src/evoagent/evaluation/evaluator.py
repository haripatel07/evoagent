from evoagent.agents.executor import AgentExecutionResult
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evaluation.result import EvaluationResult


class Evaluator:
    """
    Evaluates agent execution results against benchmark tasks.
    """

    def evaluate(
        self,
        execution_result: AgentExecutionResult,
        task: BenchmarkTask,
    ) -> EvaluationResult:
        """
        Compare the agent output with the expected benchmark output.
        """

        actual = self._normalize(execution_result.output)
        expected = self._normalize(task.expected_output)

        correct = (
            execution_result.success
            and actual == expected
        )

        score = 1.0 if correct else 0.0

        return EvaluationResult(
            agent_id=execution_result.agent_id,
            task_id=task.id,
            expected_output=task.expected_output,
            actual_output=execution_result.output,
            correct=correct,
            score=score,
        )

    @staticmethod
    def _normalize(value: str) -> str:
        """
        Normalize output before comparison.
        """

        return value.strip().lower()