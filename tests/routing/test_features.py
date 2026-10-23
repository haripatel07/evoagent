"""Prompt feature extraction tests (ConfigRouter).

Features must be deterministic, computed from instruction text only, and
aligned exactly with ``feature_names()`` / ``feature_vector()`` order.
"""

from __future__ import annotations

from evoagent.benchmarks.task import BenchmarkTask, TaskScoring
from evoagent.routing.features import (
    PromptFeatures,
    extract_features,
    feature_names,
    feature_vector,
)


def _task(
    text: str,
    constraints: list[dict] | None = None,
    expected_output: str = "reference",
) -> BenchmarkTask:
    scoring = TaskScoring(mode="ifeval", constraints=constraints) if constraints else None
    return BenchmarkTask(
        id="t1",
        description="test task",
        input=text,
        expected_output=expected_output,
        category="test",
        difficulty=3,
        scoring=scoring,
    )


def test_feature_names_match_prompt_features_fields() -> None:
    names = feature_names()
    assert len(names) == len(set(names)), "feature names must be unique"
    assert set(names) == set(PromptFeatures.__dataclass_fields__.keys())


def test_feature_vector_order_matches_feature_names() -> None:
    task = _task("Write at least 5 words about 3 cats.")
    feats = extract_features(task)
    vector = feature_vector(feats)
    assert len(vector) == len(feature_names())
    assert vector[0] == float(feats.word_count)


def test_extraction_is_deterministic() -> None:
    task = _task("Summarize the text in exactly two sentences.")
    assert extract_features(task) == extract_features(task)


def test_features_use_input_only_not_expected_output() -> None:
    text = "List 4 items, all uppercase."
    a = extract_features(_task(text, expected_output="alpha"))
    b = extract_features(_task(text, expected_output="an entirely different reference"))
    assert a == b


def test_word_and_char_counts() -> None:
    task = _task("one two three four")
    feats = extract_features(task)
    assert feats.word_count == 4
    assert feats.char_count == len("one two three four")


def test_numeric_token_detection() -> None:
    task = _task("Add 12 and 7, then multiply by 3. 12 is repeated.")
    feats = extract_features(task)
    assert feats.numeric_token_count == 4
    assert feats.distinct_operand_count == 3


def test_operator_detection() -> None:
    feats = extract_features(_task("Compute 5 + 3 - 1 * 2 / 4 = ?"))
    assert feats.plus_count == 1
    assert feats.minus_count >= 1
    assert feats.multiply_count == 1
    assert feats.divide_count == 1


def test_constraint_family_keyword_detection() -> None:
    feats = extract_features(
        _task("Write it in uppercase and include the keyword apple.")
    )
    assert feats.has_case == 1
    assert feats.has_keywords == 1
    assert feats.constraint_family_change_case >= 1
    assert feats.constraint_family_keywords >= 1
    assert feats.total_constraints >= 2


def test_no_constraint_keywords_yields_zero_flags() -> None:
    feats = extract_features(_task("Tell me about the weather"))
    # No family keyword should fire for a neutral prompt.
    for flag in (
        "has_keywords",
        "has_format",
        "has_length",
        "has_case",
        "has_startend",
        "has_punctuation",
        "has_combination",
        "has_detectable_content",
        "has_language",
    ):
        assert getattr(feats, flag) == 0


def test_length_family_detected() -> None:
    feats = extract_features(_task("Your answer must be no more than 50 words."))
    assert feats.has_length == 1
    assert feats.constraint_family_length_constraints >= 1


def test_is_frozen_dataclass() -> None:
    feats = extract_features(_task("hello world"))
    try:
        feats.word_count = 999  # type: ignore[misc]
    except Exception:
        return
    raise AssertionError("PromptFeatures should be frozen")
