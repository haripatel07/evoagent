"""
Pure, deterministic research metrics for Phase 8 experiments.

These functions compute per-category aggregation, improvement, and
repeated-run summaries from already-collected evaluation data or fitness
scores. They perform no I/O and make no statistical-inference claims: no
significance tests, no distributions, no scipy/numpy/pandas. The Python
standard library ``statistics`` module is the only numerical tool, so
identical inputs always produce identical outputs.
"""

import statistics

from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evolution.result import IndividualEvaluation


def _as_list(
    individual_results: IndividualEvaluation | list[IndividualEvaluation],
) -> list[IndividualEvaluation]:
    """
    Normalize a single evaluation or a list into a list.
    """
    if isinstance(individual_results, IndividualEvaluation):
        return [individual_results]

    return list(individual_results)


def aggregate_per_category(
    tasks: list[BenchmarkTask],
    individual_results: IndividualEvaluation | list[IndividualEvaluation],
) -> dict[str, dict]:
    """
    Aggregate evaluation results into per-category statistics.

    For every category present in the tasks this returns the number of tasks
    in that category and the mean score achieved by the provided
    individual(s) across every (individual, task) result in that category.

    Raises:
        ValueError: If an evaluation result references a task id that is not
            in ``tasks`` or if a category has no recorded results.
    """

    evaluations = _as_list(individual_results)

    task_by_id = {
        task.id: task
        for task in tasks
    }

    counts: dict[str, int] = {}
    scores: dict[str, list[float]] = {}

    for task in tasks:
        counts[task.category] = counts.get(task.category, 0) + 1
        scores.setdefault(task.category, [])

    for individual in evaluations:
        for result in individual.task_results:
            task = task_by_id.get(result.task_id)

            if task is None:
                raise ValueError(
                    f"Unknown task id {result.task_id!r} not in benchmark."
                )

            scores[task.category].append(result.score)

    aggregated = {}

    for category in sorted(scores):
        if not scores[category]:
            raise ValueError(
                f"No evaluation results recorded for category {category!r}."
            )

        aggregated[category] = {
            "task_count": counts[category],
            "mean_score": statistics.mean(scores[category]),
        }

    return aggregated


def overall_mean(
    tasks: list[BenchmarkTask],
    individual_results: IndividualEvaluation | list[IndividualEvaluation],
) -> float:
    """
    Mean score across all (individual, task) evaluation results.

    Used to summarize a whole group (baseline, initial population, evolved
    population) into a single comparison value.

    Raises:
        ValueError: If an evaluation result references an unknown task id or
            if no results are recorded.
    """

    evaluations = _as_list(individual_results)

    task_ids = {
        task.id
        for task in tasks
    }

    scores: list[float] = []

    for individual in evaluations:
        for result in individual.task_results:
            if result.task_id not in task_ids:
                raise ValueError(
                    f"Unknown task id {result.task_id!r} not in benchmark."
                )

            scores.append(result.score)

    if not scores:
        raise ValueError("No evaluation results recorded.")

    return statistics.mean(scores)


def compute_improvement_metrics(
    initial: float,
    final: float,
) -> dict:
    """
    Compute improvement of ``final`` relative to ``initial``.

    Returns absolute and relative improvement. Relative improvement is
    ``None`` when the initial score is 0 (division is undefined), which
    allows callers to report the value as "not applicable" instead of
    inventing an infinite or fabricated percentage.
    """

    absolute = final - initial

    if initial != 0:
        relative = (final - initial) / initial
    else:
        relative = None

    return {
        "initial": initial,
        "final": final,
        "absolute_improvement": absolute,
        "relative_improvement": relative,
    }


def summarize_runs(
    runs: list[float] | tuple[float, ...],
) -> dict:
    """
    Summarize a collection of repeated-run values.

    Returns the count, mean, and sample standard deviation computed with the
    Python standard library ``statistics`` module. A single run reports a
    standard deviation of 0.0 because a sample standard deviation is
    undefined for one observation.

    Raises:
        ValueError: If ``runs`` is empty.
    """

    values = list(runs)

    if not values:
        raise ValueError("summarize_runs requires at least one value.")

    if len(values) == 1:
        stdev = 0.0
    else:
        stdev = statistics.stdev(values)

    return {
        "count": len(values),
        "mean": statistics.mean(values),
        "stdev": stdev,
    }