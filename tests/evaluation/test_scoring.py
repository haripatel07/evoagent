from evoagent.agents.executor import AgentExecutionResult
from evoagent.benchmarks.loader import load_benchmark
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evaluation.evaluator import Evaluator


def make_task(
    *,
    expected_output: str,
    scoring=None,
    category: str = "reasoning",
    difficulty: int = 1,
) -> BenchmarkTask:
    return BenchmarkTask(
        id="task_001",
        description="test",
        input="test input",
        expected_output=expected_output,
        category=category,
        difficulty=difficulty,
        scoring=scoring,
    )


def run_eval(task: BenchmarkTask, output: str, success: bool = True):
    evaluator = Evaluator()

    return evaluator.evaluate(
        execution_result=AgentExecutionResult(
            agent_id="agent_001",
            task_id=task.id,
            output=output,
            success=success,
        ),
        task=task,
    )


def test_exact_match_default_behavior_is_unchanged():
    task = make_task(expected_output="14")

    result = run_eval(task, "14")

    assert result.correct is True
    assert result.score == 1.0

    wrong = run_eval(task, "15")

    assert wrong.correct is False
    assert wrong.score == 0.0


def test_normalization_removes_case_and_whitespace():
    task = make_task(expected_output="10:00")

    assert run_eval(task, "  10:00 ").score == 1.0
    assert run_eval(task, "10:00").score == 1.0


def test_accepted_scoring_accepts_aliases():
    task = make_task(
        expected_output="syntaxerror",
        scoring={"mode": "accepted", "accepted": ["syntax error"]},
    )

    assert run_eval(task, "Syntax Error").correct is True
    assert run_eval(task, "syntax error").score == 1.0


def test_accepted_scoring_rejects_unknown_output():
    task = make_task(
        expected_output="TypeError",
        scoring={"mode": "accepted", "accepted": ["type error"]},
    )

    assert run_eval(task, "ValueError").score == 0.0


def test_contains_full_credit():
    task = make_task(
        expected_output="gentle sunset",
        scoring={
            "mode": "contains",
            "required": ["gentle", "sunset"],
            "weights": [0.5, 0.5],
        },
    )

    result = run_eval(task, "The gentle sunset was beautiful.")

    assert result.score == 1.0
    assert result.correct is True


def test_contains_partial_credit():
    task = make_task(
        expected_output="gentle sunset",
        scoring={
            "mode": "contains",
            "required": ["gentle", "sunset"],
            "weights": [0.5, 0.5],
        },
    )

    result = run_eval(task, "A gentle breeze.")

    assert result.score == 0.5


def test_contains_zero_credit():
    task = make_task(
        expected_output="map bright clock",
        scoring={
            "mode": "contains",
            "required": ["map", "bright", "clock"],
        },
    )

    assert run_eval(task, "nothing here").score == 0.0


def test_contains_custom_weights_apply():
    task = make_task(
        expected_output="x y z",
        scoring={
            "mode": "contains",
            "required": ["x", "y", "z"],
            "weights": [0.7, 0.2, 0.1],
        },
    )

    result = run_eval(task, "y and z only")

    assert result.score == 0.3


def test_json_keys_full_credit():
    task = make_task(
        expected_output='{"name": "ada", "role": "programmer"}',
        scoring={"mode": "json_keys", "required": ["name", "role"]},
    )

    result = run_eval(
        task,
        '{"role": "programmer", "name": "ada"}',
    )

    assert result.score == 1.0
    assert result.correct is True


def test_json_keys_partial_credit():
    task = make_task(
        expected_output='{"name": "ada", "role": "programmer"}',
        scoring={"mode": "json_keys", "required": ["name", "role"]},
    )

    result = run_eval(task, '{"name": "ada", "role": "tester"}')

    assert result.score == 0.5
    assert result.correct is False


def test_json_keys_invalid_json_scores_zero():
    task = make_task(
        expected_output='{"date": "2026-09-17"}',
        scoring={"mode": "json_keys", "required": ["date"]},
    )

    assert run_eval(task, "not json at all").score == 0.0


def test_json_keys_missing_all_keys_scores_zero():
    task = make_task(
        expected_output='{"host": "db-primary", "port": 5432}',
        scoring={"mode": "json_keys", "required": ["host", "port"]},
    )

    result = run_eval(task, '{"other": 1}')

    assert result.score == 0.0


def test_json_keys_numeric_value_comparison():
    task = make_task(
        expected_output='{"port": 5432}',
        scoring={"mode": "json_keys", "required": ["port"]},
    )

    assert run_eval(task, '{"port": 5432}').score == 1.0


def test_failed_execution_scores_zero():
    task = make_task(expected_output="anything")

    result = run_eval(task, "ignored", success=False)

    assert result.score == 0.0
    assert result.correct is False


def test_empty_or_whitespace_output_scores_zero():
    task = make_task(expected_output="14")

    empty = run_eval(task, "")

    assert empty.score == 0.0

    blank = run_eval(
        task,
        "\n\n  \t ",
    )

    assert blank.score == 0.0


def test_review1_benchmark_scoring_regression():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")

    evaluator = Evaluator()

    for task in tasks:
        correct = evaluator.evaluate(
            execution_result=AgentExecutionResult(
                agent_id="agent_001",
                task_id=task.id,
                output=task.expected_output,
                success=True,
            ),
            task=task,
        )

        assert correct.correct is True
        assert correct.score == 1.0

        wrong = evaluator.evaluate(
            execution_result=AgentExecutionResult(
                agent_id="agent_001",
                task_id=task.id,
                output="wrong answer",
                success=True,
            ),
            task=task,
        )

        assert wrong.score == 0.0