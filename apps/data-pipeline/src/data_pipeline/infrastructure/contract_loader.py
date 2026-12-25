"""Contract loader validating shared YAML files against JSON Schemas at startup."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from data_pipeline.domain.entities import (
    AnomalyRuleConfig,
    DatasetExpectation,
    MetricSpec,
    PhysicalBounds,
    RollingRobustMadSpec,
    RollingZScoreSpec,
    TelemetryContract,
)


def _load_and_validate(contracts_dir: Path, yaml_name: str, schema_name: str) -> dict[str, Any]:
    """Load one YAML contract file and validate it against its JSON Schema.

    Args:
        contracts_dir: Path to ``packages/telemetry-contracts``.
        yaml_name: Contract YAML filename.
        schema_name: Schema JSON filename inside ``schemas/``.

    Returns:
        Validated dictionary payload.

    Raises:
        jsonschema.ValidationError: If the YAML violates its JSON Schema contract.
    """
    payload = yaml.safe_load((contracts_dir / yaml_name).read_text(encoding="utf-8"))
    schema = json.loads((contracts_dir / "schemas" / schema_name).read_text(encoding="utf-8"))
    jsonschema.validate(instance=payload, schema=schema)
    return dict(payload)


def load_telemetry_contract(contracts_dir: Path) -> TelemetryContract:
    """Parse and validate ``metrics_registry.yaml`` into a frozen ``TelemetryContract``.

    Args:
        contracts_dir: Path to ``packages/telemetry-contracts``.

    Returns:
        Validated ``TelemetryContract`` domain object.
    """
    data = _load_and_validate(
        contracts_dir, "metrics_registry.yaml", "metrics_registry.schema.json"
    )
    ds = data["dataset"]
    dataset_exp = DatasetExpectation(
        name=str(ds["name"]),
        repository_url=str(ds["repository_url"]),
        expected_rows=int(ds["expected_rows"]),
        expected_step_seconds=int(ds["expected_step_seconds"]),
        expected_actual_start_utc=str(ds["expected_actual_start_utc"]),
        expected_actual_end_utc=str(ds["expected_actual_end_utc"]),
        metadata_reported_start_utc=str(ds["metadata_reported_start_utc"]),
        has_ground_truth_labels=bool(ds["has_ground_truth_labels"]),
        expected_non_null_raw_samples=int(ds["expected_non_null_raw_samples"]),
    )

    raw_metrics: list[MetricSpec] = []
    for item in data["raw_metrics"]:
        bounds_raw = item["physical_bounds"]
        raw_metrics.append(
            MetricSpec(
                source_column=str(item["source_column"]),
                prometheus_name=str(item["prometheus_name"]),
                prometheus_type=str(item["prometheus_type"]),
                allow_promql_rate=bool(item["allow_promql_rate"]),
                unit_raw=str(item["unit_raw"]),
                grafana_unit=str(item["grafana_unit"]),
                null_policy=str(item["null_policy"]),
                grafana_connect_nulls=bool(item["grafana_connect_nulls"]),
                expected_null_count=int(item.get("expected_null_count", 0)),
                physical_bounds=PhysicalBounds(
                    min_val=float(bounds_raw["min"]),
                    max_val=(None if bounds_raw["max"] is None else float(bounds_raw["max"])),
                ),
                labels={str(k): str(v) for k, v in item["labels"].items()},
                help_text=str(item["help"]),
            )
        )

    modes = data["source_modes"]
    return TelemetryContract(
        contract_version=str(data["contract_version"]),
        dataset=dataset_exp,
        historical_mode_label=str(modes["historical_backfill"]),
        live_replay_mode_label=str(modes["live_replay"]),
        raw_metrics=tuple(raw_metrics),
    )


def load_anomaly_rules(contracts_dir: Path) -> AnomalyRuleConfig:
    """Parse and validate ``anomaly_rules.yaml`` into a frozen ``AnomalyRuleConfig``.

    Args:
        contracts_dir: Path to ``packages/telemetry-contracts``.

    Returns:
        Validated ``AnomalyRuleConfig`` domain object.
    """
    data = _load_and_validate(contracts_dir, "anomaly_rules.yaml", "anomaly_rules.schema.json")
    z_raw = data["detectors"]["rolling_zscore"]
    mad_raw = data["detectors"]["rolling_robust_mad"]
    cc_raw = data["cross_correlation"]
    rec_raw = data["reconciliation"]

    return AnomalyRuleConfig(
        contract_version=str(data["contract_version"]),
        ground_truth_disclaimer=str(data["ground_truth_disclaimer"]),
        rolling_zscore=RollingZScoreSpec(
            windows_minutes=tuple(int(w) for w in z_raw["windows_minutes"]),
            threshold_abs=float(z_raw["threshold_abs"]),
            min_periods=int(z_raw["min_periods"]),
        ),
        rolling_robust_mad=RollingRobustMadSpec(
            windows_minutes=tuple(int(w) for w in mad_raw["windows_minutes"]),
            scale_factor=float(mad_raw["scale_factor"]),
            threshold_abs=float(mad_raw["threshold_abs"]),
            min_periods=int(mad_raw["min_periods"]),
            eps=float(mad_raw["eps"]),
        ),
        max_lag_minutes=int(cc_raw["max_lag_minutes"]),
        cross_correlation_pairs=tuple((str(a), str(b)) for a, b in cc_raw["pairs"]),
        reconciliation_max_abs_diff=float(rec_raw["max_abs_diff"]),
        require_exact_sample_count=bool(rec_raw["require_exact_sample_count"]),
    )
