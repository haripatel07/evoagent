"""
Standard-library statistics utilities for EvoAgent experiments.

Implements the descriptive statistics and bootstrap confidence-interval
machinery the case study depends on, using only the Python standard
library (no numpy/scipy), so experiment analysis runs on the target
machine with no extra dependencies.

Determinism: every function that involves randomness (bootstrap) takes
an explicit ``seed`` and derives its resampling stream from
``random.Random(seed)``, so identical inputs and seeds produce
byte-identical output across runs and platforms (CPython's Mersenne
Twister is stable across platforms for integer seeds).
"""

from __future__ import annotations

import math
import random
import statistics
from typing import Sequence


def mean(values: Sequence[float]) -> float:
    """Arithmetic mean; raises on empty input."""

    if not values:
        raise ValueError("mean() requires at least one value")
    return statistics.fmean(values)


def median(values: Sequence[float]) -> float:
    """Median; raises on empty input."""

    if not values:
        raise ValueError("median() requires at least one value")
    return statistics.median(values)


def stdev(values: Sequence[float]) -> float:
    """
    Sample standard deviation (n-1 denominator).

    Returns 0.0 for a single value (no dispersion observable), and
    raises on empty input.
    """

    if not values:
        raise ValueError("stdev() requires at least one value")
    if len(values) == 1:
        return 0.0
    return statistics.stdev(values)


def quantile(values: Sequence[float], q: float) -> float:
    """
    Linear-interpolation quantile (the "R-7"/numpy default definition).

    ``q`` must be in [0, 1]. Raises on empty input.
    """

    if not values:
        raise ValueError("quantile() requires at least one value")
    if not 0.0 <= q <= 1.0:
        raise ValueError(f"quantile q must be in [0, 1], got {q}")

    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])

    position = q * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(ordered[lower])

    weight = position - lower
    return float(ordered[lower] * (1.0 - weight) + ordered[upper] * weight)


def quantiles(
    values: Sequence[float], qs: Sequence[float]
) -> list[float]:
    """Quantile vector helper (one call, several cut points)."""

    return [quantile(values, q) for q in qs]


def summary(values: Sequence[float]) -> dict:
    """
    Descriptive summary used by experiment reports.

    Keys: n, mean, median, stdev, min, max, q25, q75.
    """

    if not values:
        raise ValueError("summary() requires at least one value")

    return {
        "n": len(values),
        "mean": mean(values),
        "median": median(values),
        "stdev": stdev(values),
        "min": float(min(values)),
        "max": float(max(values)),
        "q25": quantile(values, 0.25),
        "q75": quantile(values, 0.75),
    }


def bootstrap_ci(
    values: Sequence[float],
    statistic=mean,
    n_resamples: int = 10_000,
    confidence: float = 0.95,
    seed: int = 42,
) -> tuple[float, float]:
    """
    Nonparametric bootstrap confidence interval for ``statistic``.

    Percentile method: resample ``len(values)`` observations with
    replacement ``n_resamples`` times, compute ``statistic`` on each
    resample, and return the ``confidence``-level percentile interval
    (defaults match the plan's pre-registered 95% CIs).

    Deterministic given ``seed``.
    """

    if not values:
        raise ValueError("bootstrap_ci() requires at least one value")
    if not 0.0 < confidence < 1.0:
        raise ValueError(
            f"confidence must be in (0, 1), got {confidence}"
        )
    if n_resamples < 1:
        raise ValueError("n_resamples must be >= 1")

    rng = random.Random(seed)
    n = len(values)
    samples = list(values)

    estimates: list[float] = []
    for _ in range(n_resamples):
        resample = [samples[rng.randrange(n)] for _ in range(n)]
        estimates.append(float(statistic(resample)))

    alpha = 1.0 - confidence
    lower = quantile(estimates, alpha / 2.0)
    upper = quantile(estimates, 1.0 - alpha / 2.0)
    return (lower, upper)


def bootstrap_diff_ci(
    treatment: Sequence[float],
    control: Sequence[float],
    n_resamples: int = 10_000,
    confidence: float = 0.95,
    seed: int = 42,
) -> tuple[float, float]:
    """
    Bootstrap CI for mean(treatment) - mean(control).

    Independent resampling of each group (the groups are independent
    arms, not paired observations). This is the interval behind the
    plan's primary claim test: "evolved beats naive" holds when the
    lower bound of this interval is > 0.
    """

    if not treatment:
        raise ValueError("treatment group must be non-empty")
    if not control:
        raise ValueError("control group must be non-empty")

    rng = random.Random(seed)
    n_t = len(treatment)
    n_c = len(control)

    diffs: list[float] = []
    for _ in range(n_resamples):
        t_resample = [
            treatment[rng.randrange(n_t)] for _ in range(n_t)
        ]
        c_resample = [control[rng.randrange(n_c)] for _ in range(n_c)]
        diffs.append(
            statistics.fmean(t_resample)
            - statistics.fmean(c_resample)
        )

    alpha = 1.0 - confidence
    lower = quantile(diffs, alpha / 2.0)
    upper = quantile(diffs, 1.0 - alpha / 2.0)
    return (lower, upper)


def paired_bootstrap_ci(
    treatment: Sequence[float],
    control: Sequence[float],
    n_resamples: int = 10_000,
    confidence: float = 0.95,
    seed: int = 42,
) -> tuple[float, float]:
    """
    Bootstrap CI for the mean of per-item paired differences
    (treatment[i] - control[i]).

    Use when the two arms are evaluated on the SAME items (e.g. the
    same 50 IFEval tasks under naive vs evolved prompts); pairing
    removes item-difficulty variance and is more powerful than the
    unpaired interval.
    """

    if len(treatment) != len(control):
        raise ValueError(
            "paired bootstrap requires equal-length groups "
            f"({len(treatment)} vs {len(control)})"
        )
    if not treatment:
        raise ValueError("paired groups must be non-empty")

    diffs = [t - c for t, c in zip(treatment, control)]
    return bootstrap_ci(
        diffs,
        statistic=mean,
        n_resamples=n_resamples,
        confidence=confidence,
        seed=seed,
    )


def wilson_ci(
    successes: int,
    trials: int,
    confidence: float = 0.95,
) -> tuple[float, float]:
    """
    Wilson score interval for a binomial proportion.

    Preferred over the normal-approximation interval because it stays
    sane near 0 and 1 (exactly where prompt-strict pass rates live) and
    never leaves [0, 1].
    """

    if trials < 1:
        raise ValueError(f"trials must be >= 1, got {trials}")
    if not 0 <= successes <= trials:
        raise ValueError(
            f"successes must be in [0, trials], got {successes}/{trials}"
        )
    if not 0.0 < confidence < 1.0:
        raise ValueError(
            f"confidence must be in (0, 1), got {confidence}"
        )

    # z for the two-sided interval. Hard-coded for the common levels so
    # there is no statistics.NormalDist dependency edge case; 1.96 is
    # exact enough for 95%.
    z_by_confidence = {
        0.90: 1.6448536269514722,
        0.95: 1.959963984540054,
        0.99: 2.5758293035489004,
    }
    if confidence in z_by_confidence:
        z = z_by_confidence[confidence]
    else:
        # Inverse-CDF via the normal quantile approximation
        # (Acklam's rational approximation is overkill here; use
        # statistics.NormalDist which is stdlib since 3.8).
        from statistics import NormalDist

        z = NormalDist().inv_cdf(1.0 - (1.0 - confidence) / 2.0)

    n = float(trials)
    p_hat = successes / n
    z2 = z * z

    denominator = 1.0 + z2 / n
    center = (p_hat + z2 / (2.0 * n)) / denominator
    margin = (
        z
        * math.sqrt(
            (p_hat * (1.0 - p_hat) / n) + z2 / (4.0 * n * n)
        )
        / denominator
    )

    lower = max(0.0, center - margin)
    upper = min(1.0, center + margin)
    return (lower, upper)


def winsorize(values: Sequence[float], clip: float = 0.05) -> list[float]:
    """
    Winsorize both tails at ``clip`` fraction (used for latency
    outlier robustness, never for primary scores).
    """

    if not values:
        raise ValueError("winsorize() requires at least one value")
    if not 0.0 <= clip < 0.5:
        raise ValueError(f"clip must be in [0, 0.5), got {clip}")

    low = quantile(values, clip)
    high = quantile(values, 1.0 - clip)
    return [min(max(v, low), high) for v in values]
