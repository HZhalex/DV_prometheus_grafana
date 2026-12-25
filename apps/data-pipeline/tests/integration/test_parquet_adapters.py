"""Integration tests for Bronze -> Silver -> Gold -> OpenMetrics using real Parquet I/O."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pandas as pd
import pytest

from data_pipeline.infrastructure.container import PipelineContainer, PipelinePaths

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[4]
CONTRACTS_DIR = REPO_ROOT / "packages" / "telemetry-contracts"


def _write_synthetic_bronze(bronze_dir: Path, n_minutes: int = 120) -> int:
    """Create a complete 10-metric Bronze Parquet tree with NaN gaps and spikes."""
    base_ts = 1780185600  # 2026-05-31T00:00:00Z
    timestamps = pd.to_datetime([base_ts + 60 * i for i in range(n_minutes)], unit="s", utc=True)

    rows: dict[str, list[float]] = {
        "django_rps": [],
        "django_5xx_rate": [],
        "websocket_rps": [],
        "websocket_avg_latency": [],
        "celery_queue_depth": [],
        "celery_failure_rate": [],
        "cpu_utilization": [],
        "memory_utilization_pct": [],
        "network_rx_bytes_per_sec": [],
        "network_tx_bytes_per_sec": [],
    }
    expected_nans = 0
    for i in range(n_minutes):
        rps = 100.0 + 20.0 * math.sin(i * 0.2) + (180.0 if i == 90 else 0.0)
        is_gap = i in (0, 20, 21, 22, 55)
        err = math.nan if is_gap else (0.0 if i != 92 else 8.5)
        if is_gap:
            expected_nans += 1
        rows["django_rps"].append(rps)
        rows["django_5xx_rate"].append(err)
        rows["websocket_rps"].append(60.0 + 10.0 * math.cos(i * 0.15))
        rows["websocket_avg_latency"].append(0.025 if i != 92 else 0.65)
        rows["celery_queue_depth"].append(2000.0 + 50.0 * i)
        rows["celery_failure_rate"].append(0.05)
        rows["cpu_utilization"].append(20.0 if i != 92 else 94.0)
        rows["memory_utilization_pct"].append(47.5 + 0.01 * i)
        rows["network_rx_bytes_per_sec"].append(2.5e8)
        rows["network_tx_bytes_per_sec"].append(2.6e8)

    merged_dir = bronze_dir / "merged"
    raw_dir = bronze_dir / "raw"
    merged_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)

    merged_df = pd.DataFrame({"timestamp": timestamps, **rows})
    merged_df.to_parquet(merged_dir / "dataset.parquet", index=False)
    (merged_dir / "metadata.json").write_text(
        json.dumps({"rows": n_minutes, "start": "2026-05-24T00:00:00+00:00", "step": "60s"}),
        encoding="utf-8",
    )

    for col in rows:
        sub = merged_df[["timestamp", col]].dropna(subset=[col])
        sub.to_parquet(raw_dir / f"{col}.parquet", index=False)

    return expected_nans


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_full_bronze_to_openmetrics_pipeline_conserves_samples_and_is_idempotent(
    tmp_path: Path,
) -> None:
    bronze_dir = tmp_path / "bronze"
    expected_nans = _write_synthetic_bronze(bronze_dir, n_minutes=120)

    paths = PipelinePaths(
        repo_root=REPO_ROOT,
        contracts_dir=CONTRACTS_DIR,
        bronze_dir=bronze_dir,
        silver_dir=tmp_path / "silver",
        quarantine_dir=tmp_path / "quarantine",
        gold_dir=tmp_path / "gold",
        audit_dir=tmp_path / "audit_logs",
    )
    container = PipelineContainer(paths)

    # First run
    r1 = container.ingest_verify().execute()
    r2 = container.validate_silver().execute()
    r3 = container.analyze_gold().execute()
    r4 = container.export_openmetrics().execute(scores=r3.metric_scores)

    assert r1.passed is True
    assert r1.row_count == 120
    assert r1.metadata_start_drift_detected is True
    assert r2.passed is True
    assert r2.ledger.diff == 0
    assert r2.null_counts["django_5xx_rate"] == expected_nans
    assert r4.passed is True
    assert r4.raw_ledger.diff == 0
    assert r4.raw_ledger.kept_count == 120 * 10 - expected_nans
    assert r4.raw_ledger.omitted_count == expected_nans

    raw_om = tmp_path / "gold" / "openmetrics" / "raw_metrics.om"
    derived_om = tmp_path / "gold" / "openmetrics" / "derived_metrics.om"
    hash_raw_1 = _sha256(raw_om)
    hash_derived_1 = _sha256(derived_om)

    # Second run must produce byte-identical OpenMetrics artifacts (Idempotency)
    r3_b = container.analyze_gold().execute()
    container.export_openmetrics().execute(scores=r3_b.metric_scores)
    assert _sha256(raw_om) == hash_raw_1
    assert _sha256(derived_om) == hash_derived_1
    assert (tmp_path / "audit_logs" / "01_ingest_audit.md").exists()
    assert (tmp_path / "audit_logs" / "02_quality_report.md").exists()
    assert (tmp_path / "gold" / "anomaly_candidates.csv").exists()
    assert (tmp_path / "gold" / "cross_correlation_lags.csv").exists()


def test_cli_default_repo_root_resolves_shared_contracts_directory() -> None:
    from data_pipeline.infrastructure.cli import _default_repo_root

    root = _default_repo_root()
    assert (root / "packages" / "telemetry-contracts" / "metrics_registry.yaml").exists()
