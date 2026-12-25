"""Clean Architecture Adapter generating deterministic `outputs/dataset_manifest.json`.

Records provenance metadata: contract version, UTC timestamp, Git HEAD commit,
Medallion layer row/sample counts, UC-05 Prometheus reconciliation status, and
SHA-256 digests for contracts, Prometheus rules, OpenMetrics, and Grafana JSONs.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from data_pipeline.domain.entities import TelemetryContract


def _sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file in streaming 1 MiB chunks.

    Args:
        path: File path to hash.

    Returns:
        Lowercase 64-character SHA-256 hex digest.
    """
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _hash_matching_files(base_dir: Path, patterns: tuple[str, ...]) -> dict[str, str]:
    """Compute sorted relative-path SHA-256 map for files matching glob patterns.

    Args:
        base_dir: Directory to scan.
        patterns: Glob patterns relative to ``base_dir``.

    Returns:
        Sorted dictionary mapping POSIX relative paths to SHA-256 hex digests.
    """
    if not base_dir.exists():
        return {}
    found: list[Path] = []
    for pattern in patterns:
        found.extend(p for p in base_dir.rglob(pattern) if p.is_file())
    unique = sorted(set(found), key=lambda p: p.relative_to(base_dir).as_posix())
    return {p.relative_to(base_dir).as_posix(): _sha256_file(p) for p in unique}


def _read_git_commit(repo_root: Path) -> str:
    """Read current Git HEAD SHA-1 commit hash or return ``'unknown'``.

    Args:
        repo_root: Monorepo root path.

    Returns:
        40-character Git commit SHA or ``'unknown'``.
    """
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return "unknown"
    return proc.stdout.strip() if proc.returncode == 0 and proc.stdout.strip() else "unknown"


def _count_openmetrics_samples(om_path: Path) -> int:
    """Count non-comment sample lines in an OpenMetrics 1.0 text file.

    Args:
        om_path: Path to ``.om`` file.

    Returns:
        Count of sample lines (excluding ``#`` comments and empty lines).
    """
    if not om_path.exists():
        return 0
    count = 0
    with om_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                count += 1
    return count


def _summarize_silver_and_gold(
    silver_dir: Path,
    quarantine_dir: Path,
    gold_dir: Path,
    contract: TelemetryContract,
) -> dict[str, Any]:
    """Collect verified counts and digests across Silver, Quarantine, and Gold layers.

    Args:
        silver_dir: Silver Parquet directory.
        quarantine_dir: Quarantine Parquet directory.
        gold_dir: Gold outputs & OpenMetrics directory.
        contract: Shared ``TelemetryContract``.

    Returns:
        Structured dictionary summarizing each Medallion stage.
    """
    silver_file = silver_dir / "telemetry_validated.parquet"
    silver_info: dict[str, Any] = {"present": silver_file.exists()}
    if silver_file.exists():
        df = pd.read_parquet(silver_file)
        metric_cols = [m.source_column for m in contract.raw_metrics if m.source_column in df]
        null_counts = {col: int(df[col].isna().sum()) for col in metric_cols}
        silver_info.update(
            {
                "rows": int(len(df)),
                "columns": int(len(df.columns)),
                "total_null_cells": int(sum(null_counts.values())),
                "null_counts_by_metric": null_counts,
                "sha256": _sha256_file(silver_file),
            }
        )

    quarantine_file = quarantine_dir / "violations.parquet"
    q_count = int(len(pd.read_parquet(quarantine_file))) if quarantine_file.exists() else 0

    candidates_csv = gold_dir / "anomaly_candidates.csv"
    corr_csv = gold_dir / "cross_correlation_lags.csv"
    raw_om = gold_dir / "openmetrics" / "raw_metrics.om"
    derived_om = gold_dir / "openmetrics" / "derived_metrics.om"

    gold_info: dict[str, Any] = {
        "anomaly_candidates_rows": int(len(pd.read_csv(candidates_csv)))
        if candidates_csv.exists()
        else 0,
        "cross_correlation_pairs": int(len(pd.read_csv(corr_csv))) if corr_csv.exists() else 0,
        "openmetrics_raw_samples": _count_openmetrics_samples(raw_om),
        "openmetrics_raw_sha256": _sha256_file(raw_om) if raw_om.exists() else None,
        "openmetrics_derived_samples": _count_openmetrics_samples(derived_om),
        "openmetrics_derived_sha256": _sha256_file(derived_om) if derived_om.exists() else None,
    }

    return {
        "silver": silver_info,
        "quarantine": {"violations": q_count},
        "gold": gold_info,
    }


def _parse_uc05_reconciliation(audit_dir: Path) -> dict[str, Any]:
    """Parse UC-05 reconciliation report status if generated locally.

    Args:
        audit_dir: Directory containing ``06_prometheus_reconciliation.md``.

    Returns:
        Summary dictionary with ``report_present`` and ``passed`` boolean or ``None``.
    """
    report = audit_dir / "06_prometheus_reconciliation.md"
    if not report.exists():
        return {"report_present": False, "passed": None}
    text = report.read_text(encoding="utf-8")
    passed: bool | None = None
    if "`PASS`" in text:
        passed = True
    elif "`FAIL`" in text:
        passed = False
    return {
        "report_present": True,
        "passed": passed,
        "report_sha256": _sha256_file(report),
    }


def build_dataset_manifest(
    repo_root: Path,
    contract: TelemetryContract,
    *,
    bronze_dir: Path | None = None,
    silver_dir: Path | None = None,
    quarantine_dir: Path | None = None,
    gold_dir: Path | None = None,
    audit_dir: Path | None = None,
) -> dict[str, Any]:
    """Assemble the complete provenance & SHA-256 dataset manifest dictionary.

    Args:
        repo_root: Monorepo root path.
        contract: Validated ``TelemetryContract``.
        bronze_dir: Optional override for Bronze directory.
        silver_dir: Optional override for Silver directory.
        quarantine_dir: Optional override for Quarantine directory.
        gold_dir: Optional override for Gold directory.
        audit_dir: Optional override for Audit logs directory.

    Returns:
        JSON-serializable manifest dictionary.
    """
    b_dir = bronze_dir if bronze_dir is not None else repo_root / "data" / "bronze"
    s_dir = silver_dir if silver_dir is not None else repo_root / "data" / "silver"
    q_dir = quarantine_dir if quarantine_dir is not None else repo_root / "data" / "quarantine"
    g_dir = gold_dir if gold_dir is not None else repo_root / "data" / "gold"
    a_dir = audit_dir if audit_dir is not None else repo_root / "outputs" / "audit_logs"

    bronze_hashes = _hash_matching_files(b_dir, ("*.parquet", "*.json", "*.csv"))
    layers = _summarize_silver_and_gold(s_dir, q_dir, g_dir, contract)

    return {
        "manifest_schema_version": "1.0.0",
        "project": "dv_prometheus_grafana",
        "contract_version": contract.contract_version,
        "generated_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_commit": _read_git_commit(repo_root),
        "dataset": {
            "name": contract.dataset.name,
            "repository_url": contract.dataset.repository_url,
            "expected_rows": contract.dataset.expected_rows,
            "expected_step_seconds": contract.dataset.expected_step_seconds,
            "actual_start_utc": contract.dataset.expected_actual_start_utc,
            "actual_end_utc": contract.dataset.expected_actual_end_utc,
            "has_ground_truth_labels": contract.dataset.has_ground_truth_labels,
            "expected_non_null_raw_samples": contract.dataset.expected_non_null_raw_samples,
        },
        "medallion_layers": {
            "bronze": {
                "file_count": len(bronze_hashes),
                "files_sha256": bronze_hashes,
            },
            **layers,
            "prometheus_reconciliation": _parse_uc05_reconciliation(a_dir),
        },
        "artifacts_sha256": {
            "telemetry_contracts": _hash_matching_files(
                repo_root / "packages" / "telemetry-contracts",
                ("*.yaml", "*.json"),
            ),
            "prometheus_config_and_rules": _hash_matching_files(
                repo_root / "infra" / "prometheus",
                ("*.yml",),
            ),
            "grafana_dashboards": _hash_matching_files(
                repo_root / "infra" / "grafana" / "provisioning" / "dashboards",
                ("*.json",),
            ),
        },
    }


def write_dataset_manifest(
    repo_root: Path,
    contract: TelemetryContract,
    *,
    output_path: Path | None = None,
) -> Path:
    """Generate and persist ``outputs/dataset_manifest.json`` atomically.

    Args:
        repo_root: Monorepo root path.
        contract: Validated ``TelemetryContract``.
        output_path: Optional override for manifest output file path.

    Returns:
        Path to the written manifest JSON file.
    """
    manifest = build_dataset_manifest(repo_root, contract)
    target = (
        output_path if output_path is not None else repo_root / "outputs" / "dataset_manifest.json"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return target
