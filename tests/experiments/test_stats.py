"""Tests for the stdlib statistics module (experiments/stats.py).

Pins numerical correctness against hand-computed values and
determinism of the seeded bootstrap routines.
"""

from __future__ import annotations

import math

import pytest

from evoagent.experiments.stats import (
    bootstrap_ci,
    bootstrap_diff_ci,
    mean,
    median,
    paired_bootstrap_ci,
    quantile,
    quantiles,
    stdev,
    summary,
    winsorize,
)


class TestDescriptive:
    def test_mean_basic(self):
        assert mean([1.0, 2.0, 3.0, 4.0]) == 2.5

    def test_mean_empty_raises(self):
        with pytest.raises(ValueError):
            mean([])

    def test_median_odd_even(self):
        assert median([3.0, 1.0, 2.0]) == 2.0
        assert median([4.0, 1.0, 2.0, 3.0]) == 2.5

    def test_median_empty_raises(self):
        with pytest.raises(ValueError):
            median([])

    def test_stdev_sample_definition(self):
        # sample stdev of [2,4,4,4,5,5,7,9] is 2.13809...
        values = [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]
        assert math.isclose(stdev(values), 2.138089935299395)

    def test_stdev_single_value_is_zero(self):
        assert stdev([5.0]) == 0.0

    def test_stdev_empty_raises(self):
        with pytest.raises(ValueError):
            stdev([])

    def test_quantile_endpoints_and_midpoints(self):
        values = [1.0, 2.0, 3.0, 4.0, 5.0]
        assert quantile(values, 0.0) == 1.0
        assert quantile(values, 1.0) == 5.0
        assert quantile(values, 0.5) == 3.0
        assert quantile(values, 0.25) == 2.0
        assert quantile(values, 0.75) == 4.0

    def test_quantile_r7_interpolation(self):
        # position = 0.25 * (7-1) = 1.5 -> 2 + 0.5*(3-2) = 2.5
        assert quantile([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0], 0.25) == 2.5

    def test_quantile_single_value(self):
        assert quantile([7.0], 0.3) == 7.0

    def test_quantile_invalid_q_raises(self):
        with pytest.raises(ValueError):
            quantile([1.0, 2.0], 1.5)

    def test_quantiles_vector(self):
        values = [1.0, 2.0, 3.0, 4.0, 5.0]
        assert quantiles(values, [0.0, 0.5, 1.0]) == [1.0, 3.0, 5.0]

    def test_summary_keys_and_values(self):
        s = summary([1.0, 2.0, 3.0, 4.0])
        assert s["n"] == 4
        assert s["mean"] == 2.5
        assert s["median"] == 2.5
        assert s["min"] == 1.0
        assert s["max"] == 4.0
        assert s["q25"] == 1.75
        assert s["q75"] == 3.25

    def test_summary_empty_raises(self):
        with pytest.raises(ValueError):
            summary([])


class TestBootstrap:
    def test_bootstrap_ci_deterministic(self):
        values = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
        first = bootstrap_ci(values, seed=7, n_resamples=500)
        second = bootstrap_ci(values, seed=7, n_resamples=500)
        assert first == second

    def test_bootstrap_ci_brackets_sample_mean(self):
        values = [0.2, 0.4, 0.6, 0.8, 1.0]
        low, high = bootstrap_ci(
            values, confidence=0.95, n_resamples=2000, seed=42
        )
        sample_mean = mean(values)
        assert low <= sample_mean <= high

    def test_bootstrap_ci_wider_for_more_variable_data(self):
        tight = [0.5] * 20
        spread = [0.1, 0.9] * 10
        t_low, t_high = bootstrap_ci(tight, seed=1, n_resamples=1000)
        s_low, s_high = bootstrap_ci(spread, seed=1, n_resamples=1000)
        assert (t_high - t_low) < (s_high - s_low)

    def test_bootstrap_diff_ci_detects_clear_separation(self):
        treatment = [0.8, 0.85, 0.9, 0.88, 0.92]
        control = [0.2, 0.25, 0.3, 0.22, 0.28]
        low, high = bootstrap_diff_ci(
            treatment, control, n_resamples=2000, seed=42
        )
        assert low > 0.0  # the plan's primary-claim criterion

    def test_bootstrap_diff_ci_straddles_zero_for_identical_groups(self):
        group = [0.4, 0.5, 0.6, 0.55, 0.45]
        low, high = bootstrap_diff_ci(
            group, list(group), n_resamples=2000, seed=42
        )
        assert low <= 0.0 <= high

    def test_paired_bootstrap_ci_narrower_than_unpaired(self):
        # Same-item pairing: item difficulty cancels.
        treatment = [0.9, 0.3, 0.7, 0.5, 0.8]
        control = [0.1, 0.1, 0.3, 0.2, 0.4]
        p_low, p_high = paired_bootstrap_ci(
            treatment, control, n_resamples=2000, seed=42
        )
        u_low, u_high = bootstrap_diff_ci(
            treatment, control, n_resamples=2000, seed=42
        )
        assert (p_high - p_low) <= (u_high - u_low)

    def test_paired_bootstrap_length_mismatch_raises(self):
        with pytest.raises(ValueError):
            paired_bootstrap_ci([0.1, 0.2], [0.1], seed=1)

    def test_bootstrap_invalid_confidence_raises(self):
        with pytest.raises(ValueError):
            bootstrap_ci([1.0, 2.0], confidence=1.0)

    def test_bootstrap_empty_raises(self):
        with pytest.raises(ValueError):
            bootstrap_ci([])

    def test_bootstrap_n_resamples_respected(self):
        values = [0.1, 0.5, 0.9]
        with pytest.raises(ValueError):
            bootstrap_ci(values, n_resamples=0)


class TestWinsorize:
    def test_winsorize_clips_tails(self):
        values = [1.0] * 10 + [100.0]
        w = winsorize(values, clip=0.1)
        assert max(w) < 100.0
        assert min(w) == 1.0

    def test_winsorize_preserves_length(self):
        values = [3.0, 1.0, 2.0]
        assert len(winsorize(values)) == 3

    def test_winsorize_invalid_clip_raises(self):
        with pytest.raises(ValueError):
            winsorize([1.0, 2.0], clip=0.6)

    def test_winsorize_empty_raises(self):
        with pytest.raises(ValueError):
            winsorize([])


class TestWilson:
    def test_wilson_50_of_100(self):
        from evoagent.experiments.stats import wilson_ci

        low, high = wilson_ci(50, 100)
        assert 0.40 < low < 0.50
        assert 0.50 < high < 0.60
        assert low < 0.5 < high

    def test_wilson_extremes_stay_in_unit_interval(self):
        from evoagent.experiments.stats import wilson_ci

        low0, high0 = wilson_ci(0, 10)
        assert low0 == 0.0
        assert 0.0 < high0 < 1.0

        low1, high1 = wilson_ci(10, 10)
        assert 0.0 < low1 < 1.0
        assert math.isclose(high1, 1.0, abs_tol=1e-9)

    def test_wilson_wider_for_smaller_n(self):
        from evoagent.experiments.stats import wilson_ci

        _, h_big = wilson_ci(50, 100)
        _, h_small = wilson_ci(5, 10)
        assert (h_small - wilson_ci(5, 10)[0]) > (h_big - wilson_ci(50, 100)[0])

    def test_wilson_deterministic(self):
        from evoagent.experiments.stats import wilson_ci

        assert wilson_ci(30, 40) == wilson_ci(30, 40)

    def test_wilson_invalid_inputs_raise(self):
        from evoagent.experiments.stats import wilson_ci

        with pytest.raises(ValueError):
            wilson_ci(0, 0)
        with pytest.raises(ValueError):
            wilson_ci(11, 10)
        with pytest.raises(ValueError):
            wilson_ci(-1, 10)
        with pytest.raises(ValueError):
            wilson_ci(5, 10, confidence=1.0)

    def test_wilson_known_reference(self):
        from evoagent.experiments.stats import wilson_ci

        # Hand-computed Wilson interval for 7/10 at 95%:
        # p̂=0.7, z=1.959964, denom=1.384146,
        # center=0.644503, margin=0.247713 -> (0.3968, 0.8922).
        low, high = wilson_ci(7, 10, confidence=0.95)
        assert math.isclose(low, 0.396778, abs_tol=1e-5)
        assert math.isclose(high, 0.892209, abs_tol=1e-5)
