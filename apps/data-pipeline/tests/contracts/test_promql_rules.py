"""Static PromQL & Prometheus Rules contract guard tests (ADR-004 & ADR-005).

Verifies that all YAML files in ``infra/prometheus/rules/`` remain synchronized
with ``packages/telemetry-contracts/`` and strictly obey ADR-004 (no ``rate()``,
``irate()``, or ``increase()`` on pre-aggregated gauges) and ADR-005 (honest
``ground_truth="none"`` labeling).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[4]
CONTRACTS_DIR = REPO_ROOT / "packages" / "telemetry-contracts"
RULES_DIR = REPO_ROOT / "infra" / "prometheus" / "rules"

pytestmark = pytest.mark.contract

_FORBIDDEN_RATE_CALL_RE = re.compile(r"\b(?:i?rate|increase)\s*\(\s*prod_")
_FORBIDDEN_GROUND_TRUTH_PHRASES = (
    "confirmed incident",
    "sự cố xác nhận",
    "sự cố đã xác nhận",
    "ground truth incident",
)


def _load_yaml(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _iter_rules(path: Path) -> list[dict[str, Any]]:
    doc = _load_yaml(path)
    rules: list[dict[str, Any]] = []
    for group in doc.get("groups", []):
        rules.extend(group.get("rules", []))
    return rules


def test_prometheus_rule_files_exist_and_have_valid_structure() -> None:
    for filename in ("recording_rules.yml", "alerting_rules.yml", "rules_test.yml"):
        path = RULES_DIR / filename
        assert path.exists(), f"Missing required Prometheus file: {path}"
        parsed = _load_yaml(path)
        assert isinstance(parsed, dict) and parsed

    assert len(_iter_rules(RULES_DIR / "recording_rules.yml")) >= 7
    assert len(_iter_rules(RULES_DIR / "alerting_rules.yml")) >= 9


def test_adr004_forbids_rate_irate_increase_on_preaggregated_prod_gauges() -> None:
    for rule_file in sorted(RULES_DIR.glob("*_rules.yml")):
        for rule in _iter_rules(rule_file):
            expr = str(rule.get("expr", ""))
            match = _FORBIDDEN_RATE_CALL_RE.search(expr)
            assert match is None, (
                f"ADR-004 violation in {rule_file.name}: forbidden '{match.group(0)}' in {expr!r}"
            )


def test_recording_rules_match_metrics_registry_contract() -> None:
    registry = _load_yaml(CONTRACTS_DIR / "metrics_registry.yaml")
    contract_recording = {
        m["prometheus_name"]
        for m in registry["derived_metrics"]
        if m["source_layer"] == "prometheus_recording_rule"
    }
    actual_recording = {
        str(rule["record"])
        for rule in _iter_rules(RULES_DIR / "recording_rules.yml")
        if "record" in rule
    }
    assert actual_recording == contract_recording


def test_alerting_rules_sync_exact_thresholds_with_anomaly_rules_contract() -> None:
    contract = _load_yaml(CONTRACTS_DIR / "anomaly_rules.yaml")
    thresholds = contract["alert_thresholds"]
    alerts = {
        str(rule["alert"]): rule
        for rule in _iter_rules(RULES_DIR / "alerting_rules.yml")
        if "alert" in rule
    }

    expected_expr_tokens: dict[str, tuple[str, ...]] = {
        "Django5xxRatioWarningCandidate": (
            f"> {thresholds['django_5xx_ratio_warning_pct']}",
            f"<= {thresholds['django_5xx_ratio_critical_pct']}",
        ),
        "Django5xxRatioCriticalCandidate": (f"> {thresholds['django_5xx_ratio_critical_pct']}",),
        "CeleryBacklogWarningCandidate": (
            f"> {thresholds['celery_queue_warning_tasks']}",
            f"<= {thresholds['celery_queue_critical_tasks']}",
        ),
        "CeleryBacklogCriticalCandidate": (f"> {thresholds['celery_queue_critical_tasks']}",),
        "WebSocketLatencyWarningCandidate": (
            f"> {thresholds['websocket_latency_warning_seconds']:.2f}",
            f"<= {thresholds['websocket_latency_critical_seconds']:.2f}",
        ),
        "WebSocketLatencyCriticalCandidate": (
            f"> {thresholds['websocket_latency_critical_seconds']:.2f}",
        ),
        "CpuUtilizationWarningCandidate": (
            f"> {thresholds['cpu_utilization_warning_pct']}",
            f"<= {thresholds['cpu_utilization_critical_pct']}",
        ),
        "CpuUtilizationCriticalCandidate": (f"> {thresholds['cpu_utilization_critical_pct']}",),
    }

    for alert_name, tokens in expected_expr_tokens.items():
        assert alert_name in alerts, f"Missing expected alert rule: {alert_name}"
        expr = str(alerts[alert_name]["expr"])
        for token in tokens:
            assert token in expr, f"Threshold {token!r} missing from {alert_name}: {expr!r}"

    gap_alert = alerts["Django5xxMissingDataGap"]
    assert gap_alert["for"] == f"{thresholds['missing_gap_warning_minutes']}m"


def test_adr005_alerting_rules_declare_no_ground_truth_and_honest_language() -> None:
    for rule in _iter_rules(RULES_DIR / "alerting_rules.yml"):
        labels = rule.get("labels", {})
        annotations = rule.get("annotations", {})
        assert labels.get("ground_truth") == "none", (
            f"ADR-005 violation: alert {rule.get('alert')} must set labels.ground_truth='none'"
        )
        combined_text = (
            f"{annotations.get('summary', '')} {annotations.get('description', '')}".lower()
        )
        for forbidden in _FORBIDDEN_GROUND_TRUTH_PHRASES:
            assert forbidden not in combined_text, (
                f"ADR-005 violation: forbidden phrase {forbidden!r} in {rule.get('alert')}"
            )
