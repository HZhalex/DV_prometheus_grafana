"""Unit tests for OpenMetrics 1.0 serialization and Prometheus API reconciliation."""

from __future__ import annotations

import math

import pytest

from data_pipeline.domain.entities import TelemetryContract, TelemetryRow
from data_pipeline.domain.rules import (
    format_openmetrics_derived,
    format_openmetrics_raw,
    reconcile_series,
)

pytestmark = pytest.mark.unit


def test_openmetrics_raw_omits_nan_emits_gauge_and_ends_with_eof(
    sample_contract: TelemetryContract,
) -> None:
    rows = [
        TelemetryRow(
            1780185600,
            {
                "django_rps": 100.5,
                "django_5xx_rate": math.nan,
                "cpu_utilization": 25.0,
                "celery_queue_depth": 1200.0,
            },
        ),
        TelemetryRow(
            1780185660,
            {
                "django_rps": 110.0,
                "django_5xx_rate": 0.0,
                "cpu_utilization": 26.5,
                "celery_queue_depth": 1250.0,
            },
        ),
    ]

    lines, emitted, omitted = format_openmetrics_raw(
        rows, sample_contract.raw_metrics, source_mode="historical_backfill"
    )

    # 2 rows * 4 metrics = 8 total cells; 1 NaN omitted -> 7 emitted
    assert emitted == 7
    assert omitted == 1
    assert lines[-1] == "# EOF"
    assert "# TYPE prod_django_http_5xx_responses_per_second gauge" in lines
    expected_line = (
        'prod_django_http_5xx_responses_per_second{signal="error",'
        'source_mode="historical_backfill",subsystem="django",tier="app"} 0.0 1780185660'
    )
    assert not any("1780185600" in ln and "http_5xx" in ln for ln in lines)
    assert any(ln == expected_line for ln in lines)


def test_openmetrics_derived_emits_missing_flag_1_for_nan_and_0_for_observed(
    sample_contract: TelemetryContract,
) -> None:
    rows = [
        TelemetryRow(
            1780185600,
            {
                "django_rps": 100.0,
                "django_5xx_rate": None,
                "cpu_utilization": 20.0,
                "celery_queue_depth": 10.0,
            },
        )
    ]
    lines, emitted = format_openmetrics_derived(
        rows, sample_contract.raw_metrics, scores_by_metric={}, source_mode="historical_backfill"
    )
    assert emitted == 4
    assert lines[-1] == "# EOF"
    assert any(
        'source_column="django_5xx_rate"' in ln and ln.endswith(" 1 1780185600") for ln in lines
    )
    assert any('source_column="django_rps"' in ln and ln.endswith(" 0 1780185600") for ln in lines)


def test_reconcile_series_passes_on_exact_match_and_fails_on_drift_or_count_mismatch() -> None:
    expected = {1000: 10.0, 1060: 20.0}
    actual_ok = {1000: 10.0, 1060: 20.0 + 1e-8}
    res_ok = reconcile_series(
        expected,
        actual_ok,
        metric="cpu_utilization",
        prometheus_name="prod_cpu_utilization_percent",
        max_abs_diff_tol=1e-6,
    )
    assert res_ok.passed is True
    assert res_ok.missing_timestamps == 0
    assert res_ok.extra_timestamps == 0

    # Simulate illicit fillna(0) injecting an extra timestamp into Prometheus
    actual_extra = {1000: 10.0, 1060: 20.0, 1120: 0.0}
    res_extra = reconcile_series(
        expected,
        actual_extra,
        metric="django_5xx_rate",
        prometheus_name="prod_django_http_5xx_responses_per_second",
        max_abs_diff_tol=1e-6,
    )
    assert res_extra.passed is False
    assert res_extra.extra_timestamps == 1

    # Simulate float error exceeding tolerance
    actual_drift = {1000: 10.0, 1060: 20.01}
    res_drift = reconcile_series(
        expected,
        actual_drift,
        metric="cpu_utilization",
        prometheus_name="prod_cpu_utilization_percent",
        max_abs_diff_tol=1e-6,
    )
    assert res_drift.passed is False
    assert res_drift.max_abs_diff == pytest.approx(0.01)
