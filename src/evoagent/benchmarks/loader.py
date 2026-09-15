from pathlib import Path

import yaml

from evoagent.benchmarks.task import BenchmarkTask


def load_benchmark(path: str | Path) -> list[BenchmarkTask]:
    """
    Load benchmark tasks from a YAML file.

    Raises:
        FileNotFoundError: If the benchmark file does not exist.
        ValueError: If the file does not describe a task list, contains a
            duplicate task id, or any task fails schema validation.
    """

    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"Benchmark file not found: {path}")

    with path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    if not isinstance(data, dict) or "tasks" not in data:
        raise ValueError("Benchmark file must contain a 'tasks' field.")

    tasks = data["tasks"]

    if not isinstance(tasks, list):
        raise ValueError("'tasks' must be a list.")

    task_ids = [
        task["id"] if isinstance(task, dict) else task.id
        for task in tasks
    ]

    duplicates = {
        task_id
        for task_id in task_ids
        if task_ids.count(task_id) > 1
    }

    if duplicates:
        raise ValueError(
            "Duplicate task id(s) in benchmark: "
            + ", ".join(sorted(duplicates))
        )

    return [BenchmarkTask.model_validate(task) for task in tasks]


# Canonical benchmark files used by the project. The Review 1 benchmark is
# intentionally frozen: later phases are additive and never modify it.
REVIEW1_BENCHMARK_PATH = "benchmarks/review1_tasks.yaml"
SMOKE_BENCHMARK_PATH = "benchmarks/smoke_llm_tasks.yaml"
RESEARCH_BENCHMARK_PATH = "benchmarks/research_tasks.yaml"
CODE_AI_BENCHMARK_PATH = "benchmarks/code_ai_tasks.yaml"


def load_research_benchmark() -> list[BenchmarkTask]:
    """
    Load the Phase 7A realistic research benchmark with integrity checks.
    """

    tasks = load_benchmark(RESEARCH_BENCHMARK_PATH)

    validate_benchmark(tasks)

    return tasks


def load_code_ai_benchmark() -> list[BenchmarkTask]:
    """
    Load the Phase 7B Code/AI-Agent capability benchmark with integrity
    checks.

    These tasks are deliberately separate from the Phase 7A research
    benchmark: they exercise code-oriented capabilities (tracing, bug
    finding/fixing, algorithm selection, complexity analysis, test-case
    generation, constraint-aware design, verification) while remaining
    small, self-contained, and safely evaluable without executing code.
    """

    tasks = load_benchmark(CODE_AI_BENCHMARK_PATH)

    validate_benchmark(tasks)

    return tasks


def validate_benchmark(tasks: list[BenchmarkTask]) -> list[str]:
    """
    Validate structural integrity of a loaded benchmark.

    Checks task ids are unique and that every task has fields required by
    research use: a non-empty id and description, a category, a difficulty
    in [1, 5], and, when present, a self-consistent scoring contract.

    Returns:
        The sorted list of categories present (for reporting).

    Raises:
        ValueError: If any integrity rule is violated.
    """

    ids = [task.id for task in tasks]

    duplicates = {
        task_id for task_id in ids if ids.count(task_id) > 1
    }

    if duplicates:
        raise ValueError(
            "Benchmark integrity failure: duplicate task id(s) "
            + ", ".join(sorted(duplicates))
        )

    for task in tasks:
        if not task.id.strip() or not task.description.strip():
            raise ValueError(
                "Every task needs a non-empty id and description."
            )

        if not task.category.strip():
            raise ValueError(f"Task {task.id} has an empty category.")

        if not 1 <= task.difficulty <= 5:
            raise ValueError(
                f"Task {task.id} has difficulty outside [1, 5]."
            )

        if task.scoring is not None and task.scoring.mode == "accepted":
            if not task.scoring.accepted:
                raise ValueError(
                    f"Task {task.id} uses 'accepted' scoring without any "
                    "accepted aliases (expected_output alone is always "
                    "accepted; add aliases or drop the scoring block)."
                )

    return sorted({task.category for task in tasks})