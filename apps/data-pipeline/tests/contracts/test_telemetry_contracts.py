"""Contract validation tests for packages/telemetry-contracts/ (Single Source of Truth)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema
import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[4]
CONTRACTS_DIR = REPO_ROOT / "packages" / "telemetry-contracts"
SCHEMAS_DIR = CONTRACTS_DIR / "schemas"

pytestmark = pytest.mark.contract


def _load_yaml(filename: str) -> dict[str, Any]:
    return yaml.safe_load((CONTRACTS_DIR / filename).read_text(encoding="utf-8"))


def _load_schema(filename: str) -> dict[str, Any]:
    return json.loads((SCHEMAS_DIR / filename).read_text(encoding="utf-8"))


def test_metrics_registry_valid_yaml_matches_json_schema() -> None:
    registry = _load_yaml("metrics_registry.yaml")
    schema = _load_schema("metrics_registry.schema.json")
    jsonschema.validate(instance=registry, schema=schema)


def test_anomaly_rules_valid_yaml_matches_json_schema() -> None:
    rules = _load_yaml("anomaly_rules.yaml")
    schema = _load_schema("anomaly_rules.schema.json")
    jsonschema.validate(instance=rules, schema=schema)


def test_metrics_registry_raw_metrics_enforce_adr003_and_adr004() -> None:
    registry = _load_yaml("metrics_registry.yaml")
    raw_metrics = registry["raw_metrics"]
    assert len(raw_metrics) == 10

    expected_nulls = sum(int(m.get("expected_null_count", 0)) for m in raw_metrics)
    total_cells = int(registry["dataset"]["expected_rows"]) * len(raw_metrics)
    assert total_cells - expected_nulls == int(registry["dataset"]["expected_non_null_raw_samples"])

    for metric in raw_metrics:
        assert metric["prometheus_type"] == "gauge"
        assert metric["allow_promql_rate"] is False
        assert metric["null_policy"] == "omit_never_zero"
        assert metric["grafana_connect_nulls"] is False


def test_labels_vi_bilingual_config_covers_all_metrics_and_dashboards() -> None:
    registry = _load_yaml("metrics_registry.yaml")
    labels = _load_yaml("labels_vi.yaml")

    raw_cols = {m["source_column"] for m in registry["raw_metrics"]}
    assert raw_cols.issubset(set(labels["metrics"].keys()))
    assert len(labels["dashboards"]) == 4
    assert labels["language_mode"] == "bilingual_technical"


def test_cross_correlation_pairs_all_reference_declared_raw_metrics() -> None:
    registry = _load_yaml("metrics_registry.yaml")
    rules = _load_yaml("anomaly_rules.yaml")
    valid_cols = {m["source_column"] for m in registry["raw_metrics"]}

    for pair in rules["cross_correlation"]["pairs"]:
        assert len(pair) == 2
        assert pair[0] in valid_cols
        assert pair[1] in valid_cols
        assert pair[0] != pair[1]
