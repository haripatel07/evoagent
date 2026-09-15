import pytest
from pydantic import ValidationError

from evoagent.benchmarks.task import (
    BenchmarkTask,
    TaskScoring,
)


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


def test_task_defaults_to_exact_scoring():
    task = BenchmarkTask(
        id="coding_001",
        description="Test arithmetic.",
        input="What is 2 + 2?",
        expected_output="4",
        category="arithmetic",
        difficulty=1,
    )

    assert task.scoring is None


def test_task_accepts_scoring_contract():
    task = BenchmarkTask(
        id="instr_002",
        description="Include words.",
        input="Write a sentence with two words.",
        expected_output="gentle sunset",
        category="instruction_following",
        difficulty=2,
        scoring={
            "mode": "contains",
            "required": ["gentle", "sunset"],
            "weights": [0.5, 0.5],
        },
    )

    assert task.scoring.mode == "contains"
    assert task.scoring.required == ["gentle", "sunset"]


def test_contains_scoring_requires_required_items():
    with pytest.raises(ValidationError):
        TaskScoring(
            mode="contains",
            required=[],
        )


def test_json_keys_scoring_requires_required_items():
    with pytest.raises(ValidationError):
        TaskScoring(
            mode="json_keys",
            required=[],
        )


def test_scoring_weights_length_must_match_required():
    with pytest.raises(ValidationError):
        TaskScoring(
            mode="contains",
            required=["a", "b"],
            weights=[0.5],
        )


def test_scoring_negative_weights_rejected():
    with pytest.raises(ValidationError):
        TaskScoring(
            mode="contains",
            required=["a", "b"],
            weights=[-0.1, 1.1],
        )


def test_scoring_empty_required_item_rejected():
    with pytest.raises(ValidationError):
        TaskScoring(
            mode="contains",
            required=["map", "  "],
        )


def test_scoring_empty_accepted_alias_rejected():
    with pytest.raises(ValidationError):
        TaskScoring(
            mode="accepted",
            accepted=["yellow", ""],
        )


def test_json_keys_task_requires_json_expected_output():
    with pytest.raises(ValidationError):
        BenchmarkTask(
            id="struct_001",
            description="Return JSON.",
            input="Return a JSON object.",
            expected_output="not-json",
            category="structured_output",
            difficulty=1,
            scoring={
                "mode": "json_keys",
                "required": ["name"],
            },
        )