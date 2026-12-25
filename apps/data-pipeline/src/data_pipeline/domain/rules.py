"""Pure domain rules: physical bounds, RLE missingness, rolling detectors, and OpenMetrics.

All functions in this module are deterministic, side-effect-free, and rely strictly
on the Python 3.12 standard library (ADR-001).
"""

from __future__ import annotations

import bisect
import math
from collections import deque

from data_pipeline.domain.entities import (
    MetricReconciliationResult,
    MetricSpec,
    MissingGapRun,
    QuarantineViolation,
    TelemetryRow,
)

_MIN_PEARSON_PAIRS = 3
_CANDIDATE_FLAG_IDX = 2


def is_missing(value: float | None) -> bool:
    """Return whether a numeric telemetry cell is missing (``None`` or ``NaN``).

    Args:
        value: Optional floating-point measurement.

    Returns:
        ``True`` if ``value`` is ``None`` or IEEE-754 ``NaN``.
    """
    return value is None or math.isnan(value)


def _as_valid_float(value: float | None) -> float | None:
    """Narrow an optional float to ``None`` if missing, or a clean ``float`` otherwise.

    Args:
        value: Optional numeric measurement.

    Returns:
        ``None`` when ``value`` is ``None`` or ``NaN``, else ``float(value)``.
    """
    if value is None or math.isnan(value):
        return None
    return float(value)


def check_timestamp_integrity(
    timestamps_sec: list[int],
    expected_step_sec: int,
) -> tuple[int, int]:
    """Count duplicate timestamps and step-interval gaps on an ordered timestamp sequence.

    Args:
        timestamps_sec: Ordered list of UTC Unix epoch seconds.
        expected_step_sec: Expected interval between adjacent rows in seconds.

    Returns:
        Tuple of ``(duplicate_count, non_step_gap_count)``.
    """
    if not timestamps_sec:
        return 0, 0
    seen: set[int] = set()
    duplicates = 0
    gaps = 0
    prev: int | None = None
    for ts in timestamps_sec:
        if ts in seen:
            duplicates += 1
        seen.add(ts)
        if prev is not None and (ts - prev) != expected_step_sec:
            gaps += 1
        prev = ts
    return duplicates, gaps


def validate_physical_bounds(
    rows: list[TelemetryRow],
    metrics: tuple[MetricSpec, ...],
) -> tuple[list[TelemetryRow], list[QuarantineViolation]]:
    """Validate every observation against contract physical bounds without imputing ``NaN``.

    Rows with one or more out-of-bounds numeric values are isolated into quarantine
    violations, while missing (``None``/``NaN``) cells are preserved intact per ADR-003.

    Args:
        rows: Ordered raw Bronze telemetry rows.
        metrics: Contract specifications defining physical bounds.

    Returns:
        Tuple of ``(valid_silver_rows, quarantine_violations)``.
    """
    valid_rows: list[TelemetryRow] = []
    violations: list[QuarantineViolation] = []
    for row in rows:
        row_violations = _check_row_bounds(row, metrics)
        if row_violations:
            violations.extend(row_violations)
        else:
            cleaned_vals = {
                spec.source_column: _as_valid_float(row.values.get(spec.source_column))
                for spec in metrics
            }
            valid_rows.append(
                TelemetryRow(timestamp_utc_sec=row.timestamp_utc_sec, values=cleaned_vals)
            )
    return valid_rows, violations


def _check_row_bounds(
    row: TelemetryRow,
    metrics: tuple[MetricSpec, ...],
) -> list[QuarantineViolation]:
    """Check a single row against all metric physical bounds.

    Args:
        row: Telemetry row to inspect.
        metrics: Tuple of metric contracts.

    Returns:
        List of violations found on this row (empty when valid).
    """
    found: list[QuarantineViolation] = []
    for spec in metrics:
        val = _as_valid_float(row.values.get(spec.source_column))
        if val is None:
            continue
        if math.isinf(val):
            found.append(
                QuarantineViolation(row.timestamp_utc_sec, spec.source_column, val, "infinite")
            )
            continue
        bounds = spec.physical_bounds
        if val < bounds.min_val:
            found.append(
                QuarantineViolation(
                    row.timestamp_utc_sec,
                    spec.source_column,
                    val,
                    f"below_min:{bounds.min_val}",
                )
            )
        elif bounds.max_val is not None and val > bounds.max_val:
            found.append(
                QuarantineViolation(
                    row.timestamp_utc_sec,
                    spec.source_column,
                    val,
                    f"above_max:{bounds.max_val}",
                )
            )
    return found


def compute_missingness_rle(
    rows: list[TelemetryRow],
    metric: str,
) -> tuple[int, list[MissingGapRun]]:
    """Run-Length Encode contiguous missing (``NaN``) intervals for one metric.

    Args:
        rows: Ordered telemetry rows.
        metric: Source column name to inspect.

    Returns:
        Tuple of ``(total_missing_count, list_of_contiguous_gap_runs)``.
    """
    total_missing = 0
    runs: list[MissingGapRun] = []
    run_start: int | None = None
    run_end: int | None = None
    run_len = 0

    for row in rows:
        if is_missing(row.values.get(metric)):
            total_missing += 1
            if run_start is None:
                run_start = row.timestamp_utc_sec
            run_end = row.timestamp_utc_sec
            run_len += 1
        elif run_start is not None and run_end is not None:
            runs.append(MissingGapRun(metric, run_start, run_end, run_len))
            run_start = None
            run_end = None
            run_len = 0

    if run_start is not None and run_end is not None:
        runs.append(MissingGapRun(metric, run_start, run_end, run_len))
    return total_missing, runs


def compute_derived_metrics(
    row: TelemetryRow,
    prev_celery_depth: float | None = None,
) -> dict[str, float | None]:
    """Compute clean derived analytical indicators for one row without filling missing inputs.

    Args:
        row: Validated Silver telemetry row.
        prev_celery_depth: Previous minute's ``celery_queue_depth`` for backlog delta.

    Returns:
        Dictionary of derived numeric values (``None`` whenever a required operand is missing).
    """
    rps = _as_valid_float(row.values.get("django_rps"))
    err_5xx = _as_valid_float(row.values.get("django_5xx_rate"))
    error_ratio_pct: float | None = None
    if rps is not None and err_5xx is not None:
        error_ratio_pct = 100.0 * err_5xx / max(rps, 1e-6)

    rx = _as_valid_float(row.values.get("network_rx_bytes_per_sec"))
    tx = _as_valid_float(row.values.get("network_tx_bytes_per_sec"))
    net_total: float | None = (rx + tx) if (rx is not None and tx is not None) else None

    depth = _as_valid_float(row.values.get("celery_queue_depth"))
    prev_depth = _as_valid_float(prev_celery_depth)
    backlog_delta: float | None = (
        (depth - prev_depth) if (depth is not None and prev_depth is not None) else None
    )

    return {
        "django_5xx_error_ratio_pct": error_ratio_pct,
        "network_total_bytes_per_sec": net_total,
        "celery_backlog_delta": backlog_delta,
    }


def compute_rolling_zscore(
    values: list[float | None],
    window: int,
    min_periods: int,
    eps: float = 1e-9,
) -> list[float | None]:
    """Compute causal rolling Z-score ``(x - mean) / std`` using an O(N) sliding window.

    Handles missing (``None``/``NaN``) observations cleanly without imputation and
    returns ``0.0`` when the rolling standard deviation is below ``eps``.

    Args:
        values: Ordered series of optional float observations.
        window: Trailing window length (inclusive of current observation).
        min_periods: Minimum non-null points inside the window required to emit a score.
        eps: Floor guarding against division by zero on constant windows.

    Returns:
        List aligned with ``values`` containing Z-scores or ``None``.
    """
    buf: deque[float | None] = deque()
    running_sum = 0.0
    running_sq_sum = 0.0
    valid_count = 0
    scores: list[float | None] = []

    for raw_val in values:
        clean_val = _as_valid_float(raw_val)
        buf.append(clean_val)
        if clean_val is not None:
            running_sum += clean_val
            running_sq_sum += clean_val * clean_val
            valid_count += 1
        if len(buf) > window:
            dropped = buf.popleft()
            if dropped is not None:
                running_sum -= dropped
                running_sq_sum -= dropped * dropped
                valid_count -= 1

        if clean_val is None or valid_count < min_periods:
            scores.append(None)
            continue
        mean = running_sum / valid_count
        variance = max((running_sq_sum / valid_count) - (mean * mean), 0.0)
        std = math.sqrt(variance)
        scores.append(0.0 if std <= eps else (clean_val - mean) / std)
    return scores


def _sorted_median(sorted_vals: list[float]) -> float:
    """Compute exact median of a non-empty sorted list in O(1) time.

    Args:
        sorted_vals: Pre-sorted non-empty list of floats.

    Returns:
        Median value.
    """
    n = len(sorted_vals)
    mid = n // 2
    if n % 2 == 1:
        return sorted_vals[mid]
    return 0.5 * (sorted_vals[mid - 1] + sorted_vals[mid])


def compute_rolling_robust_mad(
    values: list[float | None],
    window: int,
    min_periods: int,
    scale_factor: float = 1.4826,
    eps: float = 1e-9,
) -> list[float | None]:
    """Compute causal rolling Robust MAD-Z score ``(x - median) / (scale_factor * MAD)``.

    Uses a ``bisect``-maintained sorted trailing window to compute exact rolling
    medians and median absolute deviations without third-party dependencies.

    Args:
        values: Ordered series of optional float observations.
        window: Trailing window size (inclusive of current observation).
        min_periods: Minimum non-null observations required to emit a score.
        scale_factor: Gaussian consistency constant (``1.4826``).
        eps: Numerical floor preventing division by zero when ``MAD == 0``.

    Returns:
        List aligned with ``values`` containing Robust MAD-Z scores or ``None``.
    """
    buf: deque[float | None] = deque()
    sorted_win: list[float] = []
    scores: list[float | None] = []

    for raw_val in values:
        clean_val = _as_valid_float(raw_val)
        buf.append(clean_val)
        if clean_val is not None:
            bisect.insort(sorted_win, clean_val)
        if len(buf) > window:
            dropped = buf.popleft()
            if dropped is not None:
                idx = bisect.bisect_left(sorted_win, dropped)
                sorted_win.pop(idx)

        if clean_val is None or len(sorted_win) < min_periods:
            scores.append(None)
            continue

        med = _sorted_median(sorted_win)
        abs_devs = sorted(abs(v - med) for v in sorted_win)
        mad = _sorted_median(abs_devs)
        denom = scale_factor * mad
        if denom <= eps:
            scores.append(
                0.0 if abs(clean_val - med) <= eps else math.copysign(10.0, clean_val - med)
            )
        else:
            scores.append((clean_val - med) / denom)
    return scores


def _pearson_on_pairs(xs: list[float], ys: list[float], eps: float = 1e-12) -> float:
    """Compute exact Pearson correlation coefficient on equal-length non-null lists.

    Args:
        xs: First numeric series.
        ys: Second numeric series.
        eps: Variance floor returning ``0.0`` for constant series.

    Returns:
        Pearson ``r`` in ``[-1.0, 1.0]``, or ``0.0`` when fewer than 3 pairs or zero variance.
    """
    n = len(xs)
    if n < _MIN_PEARSON_PAIRS:
        return 0.0
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    cov = 0.0
    var_x = 0.0
    var_y = 0.0
    for x_val, y_val in zip(xs, ys, strict=True):
        dx = x_val - mean_x
        dy = y_val - mean_y
        cov += dx * dy
        var_x += dx * dx
        var_y += dy * dy
    denom = math.sqrt(var_x * var_y)
    return 0.0 if denom <= eps else max(-1.0, min(1.0, cov / denom))


def compute_cross_correlation_lags(
    series_a: list[float | None],
    series_b: list[float | None],
    max_lag: int,
) -> tuple[int, float, float, int]:
    """Find the lag maximizing ``|Pearson r|`` between ``series_a`` and ``series_b``.

    A positive lag ``k > 0`` aligns ``series_a[t]`` with ``series_b[t + k]``, meaning
    changes in ``series_a`` precede changes in ``series_b`` by ``k`` steps.

    Args:
        series_a: Reference series (same length as ``series_b``).
        series_b: Comparison series.
        max_lag: Maximum lag magnitude in steps (inclusive).

    Returns:
        Tuple of ``(best_lag, best_corr, zero_lag_corr, valid_pairs_at_best_lag)``.
    """
    n = min(len(series_a), len(series_b))
    best_lag = 0
    best_corr = 0.0
    zero_corr = 0.0
    best_pairs = 0

    for lag in range(-max_lag, max_lag + 1):
        xs: list[float] = []
        ys: list[float] = []
        start_a = max(0, -lag)
        end_a = min(n, n - lag)
        for idx_a in range(start_a, end_a):
            val_a = _as_valid_float(series_a[idx_a])
            val_b = _as_valid_float(series_b[idx_a + lag])
            if val_a is not None and val_b is not None:
                xs.append(val_a)
                ys.append(val_b)
        corr = _pearson_on_pairs(xs, ys)
        if lag == 0:
            zero_corr = corr
        if abs(corr) > abs(best_corr) or (abs(corr) == abs(best_corr) and abs(lag) < abs(best_lag)):
            best_lag = lag
            best_corr = corr
            best_pairs = len(xs)
    return best_lag, best_corr, zero_corr, best_pairs


def _format_labels(labels: dict[str, str]) -> str:
    """Format a deterministic OpenMetrics label set sorted alphabetically by key.

    Args:
        labels: Mapping of label key to string value.

    Returns:
        OpenMetrics label block ``{k1="v1",k2="v2"}``.
    """
    parts = [f'{key}="{val}"' for key, val in sorted(labels.items())]
    return "{" + ",".join(parts) + "}"


def _format_float(value: float) -> str:
    """Render a finite float compactly for OpenMetrics exposition.

    Args:
        value: Finite floating-point value.

    Returns:
        Full-precision string representation preserving round-trip equality.
    """
    return repr(float(value))


def format_openmetrics_raw(
    rows: list[TelemetryRow],
    metrics: tuple[MetricSpec, ...],
    source_mode: str,
) -> tuple[list[str], int, int]:
    """Serialize validated Silver rows into strict OpenMetrics 1.0 format.

    Enforces ADR-003 (omits ``NaN`` samples rather than substituting zero) and ADR-004
    (emits ``# TYPE ... gauge`` for all 10 pre-aggregated metrics).

    Args:
        rows: Ordered validated Silver telemetry rows.
        metrics: Tuple of the 10 raw metric contracts.
        source_mode: Canonical ``source_mode`` label (e.g. ``"historical_backfill"``).

    Returns:
        Tuple of ``(openmetrics_lines, emitted_samples, omitted_nan_samples)``.
    """
    lines: list[str] = []
    emitted = 0
    omitted = 0

    for spec in metrics:
        lines.append(f"# HELP {spec.prometheus_name} {spec.help_text}")
        lines.append(f"# TYPE {spec.prometheus_name} {spec.prometheus_type}")
        label_str = _format_labels({**spec.labels, "source_mode": source_mode})
        for row in rows:
            val = _as_valid_float(row.values.get(spec.source_column))
            if val is None:
                omitted += 1
                continue
            lines.append(
                f"{spec.prometheus_name}{label_str} {_format_float(val)} {row.timestamp_utc_sec}"
            )
            emitted += 1

    lines.append("# EOF")
    return lines, emitted, omitted


def format_openmetrics_derived(
    rows: list[TelemetryRow],
    metrics: tuple[MetricSpec, ...],
    scores_by_metric: dict[
        str, tuple[tuple[float | None, ...], tuple[float | None, ...], tuple[int, ...]]
    ],
    source_mode: str,
) -> tuple[list[str], int]:
    """Serialize missingness flags and statistical anomaly indicators to OpenMetrics 1.0.

    Args:
        rows: Ordered Silver telemetry rows.
        metrics: Tuple of raw metric contracts.
        scores_by_metric: Mapping from ``source_column`` to
            ``(zscore_short, mad_score_short, candidate_flags)``.
        source_mode: Canonical ``source_mode`` label.

    Returns:
        Tuple of ``(openmetrics_lines, total_samples_emitted)``.
    """
    lines: list[str] = []
    emitted = 0

    lines.append(
        "# HELP prod_telemetry_missing_flag Binary missingness flag (1=missing in raw, 0=observed)"
    )
    lines.append("# TYPE prod_telemetry_missing_flag gauge")
    for spec in metrics:
        lbl = _format_labels(
            {**spec.labels, "source_column": spec.source_column, "source_mode": source_mode}
        )
        for row in rows:
            flag = 1 if is_missing(row.values.get(spec.source_column)) else 0
            lines.append(f"prod_telemetry_missing_flag{lbl} {flag} {row.timestamp_utc_sec}")
            emitted += 1

    score_series = (
        ("prod_telemetry_anomaly_zscore", "Rolling 60m Z-score anomaly indicator", 0),
        ("prod_telemetry_anomaly_robust_mad_score", "Rolling 60m Robust MAD-Z indicator", 1),
        ("prod_telemetry_anomaly_candidate_flag", "Binary statistical anomaly candidate flag", 2),
    )
    for prom_name, help_txt, tuple_idx in score_series:
        lines.append(f"# HELP {prom_name} {help_txt}")
        lines.append(f"# TYPE {prom_name} gauge")
        for spec in metrics:
            bundle = scores_by_metric.get(spec.source_column)
            if bundle is None:
                continue
            arr = bundle[tuple_idx]
            lbl = _format_labels(
                {**spec.labels, "source_column": spec.source_column, "source_mode": source_mode}
            )
            for row, raw_score in zip(rows, arr, strict=True):
                val = _as_valid_float(float(raw_score) if raw_score is not None else None)
                if val is None:
                    continue
                val_str = str(int(val)) if tuple_idx == _CANDIDATE_FLAG_IDX else _format_float(val)
                lines.append(f"{prom_name}{lbl} {val_str} {row.timestamp_utc_sec}")
                emitted += 1

    lines.append("# EOF")
    return lines, emitted


def reconcile_series(
    expected_points: dict[int, float],
    actual_points: dict[int, float],
    *,
    metric: str,
    prometheus_name: str,
    max_abs_diff_tol: float,
    require_exact_count: bool = True,
) -> MetricReconciliationResult:
    """Compare non-null Silver points 1-to-1 against samples returned by Prometheus API.

    Args:
        expected_points: Mapping ``{utc_epoch_sec: float_value}`` from Silver Parquet.
        actual_points: Mapping ``{utc_epoch_sec: float_value}`` from Prometheus query_range.
        metric: Source column identifier.
        prometheus_name: Queried Prometheus metric name.
        max_abs_diff_tol: Maximum tolerable absolute floating-point discrepancy.
        require_exact_count: Whether exact timestamp key equality is required to pass.

    Returns:
        ``MetricReconciliationResult`` detailing sample counts and worst discrepancy.
    """
    exp_keys = set(expected_points)
    act_keys = set(actual_points)
    missing_ts = len(exp_keys - act_keys)
    extra_ts = len(act_keys - exp_keys)
    common_keys = exp_keys & act_keys

    max_diff = 0.0
    for ts in common_keys:
        diff = abs(expected_points[ts] - actual_points[ts])
        max_diff = max(max_diff, diff)

    counts_ok = (missing_ts == 0 and extra_ts == 0) if require_exact_count else True
    passed = counts_ok and (max_diff <= max_abs_diff_tol)
    return MetricReconciliationResult(
        metric=metric,
        prometheus_name=prometheus_name,
        expected_count=len(expected_points),
        actual_count=len(actual_points),
        max_abs_diff=max_diff,
        missing_timestamps=missing_ts,
        extra_timestamps=extra_ts,
        passed=passed,
    )
