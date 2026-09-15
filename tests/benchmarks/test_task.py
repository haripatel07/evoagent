import pytest
from pydantic import ValidationError

from evoagent.benchmarks.task import BenchmarkTask


def test_valid_task():
    task = BenchmarkTask(
        id="coding_001",
        description="Test arithmetic.",
        input="What is 2 + 2?",
        expected_output="4",
        category="arithmetic",
        difficulty=1,
    )

    assert task.id == "coding_001"
    assert task.expected_output == "4"
    assert task.difficulty == 1


def test_empty_task_id_is_rejected():
    with pytest.raises(ValidationError):
        BenchmarkTask(
            id="",
            description="Test arithmetic.",
            input="What is 2 + 2?",
            expected_output="4",
            category="arithmetic",
            difficulty=1,
        )


def test_difficulty_must_be_between_one_and_five():
    with pytest.raises(ValidationError):
        BenchmarkTask(
            id="coding_001",
            description="Test arithmetic.",
            input="What is 2 + 2?",
            expected_output="4",
            category="arithmetic",
            difficulty=6,
        )


def test_task_is_immutable():
    task = BenchmarkTask(
        id="coding_001",
        description="Test arithmetic.",
        input="What is 2 + 2?",
        expected_output="4",
        category="arithmetic",
        difficulty=1,
    )

    with pytest.raises(ValidationError):
        task.id = "changed"