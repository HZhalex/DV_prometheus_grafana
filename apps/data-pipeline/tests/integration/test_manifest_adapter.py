"""Integration tests for dataset_manifest.json generation and SHA-256 provenance."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from data_pipeline.adapters.manifest_adapter import (
    build_dataset_manifest,
    write_dataset_manifest,
)
from data_pipeline.infrastructure.contract_loader import load_telemetry_contract

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[4]
CONTRACTS_DIR = REPO_ROOT / "packages" / "telemetry-contracts"


def test_build_dataset_manifest_hashes_contracts_rules_dashboards_and_layers(
    tmp_path: Path,
) -> None:
    contract = load_telemetry_contract(CONTRACTS_DIR)

    silver_dir = tmp_path / "silver"
    quarantine_dir = tmp_path / "quarantine"
    gold_dir = tmp_path / "gold"
    om_dir = gold_dir / "openmetrics"
    audit_dir = tmp_path / "audit_logs"
    for d in (silver_dir, quarantine_dir, om_dir, audit_dir):
        d.mkdir(parents=True, exist_ok=True)

    df = pd.DataFrame(
        {
            "timestamp": pd.to_datetime([1780185600, 1780185660], unit="s", utc=True),
            "django_rps": [10.0, 12.0],
            "django_5xx_rate": [None, 0.0],
        }
    )
    df.to_parquet(silver_dir / "telemetry_validated.parquet", index=False)
    (om_dir / "raw_metrics.om").write_text(
        "# TYPE prod_django_requests_per_second gauge\n"
        'prod_django_requests_per_second{source_mode="historical_backfill"} 10 1780185600\n'
        "# EOF\n",
        encoding="utf-8",
    )
    (audit_dir / "06_prometheus_reconciliation.md").write_text(
        "# UC-05\n- **Kết quả tổng hợp:** `PASS`\n",
        encoding="utf-8",
    )

    manifest = build_dataset_manifest(
        REPO_ROOT,
        contract,
        bronze_dir=tmp_path / "bronze",
        silver_dir=silver_dir,
        quarantine_dir=quarantine_dir,
        gold_dir=gold_dir,
        audit_dir=audit_dir,
    )

    assert manifest["project"] == "dv_prometheus_grafana"
    assert manifest["dataset"]["has_ground_truth_labels"] is False
    assert manifest["medallion_layers"]["silver"]["rows"] == 2
    assert manifest["medallion_layers"]["silver"]["null_counts_by_metric"]["django_5xx_rate"] == 1
    assert manifest["medallion_layers"]["gold"]["openmetrics_raw_samples"] == 1
    assert manifest["medallion_layers"]["prometheus_reconciliation"]["passed"] is True
    assert len(manifest["artifacts_sha256"]["grafana_dashboards"]) == 4
    assert "metrics_registry.yaml" in manifest["artifacts_sha256"]["telemetry_contracts"]
    assert (
        "rules/recording_rules.yml" in manifest["artifacts_sha256"]["prometheus_config_and_rules"]
    )


def test_write_dataset_manifest_emits_valid_json_file(tmp_path: Path) -> None:
    contract = load_telemetry_contract(CONTRACTS_DIR)
    out = tmp_path / "dataset_manifest.json"
    written = write_dataset_manifest(REPO_ROOT, contract, output_path=out)
    assert written == out
    parsed = json.loads(out.read_text(encoding="utf-8"))
    assert parsed["manifest_schema_version"] == "1.0.0"
    assert len(parsed["artifacts_sha256"]["grafana_dashboards"]) == 4
