"""UC-02: Silver physical-bounds validation, quarantine isolation & RLE missingness audit."""

from __future__ import annotations

from data_pipeline.domain.entities import (
    ConservationLedger,
    MissingGapRun,
    SilverValidationSummary,
    TelemetryContract,
)
from data_pipeline.domain.ports import (
    AuditReportPort,
    BronzeDatasetPort,
    SilverRepositoryPort,
)
from data_pipeline.domain.rules import compute_missingness_rle, validate_physical_bounds


def _render_quality_report_md(summary: SilverValidationSummary) -> str:
    """Render Markdown quality audit report ``02_quality_report.md``.

    Args:
        summary: Computed ``SilverValidationSummary``.

    Returns:
        Formatted Markdown audit text.
    """
    ledger = summary.ledger
    lines = [
        "# UC-02 — Báo Cáo Kiểm Toán Chất Lượng Tầng Silver (`02_quality_report.md`)\n",
        "## 1. Phương trình bảo toàn Bronze → Silver + Quarantine\n",
        "| Giai đoạn | Đầu vào | Giữ lại (Silver) | Quarantine | Sai lệch | Trạng thái |",
        "|---|---:|---:|---:|---:|---|",
        (
            f"| `{ledger.stage}` | {ledger.input_count:,} | {ledger.kept_count:,} | "
            f"{ledger.quarantined_count:,} | {ledger.diff} | "
            f"{'PASS' if ledger.passed else 'FAIL'} |"
        ),
        "\n## 2. Phân tích giá trị thiếu (`NaN` bảo toàn 100%, cấm `fillna(0)` — ADR-003)\n",
        "| Metric | Số ô thiếu (`NaN`) | Số cụm liên tiếp (RLE) | Cụm dài nhất (phút) |",
        "|---|---:|---:|---:|",
    ]
    for metric, null_cnt in summary.null_counts.items():
        runs = summary.gap_runs.get(metric, [])
        longest = max((r.length_minutes for r in runs), default=0)
        lines.append(f"| `{metric}` | {null_cnt:,} | {len(runs):,} | {longest:,} |")
    return "\n".join(lines) + "\n"


class ValidateSilverUseCase:
    """Validate Bronze telemetry rows against physical bounds and audit missingness."""

    def __init__(
        self,
        bronze_port: BronzeDatasetPort,
        silver_port: SilverRepositoryPort,
        audit_port: AuditReportPort,
        contract: TelemetryContract,
    ) -> None:
        """Initialize UC-02 with injected ports and contract.

        Args:
            bronze_port: Read-only Bronze dataset port.
            silver_port: Silver + Quarantine persistence port.
            audit_port: Markdown audit report writer port.
            contract: Loaded ``TelemetryContract``.
        """
        self._bronze = bronze_port
        self._silver = silver_port
        self._audit = audit_port
        self._contract = contract

    def execute(self) -> SilverValidationSummary:
        """Validate physical bounds, preserve all ``NaN`` cells, and write Silver outputs.

        Returns:
            ``SilverValidationSummary`` with conservation ledger and RLE gap profiles.
        """
        bronze_rows = self._bronze.read_merged_rows()
        valid_rows, violations = validate_physical_bounds(bronze_rows, self._contract.raw_metrics)

        quarantined_timestamps = {v.timestamp_utc_sec for v in violations}
        ledger = ConservationLedger(
            stage="bronze_to_silver",
            input_count=len(bronze_rows),
            kept_count=len(valid_rows),
            quarantined_count=len(quarantined_timestamps),
        )

        self._silver.write_validated_rows(valid_rows)
        self._silver.write_quarantine(violations)

        null_counts: dict[str, int] = {}
        gap_runs: dict[str, list[MissingGapRun]] = {}
        for spec in self._contract.raw_metrics:
            total_na, runs = compute_missingness_rle(valid_rows, spec.source_column)
            null_counts[spec.source_column] = total_na
            gap_runs[spec.source_column] = runs

        summary = SilverValidationSummary(
            ledger=ledger,
            null_counts=null_counts,
            gap_runs=gap_runs,
            violation_count=len(violations),
            passed=ledger.passed,
        )
        self._audit.write_markdown("02_quality_report.md", _render_quality_report_md(summary))
        return summary
