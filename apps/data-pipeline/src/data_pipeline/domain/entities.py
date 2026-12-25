"""Pure domain entities and value objects for cloud-native telemetry governance.

Zero external I/O or third-party dependencies (ADR-001). Every entity is immutable
to guarantee deterministic, side-effect-free pipeline stages.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class PhysicalBounds:
    """Valid physical numeric range for a telemetry metric.

    Attributes:
        min_val: Minimum physically valid measurement (inclusive).
        max_val: Optional maximum valid measurement (inclusive), or ``None`` if unbounded.
    """

    min_val: float
    max_val: float | None


@dataclass(frozen=True)
class MetricSpec:
    """Canonical specification of one raw Prometheus telemetry metric.

    Attributes:
        source_column: Column name inside the raw Parquet/CSV dataset.
        prometheus_name: Standardized Prometheus metric identifier (``prod_*``).
        prometheus_type: OpenMetrics metric type (must be ``"gauge"`` per ADR-004).
        allow_promql_rate: Guard flag forbidding PromQL ``rate()`` on pre-aggregated gauges.
        unit_raw: Original physical measurement unit description.
        grafana_unit: Canonical Grafana unit identifier (``reqps``, ``Bps``, ``s``, ``percent``).
        null_policy: Policy governing ``NaN`` samples (must be ``"omit_never_zero"`` per ADR-003).
        grafana_connect_nulls: Whether Grafana connects across gaps (``False`` per ADR-003).
        expected_null_count: Baseline missing count documented in the dataset contract.
        physical_bounds: Acceptable numeric domain bounds.
        labels: Low-cardinality static semantic labels (``tier``, ``subsystem``, ``signal``).
        help_text: OpenMetrics ``# HELP`` description string.
    """

    source_column: str
    prometheus_name: str
    prometheus_type: str
    allow_promql_rate: bool
    unit_raw: str
    grafana_unit: str
    null_policy: str
    grafana_connect_nulls: bool
    expected_null_count: int
    physical_bounds: PhysicalBounds
    labels: dict[str, str]
    help_text: str


@dataclass(frozen=True)
class DatasetExpectation:
    """Expected dataset invariants declared in ``metrics_registry.yaml``.

    Attributes:
        name: Human-readable dataset name.
        repository_url: Upstream dataset repository URL.
        expected_rows: Expected minute-level row count.
        expected_step_seconds: Expected sampling interval in seconds.
        expected_actual_start_utc: First observed UTC ISO-8601 timestamp.
        expected_actual_end_utc: Last observed UTC ISO-8601 timestamp.
        metadata_reported_start_utc: Start timestamp reported in upstream ``metadata.json``.
        has_ground_truth_labels: Whether independently verified incident labels exist.
        expected_non_null_raw_samples: Exact total non-null raw cells across all 10 metrics.
    """

    name: str
    repository_url: str
    expected_rows: int
    expected_step_seconds: int
    expected_actual_start_utc: str
    expected_actual_end_utc: str
    metadata_reported_start_utc: str
    has_ground_truth_labels: bool
    expected_non_null_raw_samples: int


@dataclass(frozen=True)
class TelemetryContract:
    """Root contract value object loaded from ``packages/telemetry-contracts/``.

    Attributes:
        contract_version: Semantic contract version string.
        dataset: Expected upstream dataset invariants.
        historical_mode_label: Canonical ``source_mode`` label for TSDB backfill.
        live_replay_mode_label: Canonical ``source_mode`` label for live replay demo.
        raw_metrics: Ordered tuple of the 10 raw telemetry metric specifications.
    """

    contract_version: str
    dataset: DatasetExpectation
    historical_mode_label: str
    live_replay_mode_label: str
    raw_metrics: tuple[MetricSpec, ...]


@dataclass(frozen=True)
class RollingZScoreSpec:
    """Configuration for standard rolling Z-score statistical detector.

    Attributes:
        windows_minutes: Tuple of rolling window lengths in minutes.
        threshold_abs: Absolute Z-score threshold for flagging anomaly candidates.
        min_periods: Minimum non-null observations required before emitting a score.
    """

    windows_minutes: tuple[int, ...]
    threshold_abs: float
    min_periods: int


@dataclass(frozen=True)
class RollingRobustMadSpec:
    """Configuration for outlier-resistant rolling Robust MAD-Z detector.

    Attributes:
        windows_minutes: Tuple of rolling window lengths in minutes.
        scale_factor: Gaussian consistency constant (typically ``1.4826``).
        threshold_abs: Absolute Robust MAD-Z threshold for anomaly candidates.
        min_periods: Minimum non-null observations required before emitting a score.
        eps: Numerical floor avoiding division by zero on constant windows.
    """

    windows_minutes: tuple[int, ...]
    scale_factor: float
    threshold_abs: float
    min_periods: int
    eps: float


@dataclass(frozen=True)
class AnomalyRuleConfig:
    """Complete statistical anomaly detection and reconciliation configuration.

    Attributes:
        contract_version: Semantic version string.
        ground_truth_disclaimer: Mandatory honesty disclaimer per ADR-005.
        rolling_zscore: Standard rolling Z-score detector parameters.
        rolling_robust_mad: Outlier-resistant rolling MAD detector parameters.
        max_lag_minutes: Maximum positive/negative lag (minutes) for cross-correlation.
        cross_correlation_pairs: Ordered tuple of ``(metric_a, metric_b)`` pairs.
        reconciliation_max_abs_diff: Maximum tolerable absolute float error vs. Prometheus API.
        require_exact_sample_count: Whether Prometheus query counts must exactly equal Silver.
    """

    contract_version: str
    ground_truth_disclaimer: str
    rolling_zscore: RollingZScoreSpec
    rolling_robust_mad: RollingRobustMadSpec
    max_lag_minutes: int
    cross_correlation_pairs: tuple[tuple[str, str], ...]
    reconciliation_max_abs_diff: float
    require_exact_sample_count: bool


@dataclass(frozen=True)
class TelemetryRow:
    """One minute-level multivariate observation at an integer UTC epoch second.

    Attributes:
        timestamp_utc_sec: Integer Unix epoch seconds in UTC.
        values: Mapping from ``source_column`` to float value or ``None`` (missing).
    """

    timestamp_utc_sec: int
    values: dict[str, float | None]


@dataclass(frozen=True)
class MissingGapRun:
    """One contiguous run of missing (``NaN``) observations for a metric.

    Attributes:
        metric: Source column name.
        start_ts_sec: First missing timestamp in the run (UTC epoch seconds).
        end_ts_sec: Last missing timestamp in the run (UTC epoch seconds).
        length_minutes: Number of consecutive missing one-minute samples.
    """

    metric: str
    start_ts_sec: int
    end_ts_sec: int
    length_minutes: int


@dataclass(frozen=True)
class QuarantineViolation:
    """Record of one out-of-bounds measurement isolated into quarantine.

    Attributes:
        timestamp_utc_sec: UTC epoch second of the offending row.
        metric: Source column name that violated its physical bounds.
        value: Offending numeric value.
        reason: Structured explanation of the bound violation.
    """

    timestamp_utc_sec: int
    metric: str
    value: float
    reason: str


@dataclass(frozen=True)
class AnomalyCandidate:
    """One statistical anomaly candidate flagged by transparent detector rules (ADR-005).

    Attributes:
        timestamp_utc_sec: UTC epoch second of the observation.
        metric: Source column name.
        value: Observed raw numeric value.
        zscore_short: Short-window (e.g. 60m) rolling Z-score if available.
        mad_score_short: Short-window (e.g. 60m) rolling Robust MAD-Z score if available.
        zscore_long: Long-window (e.g. 1440m) rolling Z-score if available.
        mad_score_long: Long-window (e.g. 1440m) rolling Robust MAD-Z score if available.
        triggered_by: Tuple of detector labels whose thresholds were exceeded.
    """

    timestamp_utc_sec: int
    metric: str
    value: float
    zscore_short: float | None
    mad_score_short: float | None
    zscore_long: float | None
    mad_score_long: float | None
    triggered_by: tuple[str, ...]


@dataclass(frozen=True)
class CrossCorrelationResult:
    """Cross-correlation lag analysis between two telemetry metrics.

    Attributes:
        metric_a: Leading/reference metric column name.
        metric_b: Comparison metric column name shifted by ``best_lag_minutes``.
        best_lag_minutes: Lag in minutes maximizing ``|r|`` (positive means ``metric_a`` leads).
        best_correlation: Pearson correlation coefficient at ``best_lag_minutes``.
        zero_lag_correlation: Contemporaneous Pearson correlation at ``lag = 0``.
        valid_pairs_at_best_lag: Number of non-null aligned pairs used at ``best_lag_minutes``.
    """

    metric_a: str
    metric_b: str
    best_lag_minutes: int
    best_correlation: float
    zero_lag_correlation: float
    valid_pairs_at_best_lag: int


@dataclass(frozen=True)
class ConservationLedger:
    """Exact conservation check ledger for a pipeline transformation stage.

    Attributes:
        stage: Stage identifier string.
        input_count: Total input rows or sample cells.
        kept_count: Total retained/emitted rows or sample cells.
        quarantined_count: Total isolated/quarantined rows or cells.
        omitted_count: Total intentionally omitted cells (e.g. ``NaN`` per ADR-003).
    """

    stage: str
    input_count: int
    kept_count: int
    quarantined_count: int = 0
    omitted_count: int = 0

    @property
    def diff(self) -> int:
        """Return conservation error ``input - (kept + quarantined + omitted)``.

        Returns:
            Zero when conservation holds strictly.
        """
        return self.input_count - (self.kept_count + self.quarantined_count + self.omitted_count)

    @property
    def passed(self) -> bool:
        """Return whether the conservation equation balances with zero discrepancy.

        Returns:
            ``True`` iff ``diff == 0``.
        """
        return self.diff == 0


@dataclass(frozen=True)
class MetricReconciliationResult:
    """Reconciliation result comparing Prometheus API samples against Silver Parquet.

    Attributes:
        metric: Source column name.
        prometheus_name: Queried Prometheus metric identifier.
        expected_count: Count of non-null Silver points.
        actual_count: Count of samples returned by Prometheus HTTP API.
        max_abs_diff: Maximum absolute difference across matched timestamps.
        missing_timestamps: Count of Silver timestamps absent from Prometheus response.
        extra_timestamps: Count of Prometheus timestamps absent from Silver.
        passed: Whether exact counts match and ``max_abs_diff`` stays within tolerance.
    """

    metric: str
    prometheus_name: str
    expected_count: int
    actual_count: int
    max_abs_diff: float
    missing_timestamps: int
    extra_timestamps: int
    passed: bool


@dataclass(frozen=True)
class EnrichedMetricScores:
    """Per-metric aligned arrays of rolling detector scores for Gold persistence.

    Attributes:
        metric: Source column name.
        zscore_short: Aligned short-window Z-scores.
        mad_score_short: Aligned short-window Robust MAD-Z scores.
        zscore_long: Aligned long-window Z-scores.
        mad_score_long: Aligned long-window Robust MAD-Z scores.
        candidate_flags: Aligned binary flags (``1`` when flagged, else ``0``).
    """

    metric: str
    zscore_short: tuple[float | None, ...]
    mad_score_short: tuple[float | None, ...]
    zscore_long: tuple[float | None, ...]
    mad_score_long: tuple[float | None, ...]
    candidate_flags: tuple[int, ...]


@dataclass(frozen=True)
class IngestAuditSummary:
    """Structured output of UC-01 Bronze ingestion and cross-file verification.

    Attributes:
        row_count: Observed row count in merged Bronze table.
        column_count: Number of observed telemetry metric columns.
        duplicate_timestamps: Number of duplicate timestamps detected.
        non_step_gaps: Number of consecutive intervals != expected step seconds.
        actual_start_ts_sec: First observed UTC epoch second.
        actual_end_ts_sec: Last observed UTC epoch second.
        metadata_start_drift_detected: Whether upstream ``metadata.json`` start differs from actual.
        raw_vs_merged_mismatches: Mapping from metric name to mismatched-sample count.
        bronze_checksums: Mapping from relative Bronze filename to SHA-256 hex digest.
        passed: Whether every Bronze integrity gate passed.
    """

    row_count: int
    column_count: int
    duplicate_timestamps: int
    non_step_gaps: int
    actual_start_ts_sec: int
    actual_end_ts_sec: int
    metadata_start_drift_detected: bool
    raw_vs_merged_mismatches: dict[str, int]
    bronze_checksums: dict[str, str]
    passed: bool


@dataclass(frozen=True)
class SilverValidationSummary:
    """Structured output of UC-02 Silver physical-bounds & missingness audit.

    Attributes:
        ledger: Exact Bronze-to-Silver row conservation ledger.
        null_counts: Mapping from metric name to preserved ``NaN`` count.
        gap_runs: Mapping from metric name to RLE contiguous missing runs.
        violation_count: Number of physical-bound violations isolated to Quarantine.
        passed: Whether conservation holds and zero unauthorized imputations occurred.
    """

    ledger: ConservationLedger
    null_counts: dict[str, int]
    gap_runs: dict[str, list[MissingGapRun]]
    violation_count: int
    passed: bool


@dataclass(frozen=True)
class GoldAnalysisSummary:
    """Structured output of UC-03 Gold analytical enrichment & anomaly scoring.

    Attributes:
        row_count: Number of analyzed Silver rows.
        total_candidates: Total statistical anomaly candidate flags across all metrics.
        candidates_per_metric: Mapping from metric name to candidate count.
        cross_correlations: Ordered tuple of lag cross-correlation results.
        metric_scores: Mapping from metric name to aligned rolling score arrays.
        candidates: List of individual statistical anomaly candidates.
    """

    row_count: int
    total_candidates: int
    candidates_per_metric: dict[str, int]
    cross_correlations: tuple[CrossCorrelationResult, ...]
    metric_scores: dict[str, EnrichedMetricScores]
    candidates: list[AnomalyCandidate] = field(default_factory=list)


@dataclass(frozen=True)
class OpenMetricsExportSummary:
    """Structured output of UC-04 OpenMetrics 1.0 serialization.

    Attributes:
        raw_ledger: Exact cell-level conservation ledger for the 10 raw metrics.
        derived_samples_emitted: Total samples written to ``derived_metrics.om``.
        source_mode: Canonical ``source_mode`` label written onto exported samples.
        passed: Whether raw cell conservation passed strictly.
    """

    raw_ledger: ConservationLedger
    derived_samples_emitted: int
    source_mode: str
    passed: bool


@dataclass(frozen=True)
class ReconciliationSummary:
    """Structured output of UC-05 Prometheus HTTP API reconciliation.

    Attributes:
        results: Ordered tuple of per-metric reconciliation results.
        passed: ``True`` iff all 10 raw metrics passed exact count and float diff checks.
    """

    results: tuple[MetricReconciliationResult, ...]
    passed: bool
