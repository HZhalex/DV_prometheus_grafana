"""Unit tests for Run-Length Encoding (RLE) missingness gap analysis."""

from __future__ import annotations

import math

import pytest

from data_pipeline.domain.entities import TelemetryRow
from data_pipeline.domain.rules import compute_missingness_rle

pytestmark = pytest.mark.unit


def test_missingness_rle_groups_contiguous_nan_and_none_runs() -> None:
    base = 1780185600
    vals = [math.nan, 0.0, None, math.nan, None, 1.2, None]
    rows = [TelemetryRow(base + 60 * i, {"django_5xx_rate": v}) for i, v in enumerate(vals)]

    total, runs = compute_missingness_rle(rows, "django_5xx_rate")

    assert total == 5
    assert len(runs) == 3
    assert runs[0].length_minutes == 1
    assert runs[0].start_ts_sec == base
    assert runs[1].length_minutes == 3
    assert runs[1].start_ts_sec == base + 120
    assert runs[1].end_ts_sec == base + 240
    assert runs[2].length_minutes == 1
    assert runs[2].end_ts_sec == base + 360


def test_missingness_rle_returns_empty_runs_when_no_missing_values() -> None:
    rows = [TelemetryRow(1000 + 60 * i, {"cpu_utilization": 20.0 + i}) for i in range(5)]
    total, runs = compute_missingness_rle(rows, "cpu_utilization")
    assert total == 0
    assert runs == []
