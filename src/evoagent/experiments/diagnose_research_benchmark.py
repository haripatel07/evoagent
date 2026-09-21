"""
Phase 8A — Research Benchmark Saturation Diagnostic.

Evaluates a small set of diverse candidate genomes against the
Phase 7A research benchmark to understand baseline capability
coverage before committing to expensive real-LLM experiments.

This is a single-pass diagnostic — no evolutionary improvement
is claimed or performed. It measures how well a fixed set of
strategies saturates the benchmark and reports per-task,
per-category, and aggregate diagnostics.

Usage:

    python -m evoagent.experiments.diagnose_research_benchmark

All candidate configurations use valid AgentGenome enum values
and temperature in [0.0, 2.0]. The default execution profile
disables caching and retries so every provider call is visible.
"""

import json
from pathlib import Path
from typing import Any

from evoagent.agents.executor import AgentExecutor
from evoagent.agents.genome import (
    AgentGenome,
    PlanningStrategy,
    ReasoningStrategy,
    VerificationStrategy,
)
from evoagent.agents.mock_executor import MockExecutor
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.benchmarks.loader import (
    load_benchmark,
    RESEARCH_BENCHMARK_PATH,
)
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.evaluation.result import EvaluationResult

DIAGNOSTIC_RESULT_PATH = "results/diagnostic_result.json"
DEFAULT_SEED = 42
CANDIDATE_TEMPERATURES: dict[str, float] = {
    "conservative": 0.0,
    "structured": 0.5,
    "mixed": 1.0,
}

CANDIDATE_CONFIGS: dict[str, dict[str, Any]] = {
    "conservative": {
        "model": "diagnostic-model",
        "system_prompt": "You are a careful analyst.",
        "planning_strategy": PlanningStrategy.DIRECT,
        "reasoning_strategy": ReasoningStrategy.CONCISE,
        "verification_strategy": VerificationStrategy.NONE,
        "temperature": CANDIDATE_TEMPERATURES["conservative"],
    },
    "structured": {
        "model": "diagnostic-model",
        "system_prompt": "You are a methodical analyst.",
        "planning_strategy": PlanningStrategy.PLAN_FIRST,
        "reasoning_strategy": ReasoningStrategy.STRUCTURED,
        "verification_strategy": VerificationStrategy.SELF_CHECK,
        "temperature": CANDIDATE_TEMPERATURES["structured"],
    },
    "mixed": {
        "model": "diagnostic-model",
        "system_prompt": "You are a balanced analyst.",
        "planning_strategy": PlanningStrategy.PLAN_FIRST,
        "reasoning_strategy": ReasoningStrategy.CONCISE,
        "verification_strategy": VerificationStrategy.SELF_CHECK,
        "temperature": CANDIDATE_TEMPERATURES["mixed"],
    },
}


def build_candidate_genomes() -> dict[str, AgentGenome]:
    """
    Build the three diagnostic candidate genomes.

    Configurations are deliberately diverse across planning,
    reasoning, verification, and temperature to surface any
    benchmark task that no candidate can solve.
    """

    return {
        name: AgentGenome(**config)
        for name, config in CANDIDATE_CONFIGS.items()
    }


def _evaluate_candidate(
    executor: AgentExecutor,
    genome: AgentGenome,
    tasks: list[BenchmarkTask],
    evaluator: Evaluator,
) -> tuple[list[EvaluationResult], list[dict[str, Any]]]:
    """
    Run a single candidate genome against every task.

    Returns evaluation results and a list of error dicts
    captured from failed executions.
    """

    results: list[EvaluationResult] = []
    errors: list[dict[str, Any]] = []

    for task in tasks:
        execution = executor.execute(
            agent_id=genome.model,
            genome=genome,
            task=task,
        )

        results.append(
            evaluator.evaluate(
                execution_result=execution,
                task=task,
            )
        )

        if execution.error:
            errors.append(
                {
                    "candidate": genome.model,
                    "task_id": task.id,
                    "error": execution.error,
                    "success": execution.success,
                }
            )

    return results, errors


def run_diagnostic(
    *,
    executor: AgentExecutor | None = None,
    tasks: list[BenchmarkTask] | None = None,
    benchmark_path: str = RESEARCH_BENCHMARK_PATH,
    seed: int = DEFAULT_SEED,
) -> dict:
    """
    Run a single-pass diagnostic of the Phase 7A research benchmark.

    Evaluates three diverse candidate genomes, one pass each,
    and returns a diagnostic report with per-task scores, aggregate
    fitness, saturation metrics, category performance, execution
    statistics, and error/incompletion status.

    Args:
        executor: Agent executor to use. Defaults to MockExecutor
            for offline/safe diagnostics. An LLMExecutor backed by
            a real provider can be injected for live diagnostics.
        tasks: Benchmark tasks to evaluate. Defaults to loading
            the research benchmark.
        benchmark_path: Path to the benchmark YAML file (recorded
            in metadata for traceability).
        seed: Random seed for reproducibility metadata.

    Returns:
        A diagnostic report dict with all required reporting keys.
    """

    if tasks is None:
        tasks = load_benchmark(benchmark_path)

    if executor is None:
        executor = MockExecutor()

    evaluator = Evaluator()
    fitness_calculator = FitnessCalculator()
    candidates = build_candidate_genomes()

    per_task_scores: dict[str, dict[str, float]] = {}
    all_results: dict[str, list[EvaluationResult]] = {}
    all_errors: list[dict[str, Any]] = []
    incomplete = False

    for candidate_name, genome in candidates.items():
        candidate_results, candidate_errors = _evaluate_candidate(
            executor, genome, tasks, evaluator
        )
        all_results[candidate_name] = candidate_results
        all_errors.extend(candidate_errors)

        for task in tasks:
            task_id = task.id
            if task_id not in per_task_scores:
                per_task_scores[task_id] = {}

            result = next(
                r for r in candidate_results if r.task_id == task_id
            )
            per_task_scores[task_id][candidate_name] = result.score

            if not result.correct:
                incomplete = True

    aggregate_fitness: dict[str, float] = {}
    for candidate_name, results in all_results.items():
        aggregate_fitness[candidate_name] = fitness_calculator.calculate(
            results
        )

    perfect_tasks: list[str] = [
        task_id
        for task_id, scores in per_task_scores.items()
        if all(score == 1.0 for score in scores.values())
    ]

    saturation: dict[str, float] = {
        task_id: sum(1 for s in scores.values() if s == 1.0) / len(scores)
        for task_id, scores in per_task_scores.items()
    }

    per_category: dict[str, list[float]] = {}
    categories: dict[str, str] = {}
    for task in tasks:
        categories[task.id] = task.category

    for task_id, candidate_scores in per_task_scores.items():
        category = categories.get(task_id, "unknown")
        if category not in per_category:
            per_category[category] = {}
        for candidate_name, score in candidate_scores.items():
            if candidate_name not in per_category[category]:
                per_category[category][candidate_name] = []
            per_category[category][candidate_name].append(score)

    per_category_mean: dict[str, dict[str, float]] = {}
    for category, candidate_scores in per_category.items():
        per_category_mean[category] = {
            candidate: sum(scores) / len(scores)
            for candidate, scores in candidate_scores.items()
        }

    total_evaluations = sum(
        len(results) for results in all_results.values()
    )

    if isinstance(executor, LLMExecutor):
        stats = executor.execution_stats()
        provider_call_count = stats.get(
            "successful_calls", 0
        ) + stats.get("failed_calls", 0)
        cache_hits = stats.get("cache_hits", 0)
        cache_misses = stats.get("cache_misses", 0)
        budget_used = stats.get("budget_used_calls")
        budget_max = stats.get("budget_max_calls")
        budget_remaining = stats.get("budget_remaining")
        budget_exhausted = stats.get("budget_exhausted")
    else:
        stats = {}
        provider_call_count = 0
        cache_hits = 0
        cache_misses = 0
        budget_used = None
        budget_max = None
        budget_remaining = None
        budget_exhausted = False

    return {
        "per_task_scores": per_task_scores,
        "aggregate_fitness": aggregate_fitness,
        "perfect_tasks": perfect_tasks,
        "saturation": saturation,
        "per_category": per_category_mean,
        "config_metadata": {
            "seed": seed,
            "benchmark_path": benchmark_path,
            "task_count": len(tasks),
            "candidate_count": len(candidates),
            "candidates": {
                name: genome.model_dump()
                for name, genome in candidates.items()
            },
        },
        "execution_stats": stats,
        "task_count": len(tasks),
        "cache_stats": {
            "cache_hits": cache_hits,
            "cache_misses": cache_misses,
            "cache_enabled": isinstance(executor, LLMExecutor)
            and executor.execution.use_cache,
        },
        "budget_usage": {
            "budget_used_calls": budget_used,
            "budget_max_calls": budget_max,
            "budget_remaining": budget_remaining,
            "budget_exhausted": budget_exhausted,
        },
        "errors": all_errors,
        "incomplete": incomplete,
        "total_evaluations": total_evaluations,
        "provider_call_count": provider_call_count,
    }


def main() -> None:
    """
    Run the diagnostic and write results to the default path.
    """

    result = run_diagnostic()

    path = Path(DIAGNOSTIC_RESULT_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as file:
        json.dump(result, file, indent=2)

    print(
        f"Diagnostic complete: "
        f"{result['total_evaluations']} evaluations, "
        f"{result['provider_call_count']} provider calls, "
        f"incomplete={result['incomplete']}"
    )
    print(f"Results saved to {DIAGNOSTIC_RESULT_PATH}")


if __name__ == "__main__":
    main()
