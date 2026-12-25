"""Bronze dataset Parquet adapter and immutable upstream downloader."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import requests

from data_pipeline.domain.entities import TelemetryContract, TelemetryRow

_UPSTREAM_RAW_BASE = (
    "https://raw.githubusercontent.com/ashkantaravati/"
    "Production-Prometheus-Telemetry-Dataset/main/data"
)
_HTTP_OK = 200


def _ts_to_epoch_sec(ts: pd.Timestamp) -> int:
    """Convert a UTC pandas Timestamp to integer Unix epoch seconds.

    Args:
        ts: Pandas Timestamp (UTC-aware or naive interpreted as UTC).

    Returns:
        Integer Unix epoch seconds.
    """
    utc_ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    return int(round(utc_ts.timestamp()))


def _sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a local file in 64 KiB chunks.

    Args:
        path: File path to hash.

    Returns:
        Lowercase 64-character SHA-256 hex digest.
    """
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def download_bronze_dataset(
    bronze_dir: Path,
    contract: TelemetryContract,
    *,
    timeout_sec: float = 60.0,
) -> dict[str, str]:
    """Download upstream Bronze Parquet & metadata files without overwriting existing files.

    Enforces Bronze immutability (AGENT.md 1.2): already-present files are skipped
    untouched; newly fetched files are written atomically via ``.part`` swap.

    Args:
        bronze_dir: Target ``data/bronze`` directory.
        contract: Shared ``TelemetryContract`` listing all 10 raw metric columns.
        timeout_sec: HTTP request timeout in seconds.

    Returns:
        Mapping of relative Bronze file path to status string (``exists`` or byte count).

    Raises:
        RuntimeError: If any upstream file fails with HTTP error.
    """
    rel_paths = [
        "merged/dataset.parquet",
        "merged/metadata.json",
        "merged/feature_quality.csv",
        *(f"raw/{spec.source_column}.parquet" for spec in contract.raw_metrics),
    ]
    results: dict[str, str] = {}
    headers = {"User-Agent": "dv-prometheus-grafana-pipeline/0.1.0"}

    for rel in rel_paths:
        dest = bronze_dir / rel
        if dest.exists() and dest.stat().st_size > 0:
            results[rel] = f"exists ({dest.stat().st_size:,} bytes)"
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        url = f"{_UPSTREAM_RAW_BASE}/{rel}"
        resp = requests.get(url, headers=headers, timeout=timeout_sec)
        if resp.status_code != _HTTP_OK:
            raise RuntimeError(f"Failed downloading {url}: HTTP {resp.status_code}")
        part = dest.with_name(dest.name + ".part")
        part.write_bytes(resp.content)
        part.replace(dest)
        results[rel] = f"downloaded ({len(resp.content):,} bytes)"
    return results


class BronzeParquetAdapter:
    """Read-only adapter implementing ``BronzeDatasetPort`` over local Parquet files."""

    def __init__(self, bronze_dir: Path, metric_columns: tuple[str, ...]) -> None:
        """Initialize the Bronze Parquet adapter.

        Args:
            bronze_dir: Directory containing ``merged/`` and ``raw/`` upstream files.
            metric_columns: Ordered tuple of expected raw metric column names.
        """
        self._bronze_dir = bronze_dir
        self._metric_columns = metric_columns

    def read_merged_rows(self) -> list[TelemetryRow]:
        """Load ordered rows from ``bronze/merged/dataset.parquet`` preserving ``NaN``.

        Returns:
            Ordered list of ``TelemetryRow`` records sorted by timestamp.
        """
        df = pd.read_parquet(self._bronze_dir / "merged" / "dataset.parquet")
        df = df.sort_values("timestamp").reset_index(drop=True)
        timestamps = [_ts_to_epoch_sec(ts) for ts in pd.to_datetime(df["timestamp"], utc=True)]

        col_arrays: dict[str, list[float | None]] = {}
        for col in self._metric_columns:
            series = df[col]
            col_arrays[col] = [None if pd.isna(v) else float(v) for v in series.tolist()]

        return [
            TelemetryRow(
                timestamp_utc_sec=timestamps[idx],
                values={col: col_arrays[col][idx] for col in self._metric_columns},
            )
            for idx in range(len(timestamps))
        ]

    def read_raw_metric_series(self, source_column: str) -> dict[int, float | None]:
        """Load one per-metric Parquet file from ``bronze/raw/{source_column}.parquet``.

        Args:
            source_column: Raw metric column identifier.

        Returns:
            Mapping of UTC epoch second to float value or ``None``.
        """
        df = pd.read_parquet(self._bronze_dir / "raw" / f"{source_column}.parquet")
        timestamps = [_ts_to_epoch_sec(ts) for ts in pd.to_datetime(df["timestamp"], utc=True)]
        vals = df[source_column].tolist()
        return {
            ts: (None if pd.isna(v) else float(v)) for ts, v in zip(timestamps, vals, strict=True)
        }

    def read_metadata(self) -> dict[str, object]:
        """Load upstream ``bronze/merged/metadata.json`` dictionary.

        Returns:
            Parsed JSON dictionary.
        """
        path = self._bronze_dir / "merged" / "metadata.json"
        if not path.exists():
            return {}
        return dict(json.loads(path.read_text(encoding="utf-8")))

    def compute_bronze_checksums(self) -> dict[str, str]:
        """Compute SHA-256 digests for all data files inside ``bronze/``.

        Returns:
            Sorted mapping of POSIX-style relative path to SHA-256 hex digest.
        """
        checksums: dict[str, str] = {}
        for path in sorted(self._bronze_dir.rglob("*")):
            if path.is_file() and path.name != ".gitkeep":
                rel = path.relative_to(self._bronze_dir).as_posix()
                checksums[rel] = _sha256_file(path)
        return checksums
