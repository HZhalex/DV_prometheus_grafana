"""Shared pytest fixtures and Clean Architecture In-Memory Fake Ports."""

from __future__ import annotations

import math

import pytest

from data_pipeline.domain.entities import (
    AnomalyCandidate,
    AnomalyRuleConfig,
    CrossCorrelationResult,
    DatasetExpectation,
    EnrichedMetricScores,
    MetricSpec,
    PhysicalBounds,
    QuarantineViolation,
    RollingRobustMadSpec,
    RollingZScoreSpec,
    TelemetryContract,
    TelemetryRow,
)


def make_test_contract() -> TelemetryContract:
    """Build a compact 4-metric contract mirroring production ADR-003/ADR-004 invariants."""
    metrics = (
        MetricSpec(
            source_column="django_rps",
            prometheus_name="prod_django_requests_per_second",
            prometheus_type="gauge",
            allow_promql_rate=False,
            unit_raw="requests/s",
            grafana_unit="reqps",
            null_policy="omit_never_zero",
            grafana_connect_nulls=False,
            expected_null_count=0,
            physical_bounds=PhysicalBounds(min_val=0.0, max_val=None),
            labels={"tier": "app", "subsystem": "django", "signal": "rate"},
            help_text="Django request rate",
        ),
        MetricSpec(
            source_column="django_5xx_rate",
            prometheus_name="prod_django_http_5xx_responses_per_second",
            prometheus_type="gauge",
            allow_promql_rate=False,
            unit_raw="responses/s",
            grafana_unit="reqps",
            null_policy="omit_never_zero",
            grafana_connect_nulls=False,
            expected_null_count=2,
            physical_bounds=PhysicalBounds(min_val=0.0, max_val=None),
            labels={"tier": "app", "subsystem": "django", "signal": "error"},
            help_text="Django 5xx response rate",
        ),
        MetricSpec(
            source_column="cpu_utilization",
            prometheus_name="prod_cpu_utilization_percent",
            prometheus_type="gauge",
            allow_promql_rate=False,
            unit_raw="percent",
            grafana_unit="percent",
            null_policy="omit_never_zero",
            grafana_connect_nulls=False,
            expected_null_count=0,
            physical_bounds=PhysicalBounds(min_val=0.0, max_val=100.0),
            labels={"tier": "infra", "subsystem": "compute", "signal": "utilization"},
            help_text="CPU utilization percentage",
        ),
        MetricSpec(
            source_column="celery_queue_depth",
            prometheus_name="prod_celery_queue_depth_tasks",
            prometheus_type="gauge",
            allow_promql_rate=False,
            unit_raw="tasks",
            grafana_unit="short",
            null_policy="omit_never_zero",
            grafana_connect_nulls=False,
            expected_null_count=0,
            physical_bounds=PhysicalBounds(min_val=0.0, max_val=None),
            labels={"tier": "worker", "subsystem": "celery", "signal": "saturation"},
            help_text="Celery pending tasks",
        ),
    )
    return TelemetryContract(
        contract_version="1.0.0-test",
        dataset=DatasetExpectation(
            name="Synthetic Telemetry",
            repository_url="https://example.test/dataset",
            expected_rows=60,
            expected_step_seconds=60,
            expected_actual_start_utc="2026-05-31T00:00:00Z",
            expected_actual_end_utc="2026-05-31T00:59:00Z",
            metadata_reported_start_utc="2026-05-24T00:00:00Z",
            has_ground_truth_labels=False,
            expected_non_null_raw_samples=238,
        ),
        historical_mode_label="historical_backfill",
        live_replay_mode_label="live_replay",
        raw_metrics=metrics,
    )


def make_test_anomaly_rules() -> AnomalyRuleConfig:
    """Build deterministic anomaly rule parameters for fast pure unit tests."""
    return AnomalyRuleConfig(
        contract_version="1.0.0-test",
        ground_truth_disclaimer="Synthetic test disclaimer — no ground truth.",
        rolling_zscore=RollingZScoreSpec(
            windows_minutes=(15, 30), threshold_abs=3.0, min_periods=5
        ),
        rolling_robust_mad=RollingRobustMadSpec(
            windows_minutes=(15, 30),
            scale_factor=1.4826,
            threshold_abs=3.5,
            min_periods=5,
            eps=1e-9,
        ),
        max_lag_minutes=5,
        cross_correlation_pairs=(
            ("django_rps", "cpu_utilization"),
            ("django_rps", "celery_queue_depth"),
        ),
        reconciliation_max_abs_diff=1e-6,
        require_exact_sample_count=True,
    )


class FakeBronzePort:
    """In-memory implementation of ``BronzeDatasetPort``."""

    def __init__(
        self,
        rows: list[TelemetryRow],
        raw_overrides: dict[str, dict[int, float | None]] | None = None,
        metadata: dict[str, object] | None = None,
    ) -> None:
        self._rows = rows
        self._raw_overrides = raw_overrides or {}
        self._metadata = metadata or {"start": "2026-05-24T17:56:06+00:00", "rows": len(rows)}

    def read_merged_rows(self) -> list[TelemetryRow]:
        return list(self._rows)

    def read_raw_metric_series(self, source_column: str) -> dict[int, float | None]:
        if source_column in self._raw_overrides:
            return self._raw_overrides[source_column]
        return {r.timestamp_utc_sec: r.values.get(source_column) for r in self._rows}

    def read_metadata(self) -> dict[str, object]:
        return dict(self._metadata)

    def compute_bronze_checksums(self) -> dict[str, str]:
        return {"merged/dataset.parquet": "a" * 64}


class FakeSilverPort:
    """In-memory implementation of ``SilverRepositoryPort``."""

    def __init__(self, initial_rows: list[TelemetryRow] | None = None) -> None:
        self.validated_rows: list[TelemetryRow] = list(initial_rows or [])
        self.quarantine_violations: list[QuarantineViolation] = []

    def write_validated_rows(self, rows: list[TelemetryRow]) -> None:
        self.validated_rows = list(rows)

    def read_validated_rows(self) -> list[TelemetryRow]:
        return list(self.validated_rows)

    def write_quarantine(self, violations: list[QuarantineViolation]) -> None:
        self.quarantine_violations = list(violations)


class FakeGoldPort:
    """In-memory implementation of ``GoldRepositoryPort``."""

    def __init__(self) -> None:
        self.enriched_count: int = 0
        self.derived_rows: list[dict[str, float | None]] = []
        self.scores: dict[str, EnrichedMetricScores] = {}
        self.candidates: list[AnomalyCandidate] = []
        self.correlations: tuple[CrossCorrelationResult, ...] = ()
        self.openmetrics_files: dict[str, list[str]] = {}

    def write_enriched_table(
        self,
        rows: list[TelemetryRow],
        derived_rows: list[dict[str, float | None]],
        scores: dict[str, EnrichedMetricScores],
    ) -> None:
        self.enriched_count = len(rows)
        self.derived_rows = list(derived_rows)
        self.scores = dict(scores)

    def write_anomaly_candidates(self, candidates: list[AnomalyCandidate]) -> None:
        self.candidates = list(candidates)

    def write_cross_correlations(self, results: tuple[CrossCorrelationResult, ...]) -> None:
        self.correlations = results

    def write_openmetrics_file(self, filename: str, lines: list[str]) -> None:
        self.openmetrics_files[filename] = list(lines)


class FakeAuditPort:
    """In-memory implementation of ``AuditReportPort``."""

    def __init__(self) -> None:
        self.reports: dict[str, str] = {}

    def write_markdown(self, filename: str, content: str) -> None:
        self.reports[filename] = content


class FakePrometheusPort:
    """In-memory implementation of ``PrometheusQueryPort``."""

    def __init__(self, series_by_prom_name: dict[str, dict[int, float]]) -> None:
        self._series = series_by_prom_name
        self.queries_executed: list[str] = []

    def query_range(
        self,
        promql: str,
        start_ts_sec: int,
        end_ts_sec: int,
        step_sec: int,
    ) -> dict[int, float]:
        self.queries_executed.append(promql)
        metric_name = promql.split("{", maxsplit=1)[0]
        return {
            ts: val
            for ts, val in self._series.get(metric_name, {}).items()
            if start_ts_sec <= ts <= end_ts_sec and not math.isnan(val)
        }


@pytest.fixture
def sample_contract() -> TelemetryContract:
    return make_test_contract()


@pytest.fixture
def sample_anomaly_rules() -> AnomalyRuleConfig:
    return make_test_anomaly_rules()
