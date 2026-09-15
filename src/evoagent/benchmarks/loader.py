from pathlib import Path

import yaml

from evoagent.benchmarks.task import BenchmarkTask


def load_benchmark(path: str | Path) -> list[BenchmarkTask]:
    """
    Load benchmark tasks from a YAML file.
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

    return [BenchmarkTask.model_validate(task) for task in tasks]