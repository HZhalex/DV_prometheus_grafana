"""Parquet, CSV, and OpenMetrics adapters for Silver, Quarantine, and Gold layers."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from data_pipeline.domain.entities import (
    AnomalyCandidate,
    CrossCorrelationResult,
    EnrichedMetricScores,
    QuarantineViolation,
    TelemetryRow,
)


def _epoch_to_iso(ts_sec: int) -> str:
    """Format integer UTC Unix epoch seconds into an ISO-8601 ``Z`` string.

    Args:
        ts_sec: UTC Unix epoch seconds.

    Returns:
        ISO-8601 UTC timestamp string.
    """
    return datetime.fromtimestamp(ts_sec, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _atomic_write_text(dest: Path, content: str) -> None:
    """Write UTF-8 text atomically using a sibling ``.part`` file.

    Args:
        dest: Target file path.
        content: Text content to write.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    part.write_text(content, encoding="utf-8", newline="\n")
    part.replace(dest)


class ParquetSilverRepository:
    """Adapter implementing ``SilverRepositoryPort`` over Parquet storage."""

    def __init__(
        self,
        silver_dir: Path,
        quarantine_dir: Path,
        metric_columns: tuple[str, ...],
    ) -> None:
        """Initialize the Silver and Quarantine repository.

        Args:
            silver_dir: Directory for validated Silver Parquet output.
            quarantine_dir: Directory for out-of-bounds Quarantine Parquet output.
            metric_columns: Ordered tuple of the 10 raw metric column names.
        """
        self._silver_dir = silver_dir
        self._quarantine_dir = quarantine_dir
        self._metric_columns = metric_columns

    def write_validated_rows(self, rows: list[TelemetryRow]) -> None:
        """Persist validated Silver rows as Parquet while preserving ``NaN`` cells.

        Args:
            rows: Ordered validated Silver telemetry rows.
        """
        self._silver_dir.mkdir(parents=True, exist_ok=True)
        data: dict[str, object] = {
            "timestamp": pd.to_datetime([r.timestamp_utc_sec for r in rows], unit="s", utc=True),
            "timestamp_utc_sec": [r.timestamp_utc_sec for r in rows],
        }
        for col in self._metric_columns:
            data[col] = pd.Series(
                [r.values.get(col) for r in rows],
                dtype="float64",
            )
        df = pd.DataFrame(data)
        df.to_parquet(self._silver_dir / "telemetry_validated.parquet", index=False)

    def read_validated_rows(self) -> list[TelemetryRow]:
        """Read validated Silver rows back from ``telemetry_validated.parquet``.

        Returns:
            Ordered list of ``TelemetryRow`` records preserving ``None`` for ``NaN``.
        """
        df = pd.read_parquet(self._silver_dir / "telemetry_validated.parquet")
        timestamps = [int(ts) for ts in df["timestamp_utc_sec"].tolist()]
        col_arrays = {
            col: [None if pd.isna(v) else float(v) for v in df[col].tolist()]
            for col in self._metric_columns
        }
        return [
            TelemetryRow(
                timestamp_utc_sec=timestamps[idx],
                values={col: col_arrays[col][idx] for col in self._metric_columns},
            )
            for idx in range(len(timestamps))
        ]

    def write_quarantine(self, violations: list[QuarantineViolation]) -> None:
        """Persist isolated physical-bound violations into ``out_of_bounds.parquet``.

        Args:
            violations: List of ``QuarantineViolation`` records (may be empty).
        """
        self._quarantine_dir.mkdir(parents=True, exist_ok=True)
        records = [
            {
                "timestamp_utc_sec": v.timestamp_utc_sec,
                "timestamp_iso": _epoch_to_iso(v.timestamp_utc_sec),
                "metric": v.metric,
                "value": v.value,
                "quarantine_reason": v.reason,
            }
            for v in violations
        ]
        cols = ["timestamp_utc_sec", "timestamp_iso", "metric", "value", "quarantine_reason"]
        df = pd.DataFrame(records, columns=cols)
        df.to_parquet(self._quarantine_dir / "out_of_bounds.parquet", index=False)


class ParquetGoldRepository:
    """Adapter implementing ``GoldRepositoryPort`` over Parquet, CSV, and OpenMetrics."""

    def __init__(self, gold_dir: Path, metric_columns: tuple[str, ...]) -> None:
        """Initialize the Gold analytical repository.

        Args:
            gold_dir: Target ``data/gold`` directory.
            metric_columns: Ordered tuple of the 10 raw metric column names.
        """
        self._gold_dir = gold_dir
        self._openmetrics_dir = gold_dir / "openmetrics"
        self._metric_columns = metric_columns

    def write_enriched_table(
        self,
        rows: list[TelemetryRow],
        derived_rows: list[dict[str, float | None]],
        scores: dict[str, EnrichedMetricScores],
    ) -> None:
        """Write ``telemetry_enriched.parquet`` combining Silver, derived, and anomaly scores.

        Args:
            rows: Base validated Silver rows.
            derived_rows: Per-row derived metric mappings.
            scores: Per-metric aligned rolling Z-score and Robust MAD bundles.
        """
        self._gold_dir.mkdir(parents=True, exist_ok=True)
        data: dict[str, object] = {
            "timestamp": pd.to_datetime([r.timestamp_utc_sec for r in rows], unit="s", utc=True),
            "timestamp_utc_sec": [r.timestamp_utc_sec for r in rows],
        }
        for col in self._metric_columns:
            data[col] = pd.Series([r.values.get(col) for r in rows], dtype="float64")
        if derived_rows:
            for key in derived_rows[0]:
                data[key] = pd.Series([d.get(key) for d in derived_rows], dtype="float64")
        for col, bundle in scores.items():
            data[f"{col}__zscore_short"] = pd.Series(bundle.zscore_short, dtype="float64")
            data[f"{col}__mad_short"] = pd.Series(bundle.mad_score_short, dtype="float64")
            data[f"{col}__candidate_flag"] = pd.Series(bundle.candidate_flags, dtype="int64")
        pd.DataFrame(data).to_parquet(self._gold_dir / "telemetry_enriched.parquet", index=False)

    def write_anomaly_candidates(self, candidates: list[AnomalyCandidate]) -> None:
        """Persist ranked statistical anomaly candidates to ``anomaly_candidates.csv``.

        Args:
            candidates: Detected statistical anomaly candidates.
        """
        self._gold_dir.mkdir(parents=True, exist_ok=True)
        records = [
            {
                "timestamp_utc_sec": c.timestamp_utc_sec,
                "timestamp_iso": _epoch_to_iso(c.timestamp_utc_sec),
                "metric": c.metric,
                "value": c.value,
                "zscore_short": c.zscore_short,
                "mad_score_short": c.mad_score_short,
                "zscore_long": c.zscore_long,
                "mad_score_long": c.mad_score_long,
                "triggered_by": ",".join(c.triggered_by),
            }
            for c in candidates
        ]
        cols = [
            "timestamp_utc_sec",
            "timestamp_iso",
            "metric",
            "value",
            "zscore_short",
            "mad_score_short",
            "zscore_long",
            "mad_score_long",
            "triggered_by",
        ]
        df = pd.DataFrame(records, columns=cols)
        df.to_csv(self._gold_dir / "anomaly_candidates.csv", index=False, encoding="utf-8-sig")

    def write_cross_correlations(self, results: tuple[CrossCorrelationResult, ...]) -> None:
        """Persist lag cross-correlation summaries to ``cross_correlation_lags.csv``.

        Args:
            results: Ordered cross-correlation results across configured pairs.
        """
        self._gold_dir.mkdir(parents=True, exist_ok=True)
        records = [
            {
                "metric_a": r.metric_a,
                "metric_b": r.metric_b,
                "best_lag_minutes": r.best_lag_minutes,
                "best_correlation": round(r.best_correlation, 6),
                "zero_lag_correlation": round(r.zero_lag_correlation, 6),
                "valid_pairs_at_best_lag": r.valid_pairs_at_best_lag,
            }
            for r in results
        ]
        cols = [
            "metric_a",
            "metric_b",
            "best_lag_minutes",
            "best_correlation",
            "zero_lag_correlation",
            "valid_pairs_at_best_lag",
        ]
        pd.DataFrame(records, columns=cols).to_csv(
            self._gold_dir / "cross_correlation_lags.csv", index=False, encoding="utf-8-sig"
        )

    def write_openmetrics_file(self, filename: str, lines: list[str]) -> None:
        """Write an OpenMetrics 1.0 text file atomically with LF line endings.

        Args:
            filename: Output filename inside ``data/gold/openmetrics/``.
            lines: Ordered exposition lines ending with ``# EOF``.
        """
        _atomic_write_text(self._openmetrics_dir / filename, "\n".join(lines) + "\n")
