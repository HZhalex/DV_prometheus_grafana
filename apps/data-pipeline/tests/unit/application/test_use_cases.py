"""Pure unit tests for all 5 Clean Architecture Use Cases (UC-01..UC-05) using Fake Ports."""

from __future__ import annotations

import math

import pytest

from conftest import (
    FakeAuditPort,
    FakeBronzePort,
    FakeGoldPort,
    FakePrometheusPort,
    FakeSilverPort,
)
from data_pipeline.application.analyze_gold import AnalyzeGoldUseCase
from data_pipeline.application.export_openmetrics import ExportOpenMetricsUseCase
from data_pipeline.application.ingest_verify import IngestVerifyUseCase
from data_pipeline.application.reconcile_prometheus import ReconcilePrometheusUseCase
from data_pipeline.application.validate_silver import ValidateSilverUseCase
from data_pipeline.domain.entities import (
    AnomalyRuleConfig,
    TelemetryContract,
    TelemetryRow,
)

pytestmark = pytest.mark.unit


def _build_synthetic_35min_rows() -> list[TelemetryRow]:
    base = 1780185600  # 2026-05-31T00:00:00Z
    rps_series = [100.0 + 15.0 * math.sin(i * 0.4) + (220.0 if i == 26 else 0.0) for i in range(35)]
    rows: list[TelemetryRow] = []
    for i in range(35):
        rps = rps_series[i]
        # CPU follows django_rps with +2 min lag (surge at 26 -> CPU spike at 28)
        lead_rps = rps_series[i - 2] if i >= 2 else 100.0
        cpu = min(98.0, 15.0 + 0.25 * (lead_rps - 80.0))
        err = None if i in (0, 5, 6) else (0.0 if i != 28 else 9.5)
        depth = 1000.0 + 20.0 * i
        rows.append(
            TelemetryRow(
                timestamp_utc_sec=base + 60 * i,
                values={
                    "django_rps": rps,
                    "django_5xx_rate": err,
                    "cpu_utilization": cpu,
                    "celery_queue_depth": depth,
                },
            )
        )
    return rows


def test_uc01_ingest_verify_passes_and_detects_metadata_start_drift(
    sample_contract: TelemetryContract,
) -> None:
    rows = _build_synthetic_35min_rows()
    bronze = FakeBronzePort(rows=rows)
    audit = FakeAuditPort()

    summary = IngestVerifyUseCase(bronze, audit, sample_contract).execute()

    assert summary.passed is True
    assert summary.row_count == 35
    assert summary.duplicate_timestamps == 0
    assert summary.non_step_gaps == 0
    assert summary.metadata_start_drift_detected is True
    assert all(cnt == 0 for cnt in summary.raw_vs_merged_mismatches.values())
    assert "01_ingest_audit.md" in audit.reports


def test_uc02_validate_silver_conserves_rows_and_preserves_nan_without_imputation(
    sample_contract: TelemetryContract,
) -> None:
    rows = _build_synthetic_35min_rows()
    # Inject 1 invalid out-of-bounds row (cpu > 100)
    rows.append(
        TelemetryRow(
            timestamp_utc_sec=rows[-1].timestamp_utc_sec + 60,
            values={
                "django_rps": 100.0,
                "django_5xx_rate": 0.0,
                "cpu_utilization": 105.0,
                "celery_queue_depth": 100.0,
            },
        )
    )
    bronze = FakeBronzePort(rows=rows)
    silver = FakeSilverPort()
    audit = FakeAuditPort()

    summary = ValidateSilverUseCase(bronze, silver, audit, sample_contract).execute()

    assert summary.passed is True
    assert summary.ledger.diff == 0
    assert summary.ledger.input_count == 36
    assert summary.ledger.kept_count == 35
    assert summary.ledger.quarantined_count == 1
    assert summary.null_counts["django_5xx_rate"] == 3
    assert len(summary.gap_runs["django_5xx_rate"]) == 2  # {0} and {5,6}
    assert "02_quality_report.md" in audit.reports


def test_uc03_analyze_gold_detects_spike_candidates_and_leading_lag(
    sample_contract: TelemetryContract,
    sample_anomaly_rules: AnomalyRuleConfig,
) -> None:
    rows = _build_synthetic_35min_rows()
    silver = FakeSilverPort(initial_rows=rows)
    gold = FakeGoldPort()

    summary = AnalyzeGoldUseCase(silver, gold, sample_contract, sample_anomaly_rules).execute()

    assert summary.row_count == 35
    assert summary.candidates_per_metric["cpu_utilization"] >= 1
    assert summary.candidates_per_metric["django_5xx_rate"] >= 1
    assert gold.enriched_count == 35
    assert len(gold.correlations) == 2
    rps_cpu_corr = next(c for c in gold.correlations if c.metric_b == "cpu_utilization")
    assert rps_cpu_corr.best_lag_minutes == 2


def test_uc04_export_openmetrics_conserves_non_null_samples_exactly(
    sample_contract: TelemetryContract,
    sample_anomaly_rules: AnomalyRuleConfig,
) -> None:
    rows = _build_synthetic_35min_rows()
    silver = FakeSilverPort(initial_rows=rows)
    gold = FakeGoldPort()
    analysis = AnalyzeGoldUseCase(silver, gold, sample_contract, sample_anomaly_rules).execute()

    export = ExportOpenMetricsUseCase(silver, gold, sample_contract).execute(
        scores=analysis.metric_scores
    )

    # 35 rows * 4 metrics = 140 cells; 3 NaNs omitted -> 137 emitted
    assert export.passed is True
    assert export.raw_ledger.diff == 0
    assert export.raw_ledger.kept_count == 137
    assert export.raw_ledger.omitted_count == 3
    assert export.derived_samples_emitted > 0
    assert "raw_metrics.om" in gold.openmetrics_files
    assert "derived_metrics.om" in gold.openmetrics_files
    assert gold.openmetrics_files["raw_metrics.om"][-1] == "# EOF"


def test_uc05_reconcile_prometheus_verifies_exact_non_null_parity(
    sample_contract: TelemetryContract,
    sample_anomaly_rules: AnomalyRuleConfig,
) -> None:
    rows = _build_synthetic_35min_rows()
    silver = FakeSilverPort(initial_rows=rows)
    audit = FakeAuditPort()

    # Build Fake Prometheus returning exact non-null values from Silver
    prom_data: dict[str, dict[int, float]] = {}
    for spec in sample_contract.raw_metrics:
        prom_data[spec.prometheus_name] = {
            r.timestamp_utc_sec: val
            for r in rows
            if (val := r.values.get(spec.source_column)) is not None
        }
    prom = FakePrometheusPort(prom_data)

    summary = ReconcilePrometheusUseCase(
        silver, prom, audit, sample_contract, sample_anomaly_rules
    ).execute()

    assert summary.passed is True
    assert len(summary.results) == 4
    err_res = next(r for r in summary.results if r.metric == "django_5xx_rate")
    assert err_res.expected_count == 32
    assert err_res.actual_count == 32
    assert all('source_mode="historical_backfill"' in q for q in prom.queries_executed)
    assert "06_prometheus_reconciliation.md" in audit.reports
