"""Unit tests for Rolling Z-score and Rolling Robust MAD-Z anomaly detectors."""

from __future__ import annotations

import math

import pytest

from data_pipeline.domain.rules import (
    compute_rolling_robust_mad,
    compute_rolling_zscore,
)

pytestmark = pytest.mark.unit


def test_rolling_detectors_constant_series_returns_zero_without_division_error() -> None:
    series: list[float | None] = [20.0] * 25
    z_scores = compute_rolling_zscore(series, window=15, min_periods=5)
    mad_scores = compute_rolling_robust_mad(series, window=15, min_periods=5)

    assert all(s is None for s in z_scores[:4])
    assert all(s == 0.0 for s in z_scores[4:])
    assert all(s is None for s in mad_scores[:4])
    assert all(s == 0.0 for s in mad_scores[4:])


def test_rolling_detectors_flag_injected_spike_and_preserve_nan_positions() -> None:
    # Mild oscillation around 10.0, NaN at index 10, extreme spike at index 20
    series: list[float | None] = [10.0 + (i % 3 - 1) * 0.5 for i in range(25)]
    series[10] = math.nan
    series[20] = 95.0

    z_scores = compute_rolling_zscore(series, window=20, min_periods=5)
    mad_scores = compute_rolling_robust_mad(series, window=20, min_periods=5)

    assert z_scores[10] is None
    assert mad_scores[10] is None
    assert z_scores[20] is not None and z_scores[20] > 3.5
    assert mad_scores[20] is not None and mad_scores[20] > 10.0


def test_robust_mad_resists_masking_on_adjacent_secondary_spike() -> None:
    # Two consecutive spikes: huge spike at 20, strong secondary spike at 21
    series: list[float | None] = [10.0 + (i % 2) * 0.2 for i in range(25)]
    series[20] = 500.0
    series[21] = 25.0

    z_scores = compute_rolling_zscore(series, window=20, min_periods=5)
    mad_scores = compute_rolling_robust_mad(series, window=20, min_periods=5)

    # Standard Z-score suffers masking from the 500.0 spike; Robust MAD still catches 25.0 strongly
    assert z_scores[21] is not None and z_scores[21] < 1.0
    assert mad_scores[21] is not None and mad_scores[21] > 10.0
