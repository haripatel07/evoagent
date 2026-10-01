"""
Robustness evaluation (A7 / D5).

For a configuration g, run k re-evaluations and compute:

    R(g) = max(0, 1 - 2 * SD(f_1 ... f_k))

Also reports raw fitness values, mean, standard deviation, robustness_R,
and per-task consistency (fraction of tasks whose correct flag is
identical across all repeats).

k=3 is the planned minimum.

Limitations (documented, never hidden):
- measures stability under provider nondeterminism
- not adversarial robustness
- coarse with k=3
- descriptive only (no significance claims)
- single-model limitation

Uses existing evaluator/FitnessCalculator. Never fabricates results.
"""

import statistics

from evoagent.agents.executor import AgentExecutor
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.agents.genome import AgentGenome

ROBUSTNESS_K_MIN = 3


def compute_robustness(fitness_values: list[float]) -> float:
    """
    Compute R = max(0, 1 - 2 * sample_stdev(fitness_values)).

    Returns 1.0 when k < 2 (stdev undefined / zero variance).
    """
    if not fitness_values:
        return 1.0
    if len(fitness_values) < 2:
        return 1.0

    stdev = statistics.stdev(fitness_values)
    return max(0.0, 1.0 - 2.0 * stdev)


def evaluate_robustness(
    genome: AgentGenome,
    tasks: list[BenchmarkTask],
    *,
    executor: AgentExecutor | None = None,
    k: int = ROBUSTNESS_K_MIN,
    agent_id: str = "robustness_probe",
) -> dict:
    """
    Re-evaluate one genome k times and compute robustness metrics.

    Args:
        genome: Genome to re-evaluate.
        tasks: Benchmark tasks.
        executor: Executor (defaults to MockExecutor for safe tests).
        k: Number of re-evaluations (minimum 3 planned).
        agent_id: Agent id used during execution.

    Returns:
        Dict with raw_fitness, mean, stdev, robustness_R,
        per_task_consistency, k, and limitations note.
    """
    if k < 1:
        raise ValueError("k must be at least 1.")

    if executor is None:
        executor = MockExecutor()

    evaluator = Evaluator()
    fitness_calculator = FitnessCalculator()

    raw_fitness: list[float] = []
    # task_id -> list of correct flags across repeats
    task_correct_history: dict[str, list[bool]] = {
        task.id: [] for task in tasks
    }
    # task_id -> list of per-task scores across repeats (recorded so a
    # caller can persist per-task fitness without re-running any call)
    task_score_history: dict[str, list[float]] = {
        task.id: [] for task in tasks
    }

    for _ in range(k):
        evaluation_results = []
        for task in tasks:
            execution = executor.execute(
                agent_id=agent_id,
                genome=genome,
                task=task,
            )
            evaluation = evaluator.evaluate(
                execution_result=execution,
                task=task,
            )
            evaluation_results.append(evaluation)
            task_correct_history[task.id].append(evaluation.correct)
            task_score_history[task.id].append(evaluation.score)

        fitness = fitness_calculator.calculate(evaluation_results)
        raw_fitness.append(fitness)

    mean_fitness = statistics.mean(raw_fitness)
    stdev_fitness = (
        statistics.stdev(raw_fitness) if len(raw_fitness) >= 2 else 0.0
    )
    robustness_r = compute_robustness(raw_fitness)

    consistent_tasks = 0
    for task_id, flags in task_correct_history.items():
        if flags and len(set(flags)) == 1:
            consistent_tasks += 1

    per_task_consistency = (
        consistent_tasks / len(tasks) if tasks else 0.0
    )

    return {
        "raw_fitness": raw_fitness,
        "mean": mean_fitness,
        "stdev": stdev_fitness,
        "robustness_R": robustness_r,
        "per_task_consistency": per_task_consistency,
        "per_task_scores": task_score_history,
        "per_task_correct": task_correct_history,
        "k": k,
        "limitations": [
            "Measures stability under provider nondeterminism, not "
            "adversarial robustness.",
            f"Coarse with k={k} (planned minimum k=3).",
            "Descriptive only; no significance tests.",
            "Single-model limitation.",
        ],
    }
