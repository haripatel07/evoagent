from pathlib import Path

import pytest

from evoagent.benchmarks.loader import load_benchmark


BENCHMARK_PATH = Path("benchmarks/review1_tasks.yaml")


def test_load_review1_benchmark():
    tasks = load_benchmark(BENCHMARK_PATH)

    assert len(tasks) == 5
    assert tasks[0].id == "coding_001"
    assert tasks[-1].id == "coding_005"


def test_loaded_tasks_are_benchmark_tasks():
    tasks = load_benchmark(BENCHMARK_PATH)

    assert all(task.category for task in tasks)
    assert all(1 <= task.difficulty <= 5 for task in tasks)


def test_missing_benchmark_raises_error():
    with pytest.raises(FileNotFoundError):
        load_benchmark("benchmarks/does_not_exist.yaml")