"""Boundary Value Analysis tests for timestamp integrity and physical bounds."""

from __future__ import annotations

import math

import pytest

from data_pipeline.domain.entities import TelemetryContract, TelemetryRow
from data_pipeline.domain.rules import (
    check_timestamp_integrity,
    compute_derived_metrics,
    validate_physical_bounds,
)

pytestmark = pytest.mark.unit


def test_timestamp_integrity_regular_60s_sequence_returns_zero_errors() -> None:
    timestamps = [1780185600 + 60 * i for i in range(10)]
    dups, gaps = check_timestamp_integrity(timestamps, expected_step_sec=60)
    assert dups == 0
    assert gaps == 0


def test_timestamp_integrity_detects_duplicates_and_missing_minute_gaps() -> None:
    timestamps = [1000, 1060, 1060, 1180]
    dups, gaps = check_timestamp_integrity(timestamps, expected_step_sec=60)
    assert dups == 1
    assert gaps == 2  # (1060-1060=0) and (1180-1060=120)


def test_physical_bounds_accepts_exact_min_max_and_preserves_nan(
    sample_contract: TelemetryContract,
) -> None:
    rows = [
        TelemetryRow(
            timestamp_utc_sec=1780185600,
            values={
                "django_rps": 0.0,
                "django_5xx_rate": math.nan,
                "cpu_utilization": 0.0,
                "celery_queue_depth": 0.0,
            },
        ),
        TelemetryRow(
            timestamp_utc_sec=1780185660,
            values={
                "django_rps": 250.5,
                "django_5xx_rate": None,
                "cpu_utilization": 100.0,
                "celery_queue_depth": 5000.0,
            },
        ),
    ]
    valid, violations = validate_physical_bounds(rows, sample_contract.raw_metrics)
    assert len(valid) == 2
    assert violations == []
    # ADR-003: NaN and None MUST remain None, never imputed to 0.0
    assert valid[0].values["django_5xx_rate"] is None
    assert valid[1].values["django_5xx_rate"] is None


def test_physical_bounds_quarantines_negative_above_max_and_infinite_values(
    sample_contract: TelemetryContract,
) -> None:
    rows = [
        TelemetryRow(
            1780185600,
            {
                "django_rps": -0.001,
                "django_5xx_rate": 0.0,
                "cpu_utilization": 20.0,
                "celery_queue_depth": 10.0,
            },
        ),
        TelemetryRow(
            1780185660,
            {
                "django_rps": 100.0,
                "django_5xx_rate": 0.0,
                "cpu_utilization": 100.001,
                "celery_queue_depth": 10.0,
            },
        ),
        TelemetryRow(
            1780185720,
            {
                "django_rps": 100.0,
                "django_5xx_rate": math.inf,
                "cpu_utilization": 50.0,
                "celery_queue_depth": 10.0,
            },
        ),
    ]
    valid, violations = validate_physical_bounds(rows, sample_contract.raw_metrics)
    assert valid == []
    assert len(violations) == 3
    assert violations[0].reason == "below_min:0.0"
    assert violations[1].reason == "above_max:100.0"
    assert violations[2].reason == "infinite"


def test_derived_metrics_preserves_none_when_5xx_missing_and_clamps_zero_rps() -> None:
    row_missing = TelemetryRow(1000, {"django_rps": 100.0, "django_5xx_rate": None})
    derived_missing = compute_derived_metrics(row_missing)
    assert derived_missing["django_5xx_error_ratio_pct"] is None

    row_valid = TelemetryRow(
        1060,
        {
            "django_rps": 200.0,
            "django_5xx_rate": 4.0,
            "network_rx_bytes_per_sec": 1000.0,
            "network_tx_bytes_per_sec": 2500.0,
            "celery_queue_depth": 500.0,
        },
    )
    derived_valid = compute_derived_metrics(row_valid, prev_celery_depth=350.0)
    assert derived_valid["django_5xx_error_ratio_pct"] == pytest.approx(2.0)
    assert derived_valid["network_total_bytes_per_sec"] == pytest.approx(3500.0)
    assert derived_valid["celery_backlog_delta"] == pytest.approx(150.0)
