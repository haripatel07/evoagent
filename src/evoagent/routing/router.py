"""
ConfigRouter: routes prompts to configurations using a learned decision tree.

The router extracts features from a prompt, applies the trained decision tree,
and returns the selected configuration with confidence and explanation.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import numpy as np

from evoagent.agents.genome import AgentGenome
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.routing.classifier import DecisionTree, predict_config, train_router
from evoagent.routing.features import (
    PromptFeatures,
    extract_features,
    feature_names as default_feature_names,
    feature_vector,
)
from evoagent.routing.pool import CandidateConfig, ConfigScore


@dataclass(frozen=True)
class RouterConfig:
    """Configuration for the router."""

    max_depth: int = 3
    min_samples_leaf: int = 12
    fallback_config_id: str | None = None
    class_names: list[str] = field(default_factory=list)
    feature_names: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RoutingDecision:
    """Result of routing a prompt to a configuration."""

    config_id: str
    confidence: float
    decision_path: list[dict]
    feature_vector: list[float]
    fallback_used: bool = False


class ConfigRouter:
    """
    Configuration router that selects a configuration per prompt.

    Uses a trained decision tree to route prompts to configurations
    based on prompt features.
    """

    def __init__(
        self,
        tree: DecisionTree,
        class_names: list[str],
        fallback_config_id: str | None = None,
    ):
        self.tree = tree
        self.class_names = list(class_names)
        self.fallback_config_id = fallback_config_id
        self.feature_names = default_feature_names()

    @classmethod
    def train(
        cls,
        X: np.ndarray,
        y: np.ndarray,
        class_names: list[str],
        feature_names: list[str] | None = None,
        max_depth: int = 3,
        min_samples_leaf: int = 12,
        fallback_config_id: str | None = None,
    ) -> "ConfigRouter":
        """Train a new router from development data."""
        if feature_names is None:
            feature_names = default_feature_names()

        tree = DecisionTree()
        tree.fit(
            X, y,
            feature_names=feature_names,
            class_names=class_names,
            max_depth=max_depth,
            min_samples_leaf=min_samples_leaf,
        )

        return cls(tree=tree, class_names=class_names, fallback_config_id=fallback_config_id)

    def route(self, features: PromptFeatures) -> RoutingDecision:
        """Route a prompt's features to a configuration."""
        fv = feature_vector(features)
        fv_np = np.array(fv, dtype=float)

        config_id, confidence, path = predict_config(self.tree, fv_np, self.class_names)

        fallback_used = False
        if config_id == self.fallback_config_id:
            fallback_used = True

        return RoutingDecision(
            config_id=config_id,
            confidence=confidence,
            decision_path=path,
            feature_vector=fv,
            fallback_used=fallback_used,
        )

    def route_task(self, task: "BenchmarkTask") -> RoutingDecision:
        """Route a benchmark task to a configuration."""
        features = extract_features(task)
        return self.route(features)

    def route_text(self, text: str) -> RoutingDecision:
        """Route raw text to a configuration (for demo/custom mode)."""
        # Create a minimal task-like object. Custom prompts have no reference
        # answer, so a placeholder expected_output is used; routing only reads
        # the instruction text.
        from evoagent.benchmarks.task import BenchmarkTask, TaskScoring
        task = BenchmarkTask(
            id="custom",
            description="Custom prompt",
            input=text,
            expected_output="(no reference answer)",
            category="custom",
            difficulty=3,
            scoring=TaskScoring(mode="exact"),
        )
        return self.route_task(task)

    def get_fallback(self) -> str | None:
        return self.fallback_config_id

    def save(self, path: Path) -> None:
        """Save router to JSON."""
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "tree": self.tree.to_json(),
            "class_names": self.class_names,
            "fallback_config_id": self.fallback_config_id,
            "feature_names": self.feature_names,
        }
        with path.open("w") as f:
            json.dump(data, f, indent=2)

    @classmethod
    def load(cls, path: Path) -> "ConfigRouter":
        """Load router from JSON."""
        with path.open() as f:
            data = json.load(f)

        tree = DecisionTree.from_json(data["tree"])
        return cls(
            tree=tree,
            class_names=data["class_names"],
            fallback_config_id=data.get("fallback_config_id"),
        )


def build_training_data(
    dev_tasks: list["BenchmarkTask"],
    dev_scores: dict[str, "ConfigScore"],
    config_ids: list[str],
    fallback_id: str,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Build training data (X, y) for the router from dev set scores.

    Args:
        dev_tasks: Development tasks
        dev_scores: ConfigScore per config (with per_task_scores)
        config_ids: List of config IDs in order (matching class_names)
        fallback_id: Config ID to use as fallback for ties

    Returns:
        (X, y) where X is feature matrix and y is class indices
    """
    X_list = []
    y_list = []

    for task in dev_tasks:
        features = extract_features(task)
        fv = feature_vector(features)
        X_list.append(fv)

        # Get scores for this task across all configs
        task_scores = []
        for cid in config_ids:
            score_obj = dev_scores.get(cid)
            if score_obj and len(score_obj.per_task_scores) > 0:
                # Find this task's index in the config's scores
                try:
                    idx = score_obj.task_ids.index(task.id)
                    task_scores.append(score_obj.per_task_scores[idx])
                except ValueError:
                    task_scores.append(0.0)
            else:
                task_scores.append(0.0)

        # Determine winner
        max_score = max(task_scores)
        winners = [i for i, s in enumerate(task_scores) if s == max_score]

        if len(winners) == 1:
            y_list.append(winners[0])
        else:
            # Tie -> use fallback
            fallback_idx = config_ids.index(fallback_id) if fallback_id in config_ids else 0
            y_list.append(fallback_idx)

    return np.array(X_list, dtype=float), np.array(y_list, dtype=int)