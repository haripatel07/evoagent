from pathlib import Path

import pytest
import yaml

from evoagent.benchmarks.loader import (
    RESEARCH_BENCHMARK_PATH,
    load_benchmark,
    load_research_benchmark,
    validate_benchmark,
)
from evoagent.benchmarks.task import (
    BenchmarkTask,
    TaskScoring,
)

CATEGORIES = {
    "instruction_following",
    "reasoning",
    "structured_output",
    "verification",
    "planning",
    "code_reasoning",
}


def test_research_benchmark_has_18_tasks():
    tasks = load_research_benchmark()

    assert len(tasks) == 18


def test_research_benchmark_covers_all_categories_with_three_each():
    tasks = load_research_benchmark()

    counts: dict[str, int] = {}

    for task in tasks:
        counts[task.category] = counts.get(task.category, 0) + 1

    assert set(counts) == CATEGORIES
    assert all(count == 3 for count in counts.values())


def test_research_benchmark_difficulty_is_mixed():
    tasks = load_research_benchmark()

    difficulties = {task.difficulty for task in tasks}

    assert difficulties == {1, 2, 3}


def test_research_benchmark_task_ids_are_unique():
    tasks = load_research_benchmark()

    ids = [task.id for task in tasks]

    assert len(ids) == len(set(ids))


def test_research_benchmark_scoring_modes_are_declared():
    tasks = load_research_benchmark()

    modes = [task.scoring.mode if task.scoring else "exact" for task in tasks]

    assert modes.count("accepted") == 12
    assert modes.count("contains") == 3
    assert modes.count("json_keys") == 3


def test_research_benchmark_spot_check_expected_outputs():
    tasks = load_research_benchmark()

    by_id = {task.id: task for task in tasks}

    assert by_id["reas_002"].expected_output == "12"
    assert by_id["reas_003"].expected_output == "20"
    assert by_id["code_003"].expected_output == "[0, 1, 4]"
    assert by_id["ver_001"].expected_output == "TypeError"


def test_existing_benchmarks_still_load_with_new_schema():
    review1 = load_benchmark("benchmarks/review1_tasks.yaml")
    smoke = load_benchmark("benchmarks/smoke_llm_tasks.yaml")

    assert len(review1) == 5
    assert len(smoke) == 2
    assert all(task.scoring is None for task in review1)
    assert all(task.scoring is None for task in smoke)


def test_duplicate_task_ids_are_rejected(tmp_path: Path):
    path = tmp_path / "duplicates.yaml"

    path.write_text(
        yaml.safe_dump(
            {
                "tasks": [
                    {
                        "id": "dup_001",
                        "description": "a",
                        "input": "a",
                        "expected_output": "a",
                        "category": "code_reasoning",
                        "difficulty": 1,
                    },
                    {
                        "id": "dup_001",
                        "description": "b",
                        "input": "b",
                        "expected_output": "b",
                        "category": "reasoning",
                        "difficulty": 1,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Duplicate task id"):
        load_benchmark(path)


def test_validate_benchmark_rejects_duplicates():
    task = BenchmarkTask(
        id="dup_001",
        description="a",
        input="a",
        expected_output="a",
        category="reasoning",
        difficulty=1,
    )

    with pytest.raises(ValueError, match="integrity"):
        validate_benchmark([task, task])


def test_benchmark_integrity_returns_categories():
    tasks = load_benchmark(RESEARCH_BENCHMARK_PATH)

    categories = validate_benchmark(tasks)

    assert set(categories) == CATEGORIES