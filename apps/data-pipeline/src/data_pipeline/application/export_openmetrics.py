"""UC-04: Strict OpenMetrics 1.0 export with exact sample conservation."""

from __future__ import annotations

from data_pipeline.domain.entities import (
    ConservationLedger,
    EnrichedMetricScores,
    OpenMetricsExportSummary,
    TelemetryContract,
)
from data_pipeline.domain.ports import GoldRepositoryPort, SilverRepositoryPort
from data_pipeline.domain.rules import format_openmetrics_derived, format_openmetrics_raw


class ExportOpenMetricsUseCase:
    """Export Silver telemetry and Gold indicators into OpenMetrics 1.0 files for promtool."""

    def __init__(
        self,
        silver_port: SilverRepositoryPort,
        gold_port: GoldRepositoryPort,
        contract: TelemetryContract,
    ) -> None:
        """Initialize UC-04 with injected Silver/Gold ports and contract.

        Args:
            silver_port: Read port for validated Silver rows.
            gold_port: Persistence port for OpenMetrics files.
            contract: Shared ``TelemetryContract``.
        """
        self._silver = silver_port
        self._gold = gold_port
        self._contract = contract

    def execute(
        self,
        scores: dict[str, EnrichedMetricScores] | None = None,
    ) -> OpenMetricsExportSummary:
        """Serialize raw and derived telemetry into OpenMetrics 1.0 files.

        Enforces ADR-003 (omits ``NaN`` rather than writing ``0``) and verifies
        exact cell-level conservation ``rows * 10 == emitted + omitted``.

        Args:
            scores: Optional per-metric Gold anomaly score bundles to also export.

        Returns:
            ``OpenMetricsExportSummary`` with exact raw sample conservation ledger.
        """
        rows = self._silver.read_validated_rows()
        source_mode = self._contract.historical_mode_label

        raw_lines, emitted, omitted = format_openmetrics_raw(
            rows, self._contract.raw_metrics, source_mode=source_mode
        )
        total_cells = len(rows) * len(self._contract.raw_metrics)
        raw_ledger = ConservationLedger(
            stage="silver_to_openmetrics_raw",
            input_count=total_cells,
            kept_count=emitted,
            omitted_count=omitted,
        )
        self._gold.write_openmetrics_file("raw_metrics.om", raw_lines)

        score_tuples = {
            metric: (bundle.zscore_short, bundle.mad_score_short, bundle.candidate_flags)
            for metric, bundle in (scores or {}).items()
        }
        derived_lines, derived_emitted = format_openmetrics_derived(
            rows, self._contract.raw_metrics, score_tuples, source_mode=source_mode
        )
        self._gold.write_openmetrics_file("derived_metrics.om", derived_lines)

        return OpenMetricsExportSummary(
            raw_ledger=raw_ledger,
            derived_samples_emitted=derived_emitted,
            source_mode=source_mode,
            passed=raw_ledger.passed,
        )
