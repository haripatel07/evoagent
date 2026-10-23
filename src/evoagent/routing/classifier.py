"""
Pure-Python decision tree classifier for ConfigRouter.

No external ML dependencies — uses only stdlib and numpy.
Designed for small datasets, interpretability, and zero-runtime-deps.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from typing import Literal

import numpy as np


@dataclass(frozen=True)
class TreeNode:
    """A node in the decision tree."""

    feature_idx: int | None = None
    threshold: float | None = None
    left: "TreeNode | None" = None
    right: "TreeNode | None" = None
    value: list[int] | None = None  # class counts [count_class_0, count_class_1, ...]
    is_leaf: bool = False
    depth: int = 0

    def is_leaf_node(self) -> bool:
        return self.is_leaf


@dataclass
class DecisionTree:
    """
    Shallow decision tree classifier (max depth <= 3).

    Pure Python implementation with numpy for numeric operations.
    """

    root: TreeNode | None = None
    n_classes: int = 0
    feature_names: list[str] = field(default_factory=list)
    max_depth: int = 3
    min_samples_leaf: int = 12
    n_features: int = 0
    n_samples_train: int = 0
    class_names: list[str] = field(default_factory=list)

    def fit(
        self,
        X: np.ndarray,
        y: np.ndarray,
        feature_names: list[str] | None = None,
        class_names: list[str] | None = None,
        max_depth: int = 3,
        min_samples_leaf: int = 12,
    ) -> "DecisionTree":
        """Fit the decision tree."""
        self.max_depth = max_depth
        self.min_samples_leaf = min_samples_leaf
        self.n_features = X.shape[1]
        self.n_samples_train = X.shape[0]

        if feature_names is not None:
            self.feature_names = list(feature_names)
        if class_names is not None:
            self.class_names = list(class_names)

        classes = np.unique(y)
        self.n_classes = len(classes)

        if class_names is None:
            self.class_names = [str(c) for c in classes]

        # Convert y to indices 0..n_classes-1
        class_to_idx = {c: i for i, c in enumerate(classes)}
        y_idx = np.array([class_to_idx[c] for c in y], dtype=int)

        self.root = self._build_tree(X, y_idx, depth=0)
        return self

    def _gini_impurity(self, y: np.ndarray) -> float:
        """Compute Gini impurity."""
        if len(y) == 0:
            return 0.0
        counts = np.bincount(y, minlength=self.n_classes)
        probs = counts / len(y)
        return 1.0 - np.sum(probs ** 2)

    def _weighted_gini(self, left_y: np.ndarray, right_y: np.ndarray) -> float:
        """Weighted Gini impurity of a split."""
        n_total = len(left_y) + len(right_y)
        if n_total == 0:
            return 0.0
        return (len(left_y) / n_total) * self._gini_impurity(left_y) + \
               (len(right_y) / n_total) * self._gini_impurity(right_y)

    def _best_split(self, X: np.ndarray, y: np.ndarray) -> tuple[int | None, float | None, float]:
        """Find the best feature and threshold to split on."""
        best_gini = 1.0
        best_feature = None
        best_threshold = None

        n_samples = X.shape[0]
        if n_samples < 2 * self.min_samples_leaf:
            return None, None, 1.0

        for feature_idx in range(self.n_features):
            values = X[:, feature_idx]
            unique_vals = np.unique(values)

            # Try midpoints between sorted unique values
            for i in range(len(unique_vals) - 1):
                threshold = (unique_vals[i] + unique_vals[i + 1]) / 2.0
                left_mask = values <= threshold
                right_mask = ~left_mask

                n_left = np.sum(left_mask)
                n_right = np.sum(right_mask)

                if n_left < self.min_samples_leaf or n_right < self.min_samples_leaf:
                    continue

                left_y = y[left_mask]
                right_y = y[right_mask]
                gini = self._weighted_gini(left_y, right_y)

                if gini < best_gini:
                    best_gini = gini
                    best_feature = feature_idx
                    best_threshold = threshold

        return best_feature, best_threshold, best_gini

    def _build_tree(
        self,
        X: np.ndarray,
        y: np.ndarray,
        depth: int,
    ) -> TreeNode:
        """Recursively build the decision tree."""
        n_samples = len(y)

        # Terminal conditions
        if depth >= self.max_depth:
            return self._make_leaf(y, depth)
        if n_samples < 2 * self.min_samples_leaf:
            return self._make_leaf(y, depth)
        if len(np.unique(y)) == 1:
            return self._make_leaf(y, depth)

        feature_idx, threshold, gini = self._best_split(X, y)

        if feature_idx is None or gini >= 1.0:
            return self._make_leaf(y, depth)

        left_mask = X[:, feature_idx] <= threshold
        right_mask = ~left_mask

        left = self._build_tree(X[left_mask], y[left_mask], depth + 1)
        right = self._build_tree(X[~left_mask], y[~left_mask], depth + 1)

        return TreeNode(
            feature_idx=feature_idx,
            threshold=threshold,
            left=left,
            right=right,
            depth=depth,
        )

    def _make_leaf(self, y: np.ndarray, depth: int) -> TreeNode:
        """Create a leaf node with class counts."""
        counts = np.bincount(y, minlength=self.n_classes)
        return TreeNode(
            value=counts.tolist(),
            is_leaf=True,
            depth=depth,
        )

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Predict class probabilities."""
        if self.root is None:
            raise ValueError("Tree not fitted")
        n_samples = X.shape[0]
        probs = np.zeros((n_samples, self.n_classes))

        for i in range(n_samples):
            node = self.root
            while not node.is_leaf_node():
                if X[i, node.feature_idx] <= node.threshold:
                    node = node.left
                else:
                    node = node.right

            total = sum(node.value) if node.value else 1
            probs[i] = np.array(node.value) / total

        return probs

    def predict(self, X: np.ndarray) -> np.ndarray:
        """Predict class labels."""
        probs = self.predict_proba(X)
        return np.argmax(probs, axis=1)

    def predict_with_confidence(self, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Predict class labels with confidence (max class probability)."""
        probs = self.predict_proba(X)
        preds = np.argmax(probs, axis=1)
        confidence = np.max(probs, axis=1)
        return preds, confidence

    def decision_path(self, x: np.ndarray) -> list[dict]:
        """Return the decision path for a single sample."""
        if self.root is None:
            return []

        path = []
        node = self.root
        while not node.is_leaf_node():
            feature_name = (
                self.feature_names[node.feature_idx]
                if node.feature_idx < len(self.feature_names)
                else f"feature_{node.feature_idx}"
            )
            path.append({
                "feature": feature_name,
                "threshold": node.threshold,
                "value": float(x[node.feature_idx]),
                "direction": "left" if x[node.feature_idx] <= node.threshold else "right",
            })
            if x[node.feature_idx] <= node.threshold:
                node = node.left
            else:
                node = node.right

        return path

    def to_json(self) -> dict:
        """Serialize tree to JSON."""
        return {
            "max_depth": self.max_depth,
            "min_samples_leaf": self.min_samples_leaf,
            "n_features": self.n_features,
            "n_samples_train": self.n_samples_train,
            "n_classes": self.n_classes,
            "feature_names": self.feature_names,
            "class_names": self.class_names,
            "root": self._node_to_dict(self.root),
        }

    def _node_to_dict(self, node: TreeNode | None) -> dict | None:
        if node is None:
            return None
        if node.is_leaf:
            return {
                "is_leaf": True,
                "value": node.value,
                "depth": node.depth,
            }
        return {
            "is_leaf": False,
            "feature_idx": node.feature_idx,
            "feature_name": (
                self.feature_names[node.feature_idx]
                if node.feature_idx < len(self.feature_names)
                else f"feature_{node.feature_idx}"
            ),
            "threshold": node.threshold,
            "depth": node.depth,
            "left": self._node_to_dict(node.left),
            "right": self._node_to_dict(node.right),
        }

    @classmethod
    def from_json(cls, data: dict) -> "DecisionTree":
        """Load tree from JSON."""
        tree = cls(
            max_depth=data["max_depth"],
            min_samples_leaf=data["min_samples_leaf"],
            n_features=data["n_features"],
            n_samples_train=data.get("n_samples_train", 0),
            n_classes=data["n_classes"],
            feature_names=data["feature_names"],
            class_names=data.get("class_names", []),
        )
        tree.root = cls._dict_to_node(data["root"])
        return tree

    @classmethod
    def _dict_to_node(cls, data: dict | None) -> TreeNode | None:
        if data is None:
            return None
        if data["is_leaf"]:
            return TreeNode(
                value=data["value"],
                is_leaf=True,
                depth=data["depth"],
            )
        return TreeNode(
            feature_idx=data["feature_idx"],
            threshold=data["threshold"],
            depth=data["depth"],
            left=cls._dict_to_node(data.get("left")),
            right=cls._dict_to_node(data.get("right")),
        )

    def leaf_class_shares(self) -> dict[int, dict[str, float]]:
        """Return class probability shares for each leaf (for 'confidence' reporting)."""
        shares = {}

        def traverse(node: TreeNode | None, leaf_id: int = 0) -> int:
            if node is None:
                return leaf_id
            if node.is_leaf:
                total = sum(node.value) if node.value else 1
                shares[leaf_id] = {
                    "class_counts": node.value,
                    "class_shares": [v / total for v in node.value],
                }
                return leaf_id + 1
            leaf_id = traverse(node.left, leaf_id)
            return traverse(node.right, leaf_id)

        traverse(self.root)
        return shares


def train_router(
    X: np.ndarray,
    y: np.ndarray,
    feature_names: list[str],
    class_names: list[str],
    max_depth: int = 3,
    min_samples_leaf: int = 12,
) -> DecisionTree:
    """
    Train the ConfigRouter decision tree.

    Args:
        X: Feature matrix (n_samples, n_features)
        y: Class labels (config IDs)
        feature_names: List of feature names
        class_names: List of config IDs (classes)
        max_depth: Maximum tree depth
        min_samples_leaf: Minimum samples per leaf

    Returns:
        Fitted DecisionTree
    """
    tree = DecisionTree(
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
    )
    tree.fit(X, y, feature_names=feature_names, class_names=class_names)
    return tree


def predict_config(
    tree: DecisionTree,
    features: np.ndarray,
    class_names: list[str],
) -> tuple[str, float, list[dict]]:
    """
    Predict configuration for a single feature vector.

    Returns:
        (predicted_config_id, confidence, decision_path)
    """
    preds, confidence = tree.predict_with_confidence(features.reshape(1, -1))
    pred_class = class_names[preds[0]]
    path = tree.decision_path(features)
    return pred_class, float(confidence[0]), path