from collections.abc import Sequence

from evoagent.evaluation.result import EvaluationResult


class FitnessCalculator:
    """
    Calculates an overall fitness score for an agent.
    """

    def calculate(
        self,
        results: Sequence[EvaluationResult],
    ) -> float:
        """
        Calculate mean task score.

        Returns 0.0 when no evaluation results are available.
        """

        if not results:
            return 0.0

        total_score = sum(result.score for result in results)

        return total_score / len(results)