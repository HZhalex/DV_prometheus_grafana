"""End-to-End tests requiring a live Dockerized Prometheus server with backfilled TSDB.

Excluded from fast CI via ``pytest -m "not e2e"``. Run locally after TSDB backfill:
    pytest apps/data-pipeline/tests -m e2e -v
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import requests

from data_pipeline.infrastructure.container import PipelineContainer, PipelinePaths

pytestmark = pytest.mark.e2e

REPO_ROOT = Path(__file__).resolve().parents[4]
PROMETHEUS_URL = os.environ.get("PROMETHEUS_URL", "http://localhost:9090").rstrip("/")


def test_live_prometheus_is_healthy_and_loaded_rule_groups() -> None:
    health = requests.get(f"{PROMETHEUS_URL}/-/healthy", timeout=5)
    ready = requests.get(f"{PROMETHEUS_URL}/-/ready", timeout=5)
    assert health.status_code == 200
    assert ready.status_code == 200

    rules_resp = requests.get(f"{PROMETHEUS_URL}/api/v1/rules", timeout=10)
    assert rules_resp.status_code == 200
    payload = rules_resp.json()
    assert payload["status"] == "success"
    group_names = {g["name"] for g in payload["data"]["groups"]}
    assert {
        "telemetry_derived_ratios_and_totals",
        "telemetry_rolling_1h_aggregations",
        "telemetry_statistical_anomaly_candidates",
        "telemetry_data_quality_guards",
    }.issubset(group_names)


def test_live_uc05_reconciliation_matches_silver_parquet_one_to_one() -> None:
    container = PipelineContainer(
        PipelinePaths.from_repo_root(REPO_ROOT),
        prometheus_url=PROMETHEUS_URL,
    )
    summary = container.reconcile_prometheus().execute()
    assert summary.passed is True
    assert len(summary.results) == 10

    by_metric = {r.metric: r for r in summary.results}
    assert by_metric["django_5xx_rate"].expected_count == 10943
    assert by_metric["django_5xx_rate"].actual_count == 10943
    assert by_metric["django_5xx_rate"].extra_timestamps == 0
    assert by_metric["django_5xx_rate"].missing_timestamps == 0


def test_live_backfilled_recording_rules_query_historical_window() -> None:
    container = PipelineContainer(
        PipelinePaths.from_repo_root(REPO_ROOT),
        prometheus_url=PROMETHEUS_URL,
    )
    rows = container.silver.read_validated_rows()
    assert rows
    start_ts = rows[0].timestamp_utc_sec
    end_ts = rows[-1].timestamp_utc_sec

    # Prometheus `create-blocks-from rules` applies a deterministic group-hash evaluation
    # offset inside [0, 60s), so the first minute boundary may fall before the first rule tick
    # (exact count is N-1 or N).
    ratio_points = container.prometheus.query_range(
        'prod_django_http_5xx_ratio:percent{source_mode="historical_backfill"}',
        start_ts,
        end_ts,
        60,
    )
    net_points = container.prometheus.query_range(
        'prod_network_total:bytes_per_second{source_mode="historical_backfill"}',
        start_ts,
        end_ts,
        60,
    )
    assert 10940 <= len(ratio_points) <= 10943
    assert len(rows) - 1 <= len(net_points) <= len(rows)

    for rolling_metric in (
        "prod_cpu_utilization_avg_1h:percent",
        "prod_memory_utilization_avg_1h:percent",
        "prod_celery_queue_depth_max_1h:tasks",
        "prod_websocket_avg_latency_p95_1h:seconds",
        "prod_django_5xx_missing_ratio_1h:percent",
    ):
        pts = container.prometheus.query_range(
            f'{rolling_metric}{{source_mode="historical_backfill"}}',
            start_ts,
            end_ts,
            60,
        )
        assert len(rows) - 1 <= len(pts) <= len(rows), (
            f"Unexpected sample count for {rolling_metric}: {len(pts)}"
        )
