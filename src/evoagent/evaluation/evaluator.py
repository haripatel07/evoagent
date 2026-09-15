import json

from evoagent.agents.executor import AgentExecutionResult
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evaluation.result import EvaluationResult


class Evaluator:
    """
    Evaluates agent execution results against benchmark tasks.

    Scoring is fully deterministic and prompt-free. Each task can declare a
    `TaskScoring` contract (exact, accepted, contains, or json_keys) and the
    evaluator applies it uniformly. Tasks without a contract keep the
    historical exact normalized-match behavior.
    """

    def evaluate(
        self,
        execution_result: AgentExecutionResult,
        task: BenchmarkTask,
    ) -> EvaluationResult:
        """
        Compare the agent output with the expected benchmark output.

        A failed or empty execution always scores zero. Partial credit is
        only granted by the task's declared scoring contract.
        """

        if not execution_result.success:
            return EvaluationResult(
                agent_id=execution_result.agent_id,
                task_id=task.id,
                expected_output=task.expected_output,
                actual_output=execution_result.output,
                correct=False,
                score=0.0,
            )

        scoring = task.scoring

        if scoring is None or scoring.mode == "exact":
            score = self._score_exact(
                execution_result.output,
                task.expected_output,
            )
        elif scoring.mode == "accepted":
            score = self._score_accepted(
                execution_result.output,
                task.expected_output,
                scoring.accepted,
            )
        elif scoring.mode == "contains":
            score = self._score_contains(
                execution_result.output,
                scoring.required,
                scoring.weights,
            )
        else:
            score = self._score_json_keys(
                execution_result.output,
                task.expected_output,
                scoring.required,
                scoring.weights,
            )

        correct = score >= 1.0

        return EvaluationResult(
            agent_id=execution_result.agent_id,
            task_id=task.id,
            expected_output=task.expected_output,
            actual_output=execution_result.output,
            correct=correct,
            score=score,
        )

    def _score_exact(self, actual: str, expected: str) -> float:
        return 1.0 if self._normalize(actual) == self._normalize(expected) else 0.0

    def _score_accepted(
        self,
        actual: str,
        expected: str,
        accepted: list[str],
    ) -> float:
        normalized = self._normalize(actual)

        candidates = {
            self._normalize(expected),
            *{self._normalize(alias) for alias in accepted},
        }

        return 1.0 if normalized in candidates else 0.0

    def _score_contains(
        self,
        actual: str,
        required: list[str],
        weights: list[float] | None,
    ) -> float:
        normalized = self._normalize(actual)

        if not normalized:
            return 0.0

        item_weights = self._effective_weights(required, weights)

        score = sum(
            weight
            for item, weight in zip(required, item_weights)
            if self._normalize(item) in normalized
        )

        return self._clamp(score)

    def _score_json_keys(
        self,
        actual: str,
        expected: str,
        required_keys: list[str],
        weights: list[float] | None,
    ) -> float:
        try:
            expected_json = json.loads(expected)
            actual_json = json.loads(actual)
        except json.JSONDecodeError:
            return 0.0

        if not isinstance(actual_json, dict) or not isinstance(
            expected_json, dict
        ):
            return 0.0

        keys = required_keys or list(expected_json.keys())
        item_weights = self._effective_weights(keys, weights)

        if not keys:
            return 0.0

        score = 0.0

        for key, weight in zip(keys, item_weights):
            if key not in actual_json or key not in expected_json:
                continue

            if self._value_equal(expected_json[key], actual_json[key]):
                score += weight

        return self._clamp(score)

    @staticmethod
    def _effective_weights(
        required: list[str],
        weights: list[float] | None,
    ) -> list[float]:
        if weights is not None:
            return weights

        return [1.0 / len(required)] * len(required)

    @staticmethod
    def _value_equal(expected, actual) -> bool:
        return Evaluator._value_key(expected) == Evaluator._value_key(actual)

    @staticmethod
    def _value_key(value) -> str:
        if isinstance(value, dict):
            return json.dumps(value, sort_keys=True).strip().lower()

        if isinstance(value, (list, tuple)):
            return json.dumps(value).strip().lower()

        return str(value).strip().lower()

    @staticmethod
    def _clamp(score: float) -> float:
        return round(max(0.0, min(1.0, score)), 6)

    @staticmethod
    def _normalize(value: str) -> str:
        """
        Normalize output before comparison.
        """

        return value.strip().lower()