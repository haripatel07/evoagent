import statistics

import pytest

from evoagent.benchmarks.loader import load_research_benchmark
from evoagent.evaluation.result import EvaluationResult
from evoagent.evolution.result import IndividualEvaluation
from evoagent.experiments.research_metrics import (
    aggregate_per_category,
    compute_improvement_metrics,
    overall_mean,
    summarize_runs,
)


def eval_result(task, score, agent_id="agent_001"):
    return EvaluationResult(
        agent_id=agent_id,
        task_id=task.id,
        expected_output=task.expected_output,
        actual_output="candidate output",
        correct=score == 1.0,
        score=score,
    )


def research_tasks():
    return load_research_benchmark()


def test_aggregate_per_category_returns_expected_stats():
    tasks = research_tasks()

    individual = IndividualEvaluation(
        individual_id="agent_001",
        task_results=[
            eval_result(task, 0.5)
            for task in tasks
        ],
    )

    result = aggregate_per_category(tasks, [individual])

    assert set(result) == {
        "instruction_following",
        "reasoning",
        "structured_output",
        "verification",
        "planning",
        "code_reasoning",
    }

    for category, stats in result.items():
        assert stats["task_count"] == 3
        assert stats["mean_score"] == pytest.approx(0.5)


def test_aggregate_per_category_is_deterministic():
    tasks = research_tasks()

    individual = IndividualEvaluation(
        individual_id="agent_001",
        task_results=[
            eval_result(task, 0.5)
            for task in tasks
        ],
    )

    first = aggregate_per_category(tasks, [individual])
    second = aggregate_per_category(tasks, [individual])

    assert first == second


def test_aggregate_per_category_combines_multiple_individuals():
    tasks = research_tasks()

    individuals = [
        IndividualEvaluation(
            individual_id=f"agent_{index:03d}",
            task_results=[
                eval_result(task, score)
                for task in tasks
            ],
        )
        for index, score in enumerate([0.0, 1.0])
    ]

    result = aggregate_per_category(tasks, individuals)

    for category, stats in result.items():
        assert stats["task_count"] == 3
        assert stats["mean_score"] == pytest.approx(0.5)


def test_aggregate_per_category_accepts_single_individual():
    tasks = research_tasks()

    individual = IndividualEvaluation(
        individual_id="agent_001",
        task_results=[
            eval_result(task, 1.0)
            for task in tasks
        ],
    )

    for category, stats in aggregate_per_category(
        tasks,
        individual,
    ).items():
        assert stats["task_count"] == 3
        assert stats["mean_score"] == pytest.approx(1.0)


def test_aggregate_per_category_rejects_unknown_task():
    tasks = research_tasks()

    individual = IndividualEvaluation(
        individual_id="agent_001",
        task_results=[
            EvaluationResult(
                agent_id="agent_001",
                task_id="does_not_exist",
                expected_output="x",
                actual_output="x",
                correct=False,
                score=0.0,
            )
        ],
    )

    with pytest.raises(ValueError):
        aggregate_per_category(tasks, [individual])


def test_aggregate_per_category_rejects_empty_category():
    tasks = research_tasks()

    individual = IndividualEvaluation(
        individual_id="agent_001",
        task_results=[eval_result(tasks[0], 1.0)],
    )

    with pytest.raises(ValueError):
        aggregate_per_category(tasks, [individual])


def test_overall_mean_across_individuals():
    tasks = research_tasks()

    individuals = [
        IndividualEvaluation(
            individual_id=f"agent_{index:03d}",
            task_results=[
                eval_result(task, score)
                for task in tasks
            ],
        )
        for index, score in enumerate([0.0, 1.0])
    ]

    assert overall_mean(tasks, individuals) == pytest.approx(0.5)


def test_overall_mean_rejects_unknown_task():
    tasks = research_tasks()

    individual = IndividualEvaluation(
        individual_id="agent_001",
        task_results=[
            EvaluationResult(
                agent_id="agent_001",
                task_id="nope",
                expected_output="x",
                actual_output="x",
                correct=False,
                score=0.0,
            )
        ],
    )

    with pytest.raises(ValueError):
        overall_mean(tasks, [individual])


def test_compute_improvement_metrics_positive():
    result = compute_improvement_metrics(0.5, 0.8)

    assert result["absolute_improvement"] == pytest.approx(0.3)
    assert result["relative_improvement"] == pytest.approx(0.6)


def test_compute_improvement_metrics_negative_change():
    result = compute_improvement_metrics(0.8, 0.5)

    assert result["absolute_improvement"] == pytest.approx(-0.3)
    assert result["relative_improvement"] == pytest.approx(-0.375)


def test_compute_improvement_metrics_initial_zero_relative_is_none():
    result = compute_improvement_metrics(0.0, 0.7)

    assert result["absolute_improvement"] == pytest.approx(0.7)
    assert result["relative_improvement"] is None


def test_compute_improvement_metrics_flat():
    result = compute_improvement_metrics(0.4, 0.4)

    assert result["absolute_improvement"] == pytest.approx(0.0)
    assert result["relative_improvement"] == pytest.approx(0.0)


def test_summarize_runs_mean_and_stdev_use_stdlib():
    values = [0.8, 0.9, 0.85]

    result = summarize_runs(values)

    assert result["count"] == 3
    assert result["mean"] == statistics.mean(values)
    assert result["stdev"] == statistics.stdev(values)


def test_summarize_runs_single_run_stdev_is_zero():
    result = summarize_runs([0.7])

    assert result["count"] == 1
    assert result["mean"] == pytest.approx(0.7)
    assert result["stdev"] == 0.0


def test_summarize_runs_empty_raises():
    with pytest.raises(ValueError):
        summarize_runs([])