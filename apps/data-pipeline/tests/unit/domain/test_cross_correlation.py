"""Unit tests for lag cross-correlation analysis between multivariate telemetry series."""

from __future__ import annotations

import math

import pytest

from data_pipeline.domain.rules import compute_cross_correlation_lags

pytestmark = pytest.mark.unit


def test_cross_correlation_recovers_exact_positive_leading_lag() -> None:
    # Signal B equals Signal A delayed by +3 minutes (A leads B by 3 steps)
    series_a: list[float | None] = [math.sin(i * 0.4) for i in range(50)]
    series_b: list[float | None] = [None, None, None] + series_a[:-3]

    best_lag, best_r, zero_r, valid_pairs = compute_cross_correlation_lags(
        series_a, series_b, max_lag=8
    )

    assert best_lag == 3
    assert best_r == pytest.approx(1.0, abs=1e-9)
    assert abs(zero_r) < 0.8
    assert valid_pairs == 47


def test_cross_correlation_recovers_exact_negative_lag_with_missing_holes() -> None:
    # Signal A is delayed behind B by 2 steps (best_lag == -2)
    series_b: list[float | None] = [math.cos(i * 0.35) for i in range(45)]
    series_a: list[float | None] = [None, None] + series_b[:-2]
    series_a[15] = math.nan
    series_b[20] = None

    best_lag, best_r, _, valid_pairs = compute_cross_correlation_lags(series_a, series_b, max_lag=6)

    assert best_lag == -2
    assert best_r == pytest.approx(1.0, abs=1e-9)
    assert valid_pairs == 41


def test_cross_correlation_constant_series_returns_zero_safely() -> None:
    series_a: list[float | None] = [5.0] * 20
    series_b: list[float | None] = [float(i) for i in range(20)]
    best_lag, best_r, zero_r, _ = compute_cross_correlation_lags(series_a, series_b, max_lag=4)
    assert best_lag == 0
    assert best_r == 0.0
    assert zero_r == 0.0
