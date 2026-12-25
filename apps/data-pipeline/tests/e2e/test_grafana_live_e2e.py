"""Live End-to-End tests for Grafana auto-provisioning and all 39 panel queries."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from data_pipeline.adapters.grafana_audit_adapter import run_live_grafana_audit
from data_pipeline.infrastructure.container import PipelineContainer, PipelinePaths

pytestmark = pytest.mark.e2e

REPO_ROOT = Path(__file__).resolve().parents[4]
GRAFANA_URL = os.environ.get("GRAFANA_URL", "http://localhost:3000").rstrip("/")


def test_live_grafana_provisions_4_dashboards_and_all_panel_queries_succeed() -> None:
    paths = PipelinePaths.from_repo_root(REPO_ROOT)
    container = PipelineContainer(paths)
    summary = run_live_grafana_audit(GRAFANA_URL, container.contract, paths.audit_dir)

    assert len(summary.dashboards_checked) == 4
    assert len(summary.queries) == 39
    failed = [q for q in summary.queries if not q.passed]
    assert not failed, f"Failed Grafana panel queries: {failed}"
    assert summary.passed is True
