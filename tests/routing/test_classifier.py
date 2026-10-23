"""Pure-Python decision tree classifier tests (ConfigRouter).

Verifies fitting, prediction, depth/leaf constraints, probability output,
serialization round-trips, and decision-path reporting without sklearn.
"""

from __future__ import annotations

import json

import numpy as np

from evoagent.routing.classifier import (
    DecisionTree,
    TreeNode,
    predict_config,
    train_router,
)


def _separable(n: int = 200, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, 4))
    y = (X[:, 0] > 0).astype(int)
    return X, y


def test_fit_learns_a_separable_boundary() -> None:
    X, y = _separable()
    tree = DecisionTree(max_depth=3, min_samples_leaf=5)
    tree.fit(X, y, feature_names=["f0", "f1", "f2", "f3"], class_names=["neg", "pos"])
    assert tree.n_classes == 2
    assert not tree.root.is_leaf, "a splittable dataset should not be a single leaf"
    acc = float((tree.predict(X) == y).mean())
    assert acc > 0.9


def test_depth_is_respected() -> None:
    X, y = _separable(n=400, seed=1)
    tree = DecisionTree(max_depth=2, min_samples_leaf=2)
    tree.fit(X, y)
    assert _max_depth(tree.root) <= 2


def test_min_samples_leaf_is_respected() -> None:
    X, y = _separable(n=300, seed=2)
    min_leaf = 20
    tree = DecisionTree(max_depth=3, min_samples_leaf=min_leaf)
    tree.fit(X, y)
    for leaf in _leaves(tree.root):
        assert sum(leaf.value) >= min_leaf


def test_predict_proba_rows_sum_to_one() -> None:
    X, y = _separable()
    tree = DecisionTree().fit(X, y)
    probs = tree.predict_proba(X[:10])
    assert np.allclose(probs.sum(axis=1), 1.0)


def test_predict_with_confidence_matches_proba() -> None:
    X, y = _separable()
    tree = DecisionTree().fit(X, y)
    preds, conf = tree.predict_with_confidence(X[:5])
    probs = tree.predict_proba(X[:5])
    assert np.array_equal(preds, np.argmax(probs, axis=1))
    assert np.allclose(conf, probs.max(axis=1))


def test_leaf_only_dataset_collapses_to_leaf() -> None:
    X = np.zeros((10, 3))
    y = np.array([0, 0, 1, 1, 0, 1, 0, 1, 1, 0])
    tree = DecisionTree(max_depth=3, min_samples_leaf=2).fit(X, y)
    assert tree.root.is_leaf


def test_serialization_round_trip_preserves_predictions() -> None:
    X, y = _separable(n=250, seed=3)
    tree = DecisionTree(max_depth=3, min_samples_leaf=6)
    tree.fit(X, y, feature_names=[f"f{i}" for i in range(4)], class_names=["neg", "pos"])
    reloaded = DecisionTree.from_json(json.loads(json.dumps(tree.to_json())))
    assert np.array_equal(tree.predict(X), reloaded.predict(X))
    assert reloaded.class_names == tree.class_names
    assert reloaded.feature_names == tree.feature_names


def test_decision_path_has_feature_and_direction() -> None:
    X, y = _separable(seed=4)
    tree = DecisionTree(max_depth=3, min_samples_leaf=5)
    tree.fit(X, y, feature_names=[f"f{i}" for i in range(4)], class_names=["neg", "pos"])
    path = tree.decision_path(X[0])
    assert len(path) >= 1
    for step in path:
        assert "feature" in step
        assert step["direction"] in ("left", "right")


def test_leaf_class_shares_are_probabilities() -> None:
    X, y = _separable(seed=5)
    tree = DecisionTree(max_depth=3, min_samples_leaf=5).fit(X, y)
    shares = tree.leaf_class_shares()
    assert shares, "expected at least one leaf"
    for leaf in shares.values():
        assert abs(sum(leaf["class_shares"]) - 1.0) < 1e-9


def test_train_router_and_predict_config() -> None:
    X, y = _separable(n=200, seed=6)
    tree = train_router(
        X, y,
        feature_names=[f"f{i}" for i in range(4)],
        class_names=["neg", "pos"],
    )
    config_id, confidence, path = predict_config(tree, X[0], ["neg", "pos"])
    assert config_id in ("neg", "pos")
    assert 0.0 <= confidence <= 1.0
    assert isinstance(path, list)


def _max_depth(node: TreeNode | None, depth: int = 0) -> int:
    if node is None or node.is_leaf:
        return depth
    return max(
        _max_depth(node.left, depth + 1),
        _max_depth(node.right, depth + 1),
    )


def _leaves(node: TreeNode | None) -> list[TreeNode]:
    if node is None:
        return []
    if node.is_leaf:
        return [node]
    return _leaves(node.left) + _leaves(node.right)
