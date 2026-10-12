"""Tests for the IFEval / GSM8K benchmark schema and generated files.

Validates:
- The new ``ifeval`` and ``numeric_em`` scoring modes round-trip through
  the ``TaskScoring`` schema (including their validators).
- The generated YAML benchmarks (``benchmarks/ifeval_train.yaml``,
  ``benchmarks/ifeval_test.yaml``, ``benchmarks/gsm8k_150.yaml``) load
  cleanly, have the expected counts, and are deterministic on reload.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from evoagent.benchmarks.loader import load_benchmark, validate_benchmark
from evoagent.benchmarks.task import BenchmarkTask, TaskScoring

BENCHMARKS = Path("benchmarks")


def test_ifeval_mode_requires_constraints():
    with pytest.raises(ValidationError, match="constraints"):
        TaskScoring(mode="ifeval")


def test_ifeval_mode_rejects_empty_constraint_ids():
    with pytest.raises(ValidationError, match="non-empty 'id'"):
        TaskScoring(
            mode="ifeval",
            constraints=[{"id": "  ", "kwargs": {}}],
        )


def test_ifeval_mode_accepts_valid_constraints():
    scoring = TaskScoring(
        mode="ifeval",
        constraints=[{"id": "punctuation:no_comma", "kwargs": {}}],
    )
    assert scoring.mode == "ifeval"
    assert scoring.constraints[0]["id"] == "punctuation:no_comma"


def test_numeric_em_mode_round_trips():
    task = BenchmarkTask(
        id="t",
        description="d",
        input="i",
        expected_output="42",
        category="reasoning",
        difficulty=1,
        scoring=TaskScoring(mode="numeric_em"),
    )
    assert task.scoring.mode == "numeric_em"


def test_existing_modes_still_validate():
    # Regression guard: additive modes must not disturb the original four.
    for mode, kwargs in [
        ("exact", {}),
        ("accepted", {"accepted": ["alt"]}),
        ("contains", {"required": ["x"]}),
        ("json_keys", {"required": ["k"]}),
    ]:
        assert TaskScoring(mode=mode, **kwargs).mode == mode


# ---------------------------------------------------------------------------
# Generated benchmark files
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path,expected_count,split",
    [
        (BENCHMARKS / "ifeval_train.yaml", 400, "train"),
        (BENCHMARKS / "ifeval_test.yaml", 141, "test"),
    ],
)
def test_generated_ifeval_benchmarks_load(path, expected_count, split):
    tasks = load_benchmark(path)
    assert len(tasks) == expected_count
    validate_benchmark(tasks)
    assert all(t.scoring.mode == "ifeval" for t in tasks)
    assert all(split in t.tags for t in tasks)
    assert all(t.scoring.constraints for t in tasks)


def test_generated_gsm8k_benchmark_loads():
    tasks = load_benchmark(BENCHMARKS / "gsm8k_150.yaml")
    assert len(tasks) == 150
    validate_benchmark(tasks)
    assert all(t.scoring.mode == "numeric_em" for t in tasks)
    assert all("####" in t.input for t in tasks), (
        "every GSM8K prompt must instruct the #### answer convention"
    )


def test_ifeval_train_test_disjoint():
    train = {t.id for t in load_benchmark(BENCHMARKS / "ifeval_train.yaml")}
    test = {t.id for t in load_benchmark(BENCHMARKS / "ifeval_test.yaml")}
    assert train.isdisjoint(test)


def test_benchmarks_reload_deterministically():
    first = load_benchmark(BENCHMARKS / "ifeval_train.yaml")
    second = load_benchmark(BENCHMARKS / "ifeval_train.yaml")
    assert [t.id for t in first] == [t.id for t in second]
    assert [t.input for t in first] == [t.input for t in second]
    assert [
        t.scoring.constraints for t in first
    ] == [
        t.scoring.constraints for t in second
    ]


def test_gsm8k_expected_outputs_are_numeric():
    for task in load_benchmark(BENCHMARKS / "gsm8k_150.yaml"):
        float(task.expected_output.replace(",", ""))
