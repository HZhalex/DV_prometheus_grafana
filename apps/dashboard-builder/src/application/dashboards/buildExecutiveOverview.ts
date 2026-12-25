/**
 * Dashboard 01: Executive Overview (RED + USE across 8.75 days).
 * Output: infra/grafana/provisioning/dashboards/01_executive_overview.json
 */

import type * as dashboard from "@grafana/grafana-foundation-sdk/dashboard";
import type { TelemetryContracts } from "../../domain/contracts.js";
import { requireRawMetric } from "../../domain/contracts.js";
import { SEMANTIC_PALETTE } from "../../domain/vizPolicy.js";
import {
  createBaseDashboard,
  makeNotePanel,
  makeRow,
  makeStatPanel,
  makeTimeSeriesPanel,
} from "../panelHelpers.js";

export function buildExecutiveOverview(contracts: TelemetryContracts): dashboard.Dashboard {
  const meta = contracts.labelsVi.dashboards.executive_overview;
  const t = contracts.anomalyRules.alert_thresholds;
  const djangoRps = requireRawMetric(contracts, "django_rps");
  const wsRps = requireRawMetric(contracts, "websocket_rps");
  const wsLatency = requireRawMetric(contracts, "websocket_avg_latency");
  const celeryDepth = requireRawMetric(contracts, "celery_queue_depth");
  const cpu = requireRawMetric(contracts, "cpu_utilization");
  const memory = requireRawMetric(contracts, "memory_utilization_pct");

  const bannerMd = [
    `**Phạm vi:** \`${contracts.registry.dataset.expected_actual_start_utc}\` → \`${contracts.registry.dataset.expected_actual_end_utc}\` (**12.597 phút / 8,75 ngày**, bước \`60s\`, chế độ \`$source_mode\`).`,
    `- **Minh bạch Ground-Truth (ADR-005):** ${contracts.labelsVi.warnings.no_ground_truth}`,
    `- **Chính sách Dữ liệu thiếu (ADR-003):** ${contracts.labelsVi.warnings.missing_5xx_policy}`,
  ].join("\n");

  return createBaseDashboard(meta, ["executive", "red", "use"], contracts)
    .withPanel(makeNotePanel(1, "Bối cảnh Dữ liệu & Tuyên bố Khoa học", bannerMd, { x: 0, y: 0, w: 24, h: 3 }))
    .withRow(makeRow(2, "1. Chỉ số Tổng hợp (KPI Snapshot — Toàn cửa sổ thời gian)", 3))
    .withPanel(
      makeStatPanel({
        id: 3,
        title: "Django RPS (Trung bình)",
        description: "Lưu lượng HTTP trung bình toàn cửa sổ (pre-aggregated gauge, req/s)",
        expr: `${djangoRps.prometheus_name}{source_mode="$source_mode"}`,
        unit: djangoRps.grafana_unit,
        calc: "mean",
        decimals: 1,
        fixedColor: SEMANTIC_PALETTE.primaryBlue,
        gridPos: { x: 0, y: 4, w: 4, h: 4 },
      }),
    )
    .withPanel(
      makeStatPanel({
        id: 4,
        title: "Django 5xx Ratio (Đỉnh)",
        description: "Tỷ lệ lỗi HTTP 5xx cao nhất (%) tính qua Prometheus Recording Rule",
        expr: 'prod_django_http_5xx_ratio:percent{source_mode="$source_mode"}',
        unit: "percent",
        calc: "max",
        decimals: 2,
        thresholds: {
          warning: t.django_5xx_ratio_warning_pct,
          critical: t.django_5xx_ratio_critical_pct,
        },
        gridPos: { x: 4, y: 4, w: 4, h: 4 },
      }),
    )
    .withPanel(
      makeStatPanel({
        id: 5,
        title: "WebSocket Latency (Đỉnh)",
        description: "Độ trễ trung bình WebSocket cao nhất (giây)",
        expr: `${wsLatency.prometheus_name}{source_mode="$source_mode"}`,
        unit: wsLatency.grafana_unit,
        calc: "max",
        decimals: 3,
        thresholds: {
          warning: t.websocket_latency_warning_seconds,
          critical: t.websocket_latency_critical_seconds,
        },
        gridPos: { x: 8, y: 4, w: 4, h: 4 },
      }),
    )
    .withPanel(
      makeStatPanel({
        id: 6,
        title: "Celery Queue Depth (Đỉnh)",
        description: "Độ sâu hàng đợi tác vụ Celery lớn nhất (tasks)",
        expr: `${celeryDepth.prometheus_name}{source_mode="$source_mode"}`,
        unit: celeryDepth.grafana_unit,
        calc: "max",
        decimals: 0,
        thresholds: {
          warning: t.celery_queue_warning_tasks,
          critical: t.celery_queue_critical_tasks,
        },
        gridPos: { x: 12, y: 4, w: 4, h: 4 },
      }),
    )
    .withPanel(
      makeStatPanel({
        id: 7,
        title: "CPU Utilization (Đỉnh)",
        description: "Mức sử dụng CPU tổng hợp cao nhất (%)",
        expr: `${cpu.prometheus_name}{source_mode="$source_mode"}`,
        unit: cpu.grafana_unit,
        calc: "max",
        decimals: 1,
        thresholds: {
          warning: t.cpu_utilization_warning_pct,
          critical: t.cpu_utilization_critical_pct,
        },
        gridPos: { x: 16, y: 4, w: 4, h: 4 },
      }),
    )
    .withPanel(
      makeStatPanel({
        id: 8,
        title: "Tỷ lệ Thiếu Django 5xx (%)",
        description: "Phần trăm phút thiếu dữ liệu gốc (NaN bảo toàn thành No Data theo ADR-003)",
        expr: '100 * prod_telemetry_missing_flag{source_column="django_5xx_rate", source_mode="$source_mode"}',
        unit: "percent",
        calc: "mean",
        decimals: 2,
        thresholds: { warning: 5, critical: 10 },
        gridPos: { x: 20, y: 4, w: 4, h: 4 },
      }),
    )
    .withRow(makeRow(9, "2. Tầng Ứng dụng — RED (Rate · Errors · Duration — Đồng bộ Shared Crosshair)", 8))
    .withPanel(
      makeTimeSeriesPanel({
        id: 10,
        title: "Lưu lượng Yêu cầu: Django RPS vs. WebSocket RPS",
        description: "So sánh cùng đơn vị req/s trên một trục (không dùng trục kép lệch tỷ lệ)",
        unit: djangoRps.grafana_unit,
        min: 0,
        gridPos: { x: 0, y: 9, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: `${djangoRps.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "Django RPS (req/s)",
            color: SEMANTIC_PALETTE.primaryBlue,
          },
          {
            refId: "B",
            expr: `${wsRps.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "WebSocket RPS (req/s)",
            color: SEMANTIC_PALETTE.skyBlue,
          },
        ],
      }),
    )
    .withPanel(
      makeTimeSeriesPanel({
        id: 11,
        title: "Tỷ lệ Lỗi Django HTTP 5xx (%) — Khoảng trống là No Data gốc",
        description:
          "Tính bằng Recording Rule prod_django_http_5xx_ratio:percent (Connect null values = Never; ngưỡng từ anomaly_rules.yaml)",
        unit: "percent",
        min: 0,
        decimals: 2,
        thresholds: {
          warning: t.django_5xx_ratio_warning_pct,
          critical: t.django_5xx_ratio_critical_pct,
        },
        gridPos: { x: 12, y: 9, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: 'prod_django_http_5xx_ratio:percent{source_mode="$source_mode"}',
            legendFormat: "Django 5xx Error Ratio (%)",
            color: SEMANTIC_PALETTE.criticalVermilion,
          },
        ],
      }),
    )
    .withRow(makeRow(12, "3. Tầng Worker & Hạ tầng — USE (Utilization · Saturation · Network Throughput)", 17))
    .withPanel(
      makeTimeSeriesPanel({
        id: 13,
        title: "Bão hòa Hàng đợi: Celery Queue Depth (tasks)",
        description: "Số tác vụ tồn đọng trong hàng đợi Celery kèm ngưỡng ứng viên bất thường 100k / 150k",
        unit: celeryDepth.grafana_unit,
        min: 0,
        decimals: 0,
        thresholds: {
          warning: t.celery_queue_warning_tasks,
          critical: t.celery_queue_critical_tasks,
        },
        gridPos: { x: 0, y: 18, w: 8, h: 8 },
        targets: [
          {
            refId: "A",
            expr: `${celeryDepth.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "Celery Queue Depth (tasks)",
            color: SEMANTIC_PALETTE.accentMagenta,
          },
        ],
      }),
    )
    .withPanel(
      makeTimeSeriesPanel({
        id: 14,
        title: "Tài nguyên Compute: CPU vs. Memory Utilization (%)",
        description: "Khóa thang đo 0–100% theo chuẩn Cleveland–McGill kèm ngưỡng CPU 50% / 80%",
        unit: cpu.grafana_unit,
        min: 0,
        max: 100,
        decimals: 1,
        thresholds: {
          warning: t.cpu_utilization_warning_pct,
          critical: t.cpu_utilization_critical_pct,
        },
        gridPos: { x: 8, y: 18, w: 8, h: 8 },
        targets: [
          {
            refId: "A",
            expr: `${cpu.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "CPU Utilization (%)",
            color: SEMANTIC_PALETTE.warningAmber,
          },
          {
            refId: "B",
            expr: `${memory.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "Memory Utilization (%)",
            color: SEMANTIC_PALETTE.healthyTeal,
          },
        ],
      }),
    )
    .withPanel(
      makeTimeSeriesPanel({
        id: 15,
        title: "Tổng Băng thông Mạng: Network Total (RX + TX, B/s)",
        description: "Tính bằng Recording Rule prod_network_total:bytes_per_second (đơn vị B/s chuẩn hóa SI)",
        unit: "Bps",
        min: 0,
        gridPos: { x: 16, y: 18, w: 8, h: 8 },
        targets: [
          {
            refId: "A",
            expr: 'prod_network_total:bytes_per_second{source_mode="$source_mode"}',
            legendFormat: "Network Total RX+TX (B/s)",
            color: SEMANTIC_PALETTE.primaryBlue,
          },
        ],
      }),
    )
    .build();
}
