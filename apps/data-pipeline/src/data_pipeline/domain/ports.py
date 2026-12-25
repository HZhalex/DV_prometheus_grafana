"""Clean Architecture Port Interfaces (Dependency Inversion Principle, ADR-001).

All external I/O (Parquet storage, OpenMetrics file output, Markdown audit logs,
Prometheus HTTP queries) is declared here as ``typing.Protocol`` interfaces so
``application/`` use cases depend exclusively on ``domain/``.
"""

from __future__ import annotations

from typing import Protocol

from data_pipeline.domain.entities import (
    AnomalyCandidate,
    CrossCorrelationResult,
    EnrichedMetricScores,
    QuarantineViolation,
    TelemetryRow,
)


class BronzeDatasetPort(Protocol):
    """Read-only port to immutable Bronze telemetry files."""

    def read_merged_rows(self) -> list[TelemetryRow]:
        """Load ordered rows from Bronze ``merged/dataset.parquet``.

        Returns:
            Ordered list of ``TelemetryRow`` records.
        """
        ...

    def read_raw_metric_series(self, source_column: str) -> dict[int, float | None]:
        """Load one per-metric raw Parquet series from ``bronze/raw/{metric}.parquet``.

        Args:
            source_column: Canonical raw metric column name.

        Returns:
            Mapping of UTC epoch second to float measurement or ``None``.
        """
        ...

    def read_metadata(self) -> dict[str, object]:
        """Read upstream ``metadata.json`` payload.

        Returns:
            Parsed JSON dictionary.
        """
        ...

    def compute_bronze_checksums(self) -> dict[str, str]:
        """Compute deterministic SHA-256 hex digests for all Bronze files.

        Returns:
            Mapping of relative file path to SHA-256 hex string.
        """
        ...


class SilverRepositoryPort(Protocol):
    """Port for reading and writing validated Silver rows and Quarantine violations."""

    def write_validated_rows(self, rows: list[TelemetryRow]) -> None:
        """Persist validated Silver telemetry rows without modifying ``NaN`` cells.

        Args:
            rows: Validated rows to write.
        """
        ...

    def read_validated_rows(self) -> list[TelemetryRow]:
        """Load validated Silver telemetry rows.

        Returns:
            Ordered list of validated ``TelemetryRow`` records.
        """
        ...

    def write_quarantine(self, violations: list[QuarantineViolation]) -> None:
        """Persist isolated physical-bound violations into Quarantine storage.

        Args:
            violations: List of ``QuarantineViolation`` objects.
        """
        ...


class GoldRepositoryPort(Protocol):
    """Port for persisting Gold analytical outputs and OpenMetrics exposition files."""

    def write_enriched_table(
        self,
        rows: list[TelemetryRow],
        derived_rows: list[dict[str, float | None]],
        scores: dict[str, EnrichedMetricScores],
    ) -> None:
        """Persist the enriched Gold telemetry table.

        Args:
            rows: Silver base telemetry rows.
            derived_rows: Per-row derived metric dictionaries.
            scores: Per-metric aligned rolling anomaly score bundles.
        """
        ...

    def write_anomaly_candidates(self, candidates: list[AnomalyCandidate]) -> None:
        """Persist the ranked table of statistical anomaly candidates.

        Args:
            candidates: Detected statistical anomaly candidates.
        """
        ...

    def write_cross_correlations(self, results: tuple[CrossCorrelationResult, ...]) -> None:
        """Persist lag cross-correlation analysis results.

        Args:
            results: Ordered cross-correlation summaries across configured pairs.
        """
        ...

    def write_openmetrics_file(self, filename: str, lines: list[str]) -> None:
        """Write an OpenMetrics 1.0 text file atomically.

        Args:
            filename: Output filename inside ``data/gold/openmetrics/``.
            lines: Ordered exposition lines ending with ``# EOF``.
        """
        ...


class AuditReportPort(Protocol):
    """Port for writing human-readable Markdown audit reports."""

    def write_markdown(self, filename: str, content: str) -> None:
        """Persist a UTF-8 Markdown audit report.

        Args:
            filename: Report filename inside ``outputs/audit_logs/``.
            content: Full Markdown report text.
        """
        ...


class PrometheusQueryPort(Protocol):
    """Port for querying range series from a live Prometheus HTTP API."""

    def query_range(
        self,
        promql: str,
        start_ts_sec: int,
        end_ts_sec: int,
        step_sec: int,
    ) -> dict[int, float]:
        """Execute ``/api/v1/query_range`` and return timestamp-indexed float values.

        Args:
            promql: PromQL selector expression.
            start_ts_sec: Inclusive start timestamp in UTC epoch seconds.
            end_ts_sec: Inclusive end timestamp in UTC epoch seconds.
            step_sec: Query step resolution in seconds.

        Returns:
            Mapping of UTC epoch second to returned float sample value.
        """
        ...
