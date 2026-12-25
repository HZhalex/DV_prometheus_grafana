"""UC-01: Bronze ingestion integrity & cross-file verification use case.

Depends exclusively on ``domain/`` entities, rules, and ports (ADR-001).
"""

from __future__ import annotations

from datetime import UTC, datetime

from data_pipeline.domain.entities import (
    IngestAuditSummary,
    TelemetryContract,
    TelemetryRow,
)
from data_pipeline.domain.ports import AuditReportPort, BronzeDatasetPort
from data_pipeline.domain.rules import check_timestamp_integrity, is_missing


def _epoch_to_iso(ts_sec: int) -> str:
    """Format integer UTC Unix epoch seconds into an ISO-8601 ``Z`` string.

    Args:
        ts_sec: UTC Unix epoch seconds.

    Returns:
        ISO-8601 timestamp string ending in ``Z``.
    """
    return datetime.fromtimestamp(ts_sec, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _count_series_mismatches(
    merged_rows: list[TelemetryRow],
    raw_series: dict[int, float | None],
    column: str,
    tol: float = 1e-9,
) -> int:
    """Count discrepancies between a per-metric raw export and the merged Bronze table.

    Args:
        merged_rows: Rows from ``merged/dataset.parquet``.
        raw_series: Mapping ``{ts_sec: value}`` from ``raw/{column}.parquet``.
        column: Source column identifier.
        tol: Absolute float comparison tolerance.

    Returns:
        Integer number of mismatched timestamps.
    """
    mismatches = 0
    for row in merged_rows:
        merged_val = row.values.get(column)
        raw_val = raw_series.get(row.timestamp_utc_sec)
        merged_na = is_missing(merged_val)
        raw_na = is_missing(raw_val)
        if merged_na and raw_na:
            continue
        if merged_na != raw_na:
            mismatches += 1
            continue
        if merged_val is not None and raw_val is not None and abs(merged_val - raw_val) > tol:
            mismatches += 1
    return mismatches


def _render_ingest_audit_md(
    summary: IngestAuditSummary,
    metadata: dict[str, object],
) -> str:
    """Render Markdown audit log ``01_ingest_audit.md`` for Bronze verification.

    Args:
        summary: Computed ``IngestAuditSummary``.
        metadata: Upstream ``metadata.json`` payload.

    Returns:
        Formatted Markdown report string.
    """
    status_str = "PASS" if summary.passed else "FAIL"
    drift_str = "CÓ (đã ghi nhận minh bạch)" if summary.metadata_start_drift_detected else "KHÔNG"
    lines = [
        "# UC-01 — Báo Cáo Kiểm Toán Tầng Bronze (`01_ingest_audit.md`)\n",
        f"- **Kết quả tổng hợp:** `{status_str}`",
        f"- **Số dòng (`merged/dataset`):** `{summary.row_count:,}`",
        f"- **Số cột metric:** `{summary.column_count}`",
        (
            f"- **Trùng timestamp:** `{summary.duplicate_timestamps}` | "
            f"**Gap khác 60s:** `{summary.non_step_gaps}`"
        ),
        (
            f"- **Khoảng thời gian thực tế:** "
            f"`{_epoch_to_iso(summary.actual_start_ts_sec)} -> "
            f"{_epoch_to_iso(summary.actual_end_ts_sec)}`"
        ),
        f"- **Mốc `start` trong `metadata.json`:** `{metadata.get('start', 'N/A')}`",
        f"- **Phát hiện lệch `metadata.json`:** {drift_str}\n",
        "## Đối chiếu 10 file `raw/*.parquet` vs. `merged/dataset.parquet`\n",
        "| Metric | Số điểm lệch | Kết quả |",
        "|---|---:|---|",
    ]
    for col, diff_cnt in sorted(summary.raw_vs_merged_mismatches.items()):
        lines.append(f"| `{col}` | {diff_cnt} | {'PASS' if diff_cnt == 0 else 'FAIL'} |")
    lines.append("\n## Bảng SHA-256 tầng Bronze\n")
    lines.append("| File | SHA-256 |")
    lines.append("|---|---|")
    for rel_path, digest in sorted(summary.bronze_checksums.items()):
        lines.append(f"| `{rel_path}` | `{digest}` |")
    return "\n".join(lines) + "\n"


class IngestVerifyUseCase:
    """Verify Bronze dataset integrity, raw-vs-merged equality, and checksums."""

    def __init__(
        self,
        bronze_port: BronzeDatasetPort,
        audit_port: AuditReportPort,
        contract: TelemetryContract,
    ) -> None:
        """Initialize UC-01 with injected Clean Architecture ports.

        Args:
            bronze_port: Read-only Bronze dataset port.
            audit_port: Markdown audit report writer port.
            contract: Loaded shared ``TelemetryContract``.
        """
        self._bronze = bronze_port
        self._audit = audit_port
        self._contract = contract

    def execute(self) -> IngestAuditSummary:
        """Execute Bronze verification checks and publish ``01_ingest_audit.md``.

        Returns:
            ``IngestAuditSummary`` with exact integrity gate results.
        """
        rows = self._bronze.read_merged_rows()
        metadata = self._bronze.read_metadata()
        checksums = self._bronze.compute_bronze_checksums()

        timestamps = [r.timestamp_utc_sec for r in rows]
        dups, gaps = check_timestamp_integrity(
            timestamps, self._contract.dataset.expected_step_seconds
        )
        start_ts = timestamps[0] if timestamps else 0
        end_ts = timestamps[-1] if timestamps else 0

        mismatches: dict[str, int] = {}
        for spec in self._contract.raw_metrics:
            raw_series = self._bronze.read_raw_metric_series(spec.source_column)
            mismatches[spec.source_column] = _count_series_mismatches(
                rows, raw_series, spec.source_column
            )

        actual_start_iso = _epoch_to_iso(start_ts) if timestamps else ""
        meta_start = str(metadata.get("start") or "")
        drift_detected = bool(meta_start) and (not meta_start.startswith(actual_start_iso[:10]))

        passed = (
            len(rows) > 0
            and dups == 0
            and gaps == 0
            and all(cnt == 0 for cnt in mismatches.values())
        )
        summary = IngestAuditSummary(
            row_count=len(rows),
            column_count=len(self._contract.raw_metrics),
            duplicate_timestamps=dups,
            non_step_gaps=gaps,
            actual_start_ts_sec=start_ts,
            actual_end_ts_sec=end_ts,
            metadata_start_drift_detected=drift_detected,
            raw_vs_merged_mismatches=mismatches,
            bronze_checksums=checksums,
            passed=passed,
        )
        self._audit.write_markdown("01_ingest_audit.md", _render_ingest_audit_md(summary, metadata))
        return summary
