/**
 * Dashboard 03: Infrastructure Saturation & Cross-Tier Correlation (CPU · Memory · Network).
 * Output: infra/grafana/provisioning/dashboards/03_infra_saturation.json
 */

import type * as dashboard from "@grafana/grafana-foundation-sdk/dashboard";
import type { TelemetryContracts } from "../../domain/contracts.js";
import { requireRawMetric } from "../../domain/contracts.js";
import { SEMANTIC_PALETTE } from "../../domain/vizPolicy.js";
import {
  createBaseDashboard,
  makeNotePanel,
  makeRow,
  makeTimeSeriesPanel,
} from "../panelHelpers.js";

export function buildInfraSaturation(contracts: TelemetryContracts): dashboard.Dashboard {
  const meta = contracts.labelsVi.dashboards.infra_saturation;
  const t = contracts.anomalyRules.alert_thresholds;

  const djangoRps = requireRawMetric(contracts, "django_rps");
  const cpu = requireRawMetric(contracts, "cpu_utilization");
  const memory = requireRawMetric(contracts, "memory_utilization_pct");
  const netRx = requireRawMetric(contracts, "network_rx_bytes_per_sec");
  const netTx = requireRawMetric(contracts, "network_tx_bytes_per_sec");

  const corrSummaryMd = [
    "### Phát hiện Tương quan Trễ Đa tầng (Đo thực nghiệm từ Gold `cross_correlation_lags.csv`, max lag ±15 phút)",
    "- **`django_rps` → `network_tx_bytes_per_sec`:** `r = +0.881` (đồng pha, độ trễ `0 phút`) — lưu lượng gửi mạng phản ánh trực tiếp tải HTTP.",
    "- **`django_rps` → `cpu_utilization`:** `r = +0.840` (**độ trễ dẫn trước `+3 phút`**) — tải Django tăng kéo mức sử dụng CPU tăng theo sau ~3 phút.",
    "- **Nguyên tắc trực quan hóa (Small Multiples):** 3 biểu đồ dưới cùng đặt song song theo Shared Crosshair thay vì gộp trục kép để giữ đúng tỷ lệ tuyến tính từng đơn vị (`req/s`, `%`, `B/s`).",
  ].join("\n");

  return createBaseDashboard(meta, ["infrastructure", "use", "correlation"], contracts)
    .withPanel(
      makeNotePanel(1, "Tóm tắt Tương quan Trễ Tầng Ứng dụng ↔ Hạ tầng", corrSummaryMd, {
        x: 0,
        y: 0,
        w: 24,
        h: 4,
      }),
    )
    .withRow(makeRow(2, "1. Bão hòa Tài nguyên Compute (CPU & Memory — Thang đo khóa 0–100%)", 4))
    .withPanel(
      makeTimeSeriesPanel({
        id: 3,
        title: "CPU Utilization (%) & Trung bình Cuộn 1h",
        description: "Mức sử dụng CPU từng phút kèm xu hướng 1h (Recording Rule avg_over_time) và ngưỡng 50% / 80%",
        unit: cpu.grafana_unit,
        min: 0,
        max: 100,
        decimals: 1,
        thresholds: {
          warning: t.cpu_utilization_warning_pct,
          critical: t.cpu_utilization_critical_pct,
        },
        gridPos: { x: 0, y: 5, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: `${cpu.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "CPU Utilization (%)",
            color: SEMANTIC_PALETTE.warningAmber,
          },
          {
            refId: "B",
            expr: 'prod_cpu_utilization_avg_1h:percent{source_mode="$source_mode"}',
            legendFormat: "CPU Avg 1h (%)",
            color: SEMANTIC_PALETTE.primaryBlue,
          },
        ],
      }),
    )
    .withPanel(
      makeTimeSeriesPanel({
        id: 4,
        title: "Memory Utilization (%) & Trung bình Cuộn 1h",
        description: "Mức tiêu thụ bộ nhớ RAM tổng hợp kèm đường xu hướng cuộn 1h (khóa 0–100%)",
        unit: memory.grafana_unit,
        min: 0,
        max: 100,
        decimals: 1,
        gridPos: { x: 12, y: 5, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: `${memory.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "Memory Utilization (%)",
            color: SEMANTIC_PALETTE.healthyTeal,
          },
          {
            refId: "B",
            expr: 'prod_memory_utilization_avg_1h:percent{source_mode="$source_mode"}',
            legendFormat: "Memory Avg 1h (%)",
            color: SEMANTIC_PALETTE.neutralSlate,
          },
        ],
      }),
    )
    .withRow(makeRow(5, "2. Lưu lượng Băng thông Mạng (Network RX · TX · Total)", 13))
    .withPanel(
      makeTimeSeriesPanel({
        id: 6,
        title: "Network RX vs. TX Throughput (B/s)",
        description: "So sánh chiều nhận (RX) và chiều truyền (TX) trên cùng thang đo bytes/giây",
        unit: netRx.grafana_unit,
        min: 0,
        gridPos: { x: 0, y: 14, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: `${netRx.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "Network RX (B/s)",
            color: SEMANTIC_PALETTE.skyBlue,
          },
          {
            refId: "B",
            expr: `${netTx.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "Network TX (B/s)",
            color: SEMANTIC_PALETTE.primaryBlue,
          },
        ],
      }),
    )
    .withPanel(
      makeTimeSeriesPanel({
        id: 7,
        title: "Network Total Throughput (RX + TX, B/s)",
        description: "Tổng thông lượng mạng qua Recording Rule prod_network_total:bytes_per_second",
        unit: "Bps",
        min: 0,
        gridPos: { x: 12, y: 14, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: 'prod_network_total:bytes_per_second{source_mode="$source_mode"}',
            legendFormat: "Network Total (B/s)",
            color: SEMANTIC_PALETTE.accentMagenta,
          },
        ],
      }),
    )
    .withRow(makeRow(8, "3. Small Multiples Đối chiếu Đồng bộ (Tải Ứng dụng → Tài nguyên Hạ tầng)", 22))
    .withPanel(
      makeTimeSeriesPanel({
        id: 9,
        title: "Động lực Tải: Django RPS (req/s)",
        description: "Di chuyển con trỏ để đối chiếu theo Shared Crosshair với CPU (+3m lag) và Network TX",
        unit: djangoRps.grafana_unit,
        min: 0,
        gridPos: { x: 0, y: 23, w: 8, h: 7 },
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
        id: 10,
        title: "Phản ứng Compute: CPU Utilization (%)",
        description: "Tương quan mạnh r = +0.840 với Django RPS (độ trễ +3 phút)",
        unit: cpu.grafana_unit,
        min: 0,
        max: 100,
        gridPos: { x: 8, y: 23, w: 8, h: 7 },
        targets: [
          {
            refId: "A",
            expr: `${cpu.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "CPU Utilization (%)",
            color: SEMANTIC_PALETTE.warningAmber,
          },
        ],
      }),
    )
    .withPanel(
      makeTimeSeriesPanel({
        id: 11,
        title: "Phản ứng Mạng: Network TX Throughput (B/s)",
        description: "Tương quan đồng pha mạnh nhất r = +0.881 với Django RPS",
        unit: netTx.grafana_unit,
        min: 0,
        gridPos: { x: 16, y: 23, w: 8, h: 7 },
        targets: [
          {
            refId: "A",
            expr: `${netTx.prometheus_name}{source_mode="$source_mode"}`,
            legendFormat: "Network TX (B/s)",
            color: SEMANTIC_PALETTE.healthyTeal,
          },
        ],
      }),
    )
    .build();
}
