/**
 * Clean Architecture Domain Contracts for Grafana Dashboards-as-Code.
 * Zero I/O or external framework imports (ADR-001).
 */

export interface PhysicalBounds {
  readonly min: number;
  readonly max: number | null;
}

export interface MetricLabels {
  readonly tier: "app" | "worker" | "infra";
  readonly subsystem: "django" | "websocket" | "celery" | "compute" | "network";
  readonly signal: "rate" | "error" | "duration" | "utilization" | "saturation" | "throughput";
}

export interface RawMetricSpec {
  readonly source_column: string;
  readonly prometheus_name: string;
  readonly prometheus_type: "gauge";
  readonly allow_promql_rate: false;
  readonly unit_raw: string;
  readonly grafana_unit: "reqps" | "Bps" | "s" | "percent" | "short";
  readonly null_policy: "omit_never_zero";
  readonly grafana_connect_nulls: boolean;
  readonly expected_null_count?: number;
  readonly physical_bounds: PhysicalBounds;
  readonly labels: MetricLabels;
  readonly help: string;
}

export interface DerivedMetricSpec {
  readonly prometheus_name: string;
  readonly prometheus_type: "gauge";
  readonly source_layer: "prometheus_recording_rule" | "gold_openmetrics_export";
  readonly grafana_unit: string;
  readonly help: string;
}

export interface DatasetSpec {
  readonly name: string;
  readonly repository_url: string;
  readonly expected_rows: number;
  readonly expected_step_seconds: number;
  readonly expected_actual_start_utc: string;
  readonly expected_actual_end_utc: string;
  readonly metadata_reported_start_utc: string;
  readonly has_ground_truth_labels: boolean;
  readonly expected_non_null_raw_samples: number;
}

export interface MetricsRegistryContract {
  readonly contract_version: string;
  readonly dataset: DatasetSpec;
  readonly source_modes: {
    readonly historical_backfill: string;
    readonly live_replay: string;
  };
  readonly raw_metrics: readonly RawMetricSpec[];
  readonly derived_metrics: readonly DerivedMetricSpec[];
}

export interface AlertThresholdsContract {
  readonly django_5xx_ratio_warning_pct: number;
  readonly django_5xx_ratio_critical_pct: number;
  readonly celery_queue_warning_tasks: number;
  readonly celery_queue_critical_tasks: number;
  readonly websocket_latency_warning_seconds: number;
  readonly websocket_latency_critical_seconds: number;
  readonly cpu_utilization_warning_pct: number;
  readonly cpu_utilization_critical_pct: number;
  readonly missing_gap_warning_minutes: number;
}

export interface AnomalyRulesContract {
  readonly contract_version: string;
  readonly ground_truth_disclaimer: string;
  readonly detectors: {
    readonly rolling_zscore: {
      readonly windows_minutes: readonly number[];
      readonly threshold_abs: number;
      readonly min_periods: number;
    };
    readonly rolling_robust_mad: {
      readonly windows_minutes: readonly number[];
      readonly scale_factor: number;
      readonly threshold_abs: number;
      readonly min_periods: number;
      readonly eps: number;
    };
  };
  readonly cross_correlation: {
    readonly max_lag_minutes: number;
    readonly pairs: readonly (readonly [string, string])[];
  };
  readonly alert_thresholds: AlertThresholdsContract;
}

export interface DashboardMetaLabel {
  readonly uid: string;
  readonly title: string;
  readonly description: string;
}

export interface LabelsViContract {
  readonly language_mode: string;
  readonly tiers: Record<string, string>;
  readonly subsystems: Record<string, string>;
  readonly metrics: Record<string, string>;
  readonly dashboards: {
    readonly executive_overview: DashboardMetaLabel;
    readonly app_and_celery: DashboardMetaLabel;
    readonly infra_saturation: DashboardMetaLabel;
    readonly data_quality_anomaly: DashboardMetaLabel;
  };
  readonly warnings: {
    readonly no_ground_truth: string;
    readonly missing_5xx_policy: string;
  };
}

export interface TelemetryContracts {
  readonly registry: MetricsRegistryContract;
  readonly anomalyRules: AnomalyRulesContract;
  readonly labelsVi: LabelsViContract;
}

export const PROMETHEUS_DATASOURCE_UID = "prometheus-main";
export const PROMETHEUS_DATASOURCE_REF = {
  type: "prometheus",
  uid: PROMETHEUS_DATASOURCE_UID,
} as const;

export function requireRawMetric(
  contracts: TelemetryContracts,
  sourceColumn: string,
): RawMetricSpec {
  const found = contracts.registry.raw_metrics.find((m) => m.source_column === sourceColumn);
  if (!found) {
    throw new Error(`Missing raw metric specification in contract: ${sourceColumn}`);
  }
  return found;
}
