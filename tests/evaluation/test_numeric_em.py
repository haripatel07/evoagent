"""Tests for the ``numeric_em`` (GSM8K-style) scoring mode.

Covers answer extraction, formatting-noise stripping, numeric vs string
comparison, and the no-marker / unparseable fail-closed paths.
"""

from __future__ import annotations

from evoagent.agents.executor import AgentExecutionResult
from evoagent.benchmarks.task import BenchmarkTask, TaskScoring
from evoagent.evaluation.evaluator import Evaluator


def make_task(expected: str) -> BenchmarkTask:
    return BenchmarkTask(
        id="gsm8k_fixture",
        description="numeric exact match fixture",
        input="What is 2 + 2?",
        expected_output=expected,
        category="reasoning",
        difficulty=1,
        scoring=TaskScoring(mode="numeric_em"),
    )


def run(output: str, expected: str = "42") -> float:
    task = make_task(expected)
    result = AgentExecutionResult("agent", task.id, output, True)
    return Evaluator().evaluate(result, task).score


def test_correct_after_marker_scores_one():
    assert run("reasoning...\n#### 42") == 1.0


def test_last_marker_wins():
    assert run("#### 41\nbut wait\n#### 42") == 1.0


def test_commas_and_currency_stripped():
    assert run("#### $1,234", expected="1234") == 1.0
    assert run("#### 4,2") == 1.0  # commas stripped: "4,2" -> "42"


def test_whitespace_around_answer_stripped():
    assert run("####    42   ") == 1.0


def test_float_equivalence():
    assert run("#### 42.0", expected="42") == 1.0
    assert run("#### 0.5", expected="0.50") == 1.0


def test_wrong_number_scores_zero():
    assert run("#### 41") == 0.0


def test_missing_marker_scores_zero():
    assert run("The answer is 42 without a marker.") == 0.0


def test_empty_after_marker_scores_zero():
    assert run("reasoning...\n####") == 0.0
    assert run("reasoning...\n#### ") == 0.0


def test_unparseable_falls_back_to_string_equality():
    assert run("#### forty-two", expected="forty-two") == 1.0
    assert run("#### forty two", expected="forty-two") == 0.0


def test_failed_execution_scores_zero_even_with_correct_marker():
    task = make_task("42")
    result = AgentExecutionResult("agent", task.id, "#### 42", False, "err")
    assert Evaluator().evaluate(result, task).score == 0.0


def test_trailing_period_on_gold_not_required_in_prediction():
    # Golds are normalized at ingest; scorer compares raw expected_output.
    assert run("#### 42", expected="42.") == 1.0
