/**
 * Dashboard 02: Application & Async Worker Deep-Dive (Django · WebSocket · Celery).
 * Output: infra/grafana/provisioning/dashboards/02_app_celery_deepdive.json
 */

import type * as dashboard from "@grafana/grafana-foundation-sdk/dashboard";
import type { TelemetryContracts } from "../../domain/contracts.js";
import { requireRawMetric } from "../../domain/contracts.js";
import { SEMANTIC_PALETTE } from "../../domain/vizPolicy.js";
import {
  createBaseDashboard,
  makeRow,
  makeTimeSeriesPanel,
} from "../panelHelpers.js";

export function buildAppCeleryDeepDive(contracts: TelemetryContracts): dashboard.Dashboard {
  const meta = contracts.labelsVi.dashboards.app_and_celery;
  const t = contracts.anomalyRules.alert_thresholds;
  const zThresh = contracts.anomalyRules.detectors.rolling_zscore.threshold_abs;

  const djangoRps = requireRawMetric(contracts, "django_rps");
  const django5xx = requireRawMetric(contracts, "django_5xx_rate");
  const wsRps = requireRawMetric(contracts, "websocket_rps");
  const wsLatency = requireRawMetric(contracts, "websocket_avg_latency");
  const celeryDepth = requireRawMetric(contracts, "celery_queue_depth");
  const celeryFail = requireRawMetric(contracts, "celery_failure_rate");

  return createBaseDashboard(meta, ["application", "django", "websocket", "celery"], contracts)
    .withRow(makeRow(1, "1. Django Web API — Lưu lượng & Lỗi HTTP 5xx (Bảo toàn No Data)", 0))
    .withPanel(
      makeTimeSeriesPanel({
        id: 2,
        title: "Django Request Rate (django_rps)",
        description: "Tần suất yêu cầu HTTP tổng hợp (pre-aggregated gauge, không gọi rate() theo ADR-004)",
        unit: djangoRps.grafana_unit,
        min: 0,
        gridPos: { x: 0, y: 1, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: `${djangoRps.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "Django RPS (req/s)",
            color: SEMANTIC_PALETTE.primaryBlue,
          },
        ],
      }),
    )
    .withPanel(
      makeTimeSeriesPanel({
        id: 3,
        title: "Django HTTP 5xx Rate (err/s) — Không nội suy 18 cụm thiếu",
        description:
          "Chuỗi lỗi HTTP 5xx gốc có 1.654 phút thiếu (cụm dài nhất 337 phút). Hiển thị đúng khoảng trống No Data.",
        unit: django5xx.grafana_unit,
        min: 0,
        decimals: 3,
        gridPos: { x: 12, y: 1, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: `${django5xx.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "Django 5xx Rate (err/s)",
            color: SEMANTIC_PALETTE.criticalVermilion,
          },
        ],
      }),
    )
    .withRow(makeRow(4, "2. Tỷ lệ Lỗi 5xx (%) & Độ trễ WebSocket (Latency + Rolling P95 1h)", 9))
    .withPanel(
      makeTimeSeriesPanel({
        id: 5,
        title: "Django HTTP 5xx Error Ratio (%)",
        description: "Tỷ lệ phần trăm lỗi 5xx / RPS kèm đường ngưỡng ứng viên bất thường 0,5% & 2,0%",
        unit: "percent",
        min: 0,
        decimals: 2,
        thresholds: {
          warning: t.django_5xx_ratio_warning_pct,
          critical: t.django_5xx_ratio_critical_pct,
        },
        gridPos: { x: 0, y: 10, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: 'prod_django_http_5xx_ratio:percent{source_mode="$source_mode"}',
            legendFormat: "Django 5xx Ratio (%)",
            color: SEMANTIC_PALETTE.criticalVermilion,
          },
        ],
      }),
    )
    .withPanel(
      makeTimeSeriesPanel({
        id: 6,
        title: "WebSocket Avg Latency (s) & Rolling P95 1h",
        description: "So sánh độ trễ từng phút với phân vị 95 cuộn 1 giờ (Recording Rule quantile_over_time)",
        unit: wsLatency.grafana_unit,
        min: 0,
        decimals: 3,
        thresholds: {
          warning: t.websocket_latency_warning_seconds,
          critical: t.websocket_latency_critical_seconds,
        },
        gridPos: { x: 12, y: 10, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: `${wsLatency.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "WebSocket Avg Latency (s)",
            color: SEMANTIC_PALETTE.skyBlue,
          },
          {
            refId: "B",
            expr: 'prod_websocket_avg_latency_p95_1h:seconds{source_mode="$source_mode"}',
            legendFormat: "WebSocket P95 1h (s)",
            color: SEMANTIC_PALETTE.warningAmber,
          },
        ],
      }),
    )
    .withRow(makeRow(7, "3. WebSocket Throughput & Tầng Worker Bất đồng bộ (Celery)", 18))
    .withPanel(
      makeTimeSeriesPanel({
        id: 8,
        title: "WebSocket Request Rate (websocket_rps)",
        description: "Tần suất yêu cầu WebSocket theo chu kỳ ngày/đêm (req/s)",
        unit: wsRps.grafana_unit,
        min: 0,
        gridPos: { x: 0, y: 19, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: `${wsRps.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "WebSocket RPS (req/s)",
            color: SEMANTIC_PALETTE.healthyTeal,
          },
        ],
      }),
    )
    .withPanel(
      makeTimeSeriesPanel({
        id: 9,
        title: "Celery Queue Depth & Đỉnh Cuộn 1h (tasks)",
        description: "Độ sâu hàng đợi Celery và đường đỉnh cuộn 1h (Recording Rule max_over_time)",
        unit: celeryDepth.grafana_unit,
        min: 0,
        decimals: 0,
        thresholds: {
          warning: t.celery_queue_warning_tasks,
          critical: t.celery_queue_critical_tasks,
        },
        gridPos: { x: 12, y: 19, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: `${celeryDepth.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "Celery Queue Depth (tasks)",
            color: SEMANTIC_PALETTE.accentMagenta,
          },
          {
            refId: "B",
            expr: 'prod_celery_queue_depth_max_1h:tasks{source_mode="$source_mode"}',
            legendFormat: "Celery Peak 1h (tasks)",
            color: SEMANTIC_PALETTE.neutralSlate,
          },
        ],
      }),
    )
    .withRow(makeRow(10, "4. Lỗi Tác vụ Celery & Điểm Ứng viên Bất thường Thống kê (App + Worker)", 27))
    .withPanel(
      makeTimeSeriesPanel({
        id: 11,
        title: "Celery Task Failure Rate (fail/s)",
        description: "Tần suất tác vụ Celery thất bại (pre-aggregated gauge, fail/s)",
        unit: celeryFail.grafana_unit,
        min: 0,
        decimals: 3,
        gridPos: { x: 0, y: 28, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: `${celeryFail.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "Celery Failure Rate (fail/s)",
            color: SEMANTIC_PALETTE.warningAmber,
          },
        ],
      }),
    )
    .withPanel(
      makeTimeSeriesPanel({
        id: 12,
        title: "Ứng viên Bất thường Thống kê — Rolling Z-score 60m (App & Worker)",
        description:
          "Điểm Z-score cửa sổ 60 phút cho các metric tầng ứng dụng & Celery. Chỉ là ứng viên thống kê, không có ground-truth.",
        unit: "short",
        decimals: 2,
        thresholds: { warning: zThresh, critical: zThresh + 1.5 },
        gridPos: { x: 12, y: 28, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: 'prod_telemetry_anomaly_zscore{tier=~"app|worker", source_mode="$source_mode"}',
            legendFormat: "{{source_column}} (Z-60m)",
          },
        ],
      }),
    )
    .build();
}
