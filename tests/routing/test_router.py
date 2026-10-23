"""ConfigRouter training, routing, persistence, and fallback tests."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from evoagent.benchmarks.task import BenchmarkTask
from evoagent.routing.features import extract_features, feature_names, feature_vector
from evoagent.routing.pool import ConfigScore
from evoagent.routing.router import ConfigRouter, build_training_data


def _task(task_id: str, text: str) -> BenchmarkTask:
    return BenchmarkTask(
        id=task_id,
        description="router test task",
        input=text,
        expected_output="reference",
        category="test",
        difficulty=3,
    )


def _synthetic_dataset(n: int = 80, seed: int = 0):
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, len(feature_names())))
    y = rng.integers(0, 3, size=n)
    return X, y


def test_train_without_feature_names_argument() -> None:
    # Regression: the parameter must not shadow the imported default.
    X, y = _synthetic_dataset()
    router = ConfigRouter.train(X, y, class_names=["a", "b", "c"])
    assert len(router.feature_names) == len(feature_names())


def test_route_returns_known_class_and_confidence() -> None:
    X, y = _synthetic_dataset(seed=1)
    router = ConfigRouter.train(X, y, class_names=["a", "b", "c"], fallback_config_id="a")
    decision = router.route(extract_features(_task("t", "Count 3 words in uppercase.")))
    assert decision.config_id in ("a", "b", "c")
    assert 0.0 <= decision.confidence <= 1.0
    assert len(decision.feature_vector) == len(feature_names())


def test_route_task_and_route_text_agree() -> None:
    X, y = _synthetic_dataset(seed=2)
    router = ConfigRouter.train(X, y, class_names=["a", "b", "c"], fallback_config_id="a")
    text = "Write a summary with at least 40 words."
    d_task = router.route_task(_task("x", text))
    d_text = router.route_text(text)
    assert d_task.config_id == d_text.config_id


def test_route_text_does_not_crash_on_custom_prompt() -> None:
    # Regression: custom prompts have no reference answer / constraints.
    X, y = _synthetic_dataset(seed=3)
    router = ConfigRouter.train(X, y, class_names=["a", "b", "c"], fallback_config_id="a")
    decision = router.route_text("Just say hello.")
    assert decision.config_id in ("a", "b", "c")


def test_fallback_flag_set_when_selected_equals_fallback() -> None:
    X, y = _synthetic_dataset(seed=4)
    router = ConfigRouter.train(X, y, class_names=["a", "b", "c"], fallback_config_id="a")
    # Route many prompts; any decision equal to the fallback must set the flag.
    for text in ("alpha", "beta", "uppercase three words", "1 + 2 = ?", "hello world"):
        d = router.route_text(text)
        assert d.fallback_used == (d.config_id == "a")


def test_save_load_round_trip(tmp_path: Path) -> None:
    X, y = _synthetic_dataset(seed=5)
    router = ConfigRouter.train(X, y, class_names=["a", "b", "c"], fallback_config_id="b")
    path = tmp_path / "router.json"
    router.save(path)
    with path.open() as f:
        raw = json.load(f)
    assert raw["fallback_config_id"] == "b"
    assert raw["feature_names"] == feature_names()

    reloaded = ConfigRouter.load(path)
    assert reloaded.get_fallback() == "b"
    assert reloaded.class_names == ["a", "b", "c"]
    d = reloaded.route_text("Write 10 sentences.")
    assert d.config_id in ("a", "b", "c")


def test_build_training_data_unique_winner() -> None:
    tasks = [_task("t0", "aa"), _task("t1", "bb")]
    scores = {
        "c0": ConfigScore("c0", 0.5, 0.5, [1.0, 0.0], ["t0", "t1"]),
        "c1": ConfigScore("c1", 0.5, 0.5, [0.0, 1.0], ["t0", "t1"]),
        "c2": ConfigScore("c2", 0.5, 0.5, [0.0, 0.0], ["t0", "t1"]),
    }
    X, y = build_training_data(tasks, scores, ["c0", "c1", "c2"], fallback_id="c2")
    assert X.shape == (2, len(feature_names()))
    assert y.tolist() == [0, 1]


def test_build_training_data_ties_resolve_to_fallback() -> None:
    tasks = [_task("t0", "aa")]
    # c0 and c1 tie at 1.0; fallback is c1 -> label index 1.
    scores = {
        "c0": ConfigScore("c0", 0.9, 0.9, [1.0], ["t0"]),
        "c1": ConfigScore("c1", 0.9, 0.9, [1.0], ["t0"]),
        "c2": ConfigScore("c2", 0.1, 0.1, [0.0], ["t0"]),
    }
    _, y = build_training_data(tasks, scores, ["c0", "c1", "c2"], fallback_id="c1")
    assert y.tolist() == [1]


def test_training_data_feature_row_matches_feature_vector() -> None:
    task = _task("t0", "Add 3 and 4 in uppercase.")
    scores = {
        "c0": ConfigScore("c0", 1.0, 1.0, [1.0], ["t0"]),
        "c1": ConfigScore("c1", 0.0, 0.0, [0.0], ["t0"]),
    }
    X, _ = build_training_data([task], scores, ["c0", "c1"], fallback_id="c0")
    assert X[0].tolist() == feature_vector(extract_features(task))
