"""
Metrics and reporting for ConfigRouter evaluation.

Computes paired bootstrap CI, McNemar test, win/loss/tie counts,
and generates comparison tables.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import numpy as np


@dataclass(frozen=True)
class ComparisonResult:
    """Result of comparing two systems on the same test tasks."""

    system_a_name: str
    system_b_name: str
    a_correct: list[bool]
    b_correct: list[bool]
    a_scores: list[float]
    b_scores: list[float]

    @property
    def n(self) -> int:
        return len(self.a_correct)

    @property
    def a_accuracy(self) -> float:
        return sum(self.a_correct) / self.n if self.n else 0.0

    @property
    def b_accuracy(self) -> float:
        return sum(self.b_correct) / self.n if self.n else 0.0

    @property
    def diff(self) -> float:
        return self.b_accuracy - self.a_accuracy

    @property
    def wins(self) -> int:
        """B correct, A incorrect."""
        return sum(1 for a, b in zip(self.a_correct, self.b_correct) if not a and b)

    @property
    def losses(self) -> int:
        """A correct, B incorrect."""
        return sum(1 for a, b in zip(self.a_correct, self.b_correct) if a and not b)

    @property
    def ties(self) -> int:
        """Both correct or both incorrect."""
        return sum(1 for a, b in zip(self.a_correct, self.b_correct) if a == b)


def paired_bootstrap_ci(
    a_correct: list[bool],
    b_correct: list[bool],
    n_bootstrap: int = 10000,
    confidence: float = 0.95,
    random_state: int = 42,
) -> tuple[float, float]:
    """
    Paired bootstrap confidence interval for difference in accuracy (B - A).

    Resampling unit is the question (paired observations).

    Returns:
        (lower_bound, upper_bound) of the CI for (acc_B - acc_A)
    """
    a = np.array(a_correct, dtype=float)
    b = np.array(b_correct, dtype=float)
    n = len(a)

    rng = np.random.default_rng(random_state)
    diffs = []

    for _ in range(n_bootstrap):
        idx = rng.integers(0, n, n)
        diff = b[idx].mean() - a[idx].mean()
        diffs.append(diff)

    diffs = np.array(diffs)
    alpha = 1 - confidence
    lower = np.percentile(diffs, 100 * alpha / 2)
    upper = np.percentile(diffs, 100 * (1 - alpha / 2))
    return float(lower), float(upper)


def mcnemar_test(a_correct: list[bool], b_correct: list[bool]) -> tuple[float, float]:
    """
    Exact McNemar test for paired binary outcomes (pure Python).

    Uses exact binomial test on discordant pairs.

    Returns:
        (statistic, p_value)
    """
    # Discordant pairs
    a_only = sum(1 for a, b in zip(a_correct, b_correct) if a and not b)
    b_only = sum(1 for a, b in zip(a_correct, b_correct) if not a and b)

    n_discordant = a_only + b_only
    if n_discordant == 0:
        return 0.0, 1.0

    # Exact binomial test: p = P(X <= k) where X ~ Binomial(n, 0.5)
    # Two-sided test: p = 2 * P(X <= min(a_only, b_only))
    k = min(a_only, b_only)

    # Exact binomial CDF using math.comb (Python 3.8+)
    import math
    p = 0.0
    for i in range(k + 1):
        p += math.comb(n_discordant, i) * (0.5 ** n_discordant)
    p = 2 * min(p, 0.5)  # two-sided, capped at 1.0

    return float(min(a_only, b_only)), float(min(p, 1.0))


def win_loss_tie(a_correct: list[bool], b_correct: list[bool]) -> tuple[int, int, int]:
    """Count wins, losses, and ties for B vs A."""
    wins = sum(1 for a, b in zip(a_correct, b_correct) if not a and b)
    losses = sum(1 for a, b in zip(a_correct, b_correct) if a and not b)
    ties = sum(1 for a, b in zip(a_correct, b_correct) if a == b)
    return wins, losses, ties


@dataclass
class RouterReport:
    """Complete evaluation report for the ConfigRouter."""

    test_task_ids: list[str]
    config_ids: list[str]

    # Per-config scores on test
    config_scores: dict[str, list[float]]  # config_id -> list of scores per task

    # Derived system results
    best_fixed_id: str
    best_fixed_scores: list[float]
    best_fixed_correct: list[bool]
    dynamic_scores: list[float]
    dynamic_correct: list[bool]
    random_scores: list[float]
    random_correct: list[bool]
    oracle_scores: list[float]
    oracle_correct: list[bool]

    # Statistical tests
    bootstrap_ci: tuple[float, float]  # (lower, upper) for dynamic - fixed
    mcnemar_statistic: float
    mcnemar_p_value: float
    win_loss_tie: tuple[int, int, int]  # (wins, losses, ties) dynamic vs fixed

    # Aggregate metrics
    fixed_accuracy: float
    dynamic_accuracy: float
    random_accuracy: float
    oracle_accuracy: float

    # Cost metrics
    total_calls: int
    calls_per_system: dict[str, int]

    def to_json(self) -> dict:
        return {
            "test_task_ids": self.test_task_ids,
            "config_ids": self.config_ids,
            "config_scores": self.config_scores,
            "best_fixed_id": self.best_fixed_id,
            "best_fixed_scores": self.best_fixed_scores,
            "best_fixed_correct": self.best_fixed_correct,
            "dynamic_scores": self.dynamic_scores,
            "dynamic_correct": self.dynamic_correct,
            "random_scores": self.random_scores,
            "random_correct": self.random_correct,
            "oracle_scores": self.oracle_scores,
            "oracle_correct": self.oracle_correct,
            "bootstrap_ci": list(self.bootstrap_ci),
            "mcnemar_statistic": self.mcnemar_statistic,
            "mcnemar_p_value": self.mcnemar_p_value,
            "win_loss_tie": list(self.win_loss_tie),
            "fixed_accuracy": self.fixed_accuracy,
            "dynamic_accuracy": self.dynamic_accuracy,
            "random_accuracy": self.random_accuracy,
            "oracle_accuracy": self.oracle_accuracy,
            "total_calls": self.total_calls,
            "calls_per_system": self.calls_per_system,
        }

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w") as f:
            json.dump(self.to_json(), f, indent=2)

    @classmethod
    def load(cls, path: Path) -> "RouterReport":
        with path.open() as f:
            data = json.load(f)
        return cls(**data)


def build_comparison(
    fixed_scores: list[float],
    fixed_correct: list[bool],
    dynamic_scores: list[float],
    dynamic_correct: list[bool],
) -> ComparisonResult:
    """Build a comparison result between fixed and dynamic systems."""
    return ComparisonResult(
        system_a_name="fixed",
        system_b_name="dynamic",
        a_correct=fixed_correct,
        b_correct=dynamic_correct,
        a_scores=fixed_scores,
        b_scores=dynamic_scores,
    )


def compute_bootstrap_ci(
    fixed_correct: list[bool],
    dynamic_correct: list[bool],
    n_bootstrap: int = 10000,
) -> tuple[float, float]:
    """Wrapper for paired_bootstrap_ci with dynamic as B, fixed as A."""
    return paired_bootstrap_ci(fixed_correct, dynamic_correct, n_bootstrap)


def generate_report(
    test_tasks: list,  # list of BenchmarkTask
    config_ids: list[str],
    config_scores: dict[str, list[float]],  # config_id -> list of scores per task
    best_fixed_id: str,
    dynamic_config_per_task: list[str],  # router's choice per task
    n_bootstrap: int = 10000,
) -> RouterReport:
    """
    Generate the full evaluation report.

    Args:
        test_tasks: Test tasks with IDs
        config_ids: List of 4 config IDs
        config_scores: Dict config_id -> list of constraint-satisfaction scores per test task
        best_fixed_id: Config ID of best-fixed baseline (chosen on dev)
        dynamic_config_per_task: Router's chosen config ID per test task
        n_bootstrap: Number of bootstrap replicates

    Returns:
        RouterReport with all metrics
    """
    test_task_ids = [t.id for t in test_tasks]
    n_tasks = len(test_tasks)

    # Build correctness arrays
    config_correct = {}
    for cid, scores in config_scores.items():
        config_correct[cid] = [s >= 1.0 for s in scores]

    # Best fixed
    best_fixed_scores = config_scores[best_fixed_id]
    best_fixed_correct = config_correct[best_fixed_id]

    # Dynamic (router-chosen)
    dynamic_scores = []
    dynamic_correct = []
    for i, cid in enumerate(dynamic_config_per_task):
        dynamic_scores.append(config_scores[cid][i])
        dynamic_correct.append(config_correct[cid][i])

    # Random baseline (uniform over 4 configs)
    random_scores = []
    random_correct = []
    for i in range(len(test_tasks)):
        # Average over 4 configs
        avg_score = sum(config_scores[cid][i] for cid in config_ids) / 4
        avg_correct = sum(1 for cid in config_ids if config_correct[cid][i]) / 4
        random_scores.append(avg_score)
        random_correct.append(avg_correct >= 0.5)  # threshold at 0.5

    # Oracle (best per task)
    oracle_scores = []
    oracle_correct = []
    for i in range(len(test_tasks)):
        max_score = max(config_scores[cid][i] for cid in config_ids)
        oracle_scores.append(max_score)
        oracle_correct.append(any(config_correct[cid][i] for cid in config_ids))

    # Statistics
    bootstrap_ci = paired_bootstrap_ci(
        best_fixed_correct, dynamic_correct, n_bootstrap=n_bootstrap
    )
    mcnemar_stat, mcnemar_p = mcnemar_test(best_fixed_correct, dynamic_correct)
    w, l, t = win_loss_tie(best_fixed_correct, dynamic_correct)

    return RouterReport(
        test_task_ids=[t.id for t in test_tasks],
        config_ids=config_ids,
        config_scores=config_scores,
        best_fixed_id=best_fixed_id,
        best_fixed_scores=best_fixed_scores,
        best_fixed_correct=best_fixed_correct,
        dynamic_scores=dynamic_scores,
        dynamic_correct=dynamic_correct,
        random_scores=random_scores,
        random_correct=random_correct,
        oracle_scores=oracle_scores,
        oracle_correct=oracle_correct,
        bootstrap_ci=bootstrap_ci,
        mcnemar_statistic=mcnemar_stat,
        mcnemar_p_value=mcnemar_p,
        win_loss_tie=(w, l, t),
        fixed_accuracy=sum(best_fixed_correct) / len(best_fixed_correct),
        dynamic_accuracy=sum(dynamic_correct) / len(dynamic_correct),
        random_accuracy=sum(random_correct) / len(random_correct),
        oracle_accuracy=sum(oracle_correct) / len(oracle_correct),
        total_calls=len(config_ids) * len(test_tasks),
        calls_per_system={
            "fixed": len(test_tasks),
            "dynamic": len(test_tasks),
            "random": len(test_tasks) * 4,
            "oracle": len(test_tasks) * 4,
        },
    )