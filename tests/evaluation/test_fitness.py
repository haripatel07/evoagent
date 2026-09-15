from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.evaluation.result import EvaluationResult


def create_result(score: float) -> EvaluationResult:
    return EvaluationResult(
        agent_id="agent_001",
        task_id="task_001",
        expected_output="correct",
        actual_output="correct" if score == 1.0 else "incorrect",
        correct=score == 1.0,
        score=score,
    )


def test_fitness_is_average_score():
    calculator = FitnessCalculator()

    results = [
        create_result(1.0),
        create_result(1.0),
        create_result(0.0),
        create_result(1.0),
    ]

    fitness = calculator.calculate(results)

    assert fitness == 0.75


def test_all_correct_results_have_perfect_fitness():
    calculator = FitnessCalculator()

    results = [
        create_result(1.0),
        create_result(1.0),
        create_result(1.0),
    ]

    assert calculator.calculate(results) == 1.0


def test_all_incorrect_results_have_zero_fitness():
    calculator = FitnessCalculator()

    results = [
        create_result(0.0),
        create_result(0.0),
        create_result(0.0),
    ]

    assert calculator.calculate(results) == 0.0


def test_empty_results_have_zero_fitness():
    calculator = FitnessCalculator()

    assert calculator.calculate([]) == 0.0