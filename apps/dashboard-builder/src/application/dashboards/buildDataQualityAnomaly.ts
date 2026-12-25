/**
 * Dashboard 04: Data Quality & Statistical Anomaly Candidate Audit.
 * Output: infra/grafana/provisioning/dashboards/04_data_quality_anomaly.json
 */

import type * as dashboard from "@grafana/grafana-foundation-sdk/dashboard";
import type { TelemetryContracts } from "../../domain/contracts.js";
import { SEMANTIC_PALETTE } from "../../domain/vizPolicy.js";
import {
  createBaseDashboard,
  makeBinaryTimelinePanel,
  makeNotePanel,
  makeRow,
  makeTimeSeriesPanel,
} from "../panelHelpers.js";

export function buildDataQualityAnomaly(contracts: TelemetryContracts): dashboard.Dashboard {
  const meta = contracts.labelsVi.dashboards.data_quality_anomaly;
  const zThresh = contracts.anomalyRules.detectors.rolling_zscore.threshold_abs;
  const madThresh = contracts.anomalyRules.detectors.rolling_robust_mad.threshold_abs;

  const auditNoteMd = [
    `### Minh bạch Dữ liệu & Phương pháp Kiểm toán (ADR-003 & ADR-005)`,
    `- **Tuyên bố Ground-Truth:** ${contracts.labelsVi.warnings.no_ground_truth}`,
    `- **Chính sách Missingness:** ${contracts.labelsVi.warnings.missing_5xx_policy}`,
    `- **Lưu ý thống kê về MAD trên chuỗi Zero-Inflated:** Với các chuỗi phần lớn bằng \`0.0\` (\`django_5xx_rate\`, \`celery_queue_depth\`), cửa sổ 60 phút có \`MAD = 0\` sẽ kích hoạt trần Robust MAD; do đó cần đối chiếu đồng thuận cùng Rolling Z-score (\`|Z| >= ${zThresh}\`) và ngưỡng SLO trong \`anomaly_rules.yaml\`.`,
  ].join("\n");

  return createBaseDashboard(meta, ["audit", "data-quality", "anomaly"], contracts)
    .withPanel(
      makeNotePanel(1, "Quy ước Kiểm toán Dữ liệu & Ứng viên Bất thường", auditNoteMd, {
        x: 0,
        y: 0,
        w: 24,
        h: 4,
      }),
    )
    .withRow(makeRow(2, "1. Kiểm toán Khoảng trống Dữ liệu Gốc (ADR-003 — Không fillna(0))", 4))
    .withPanel(
      makeBinaryTimelinePanel({
        id: 3,
        title: "Bản đồ Trạng thái Thiếu dữ liệu django_5xx_rate (18 cụm, tối đa 337 phút)",
        description:
          "Trực quan hóa nhị phân từ prod_telemetry_missing_flag: tách bạch hoàn toàn phút đo được (=0) và phút NaN gốc (=1)",
        expr: 'prod_telemetry_missing_flag{source_column="django_5xx_rate", source_mode="$source_mode"}',
        legendFormat: "django_5xx_rate",
        zeroLabel: "Quan sát đủ (Observed)",
        oneLabel: "Thiếu dữ liệu gốc (NaN → No Data)",
        zeroColor: SEMANTIC_PALETTE.healthyTeal,
        oneColor: SEMANTIC_PALETTE.criticalVermilion,
        gridPos: { x: 0, y: 5, w: 12, h: 7 },
      }),
    )
    .withPanel(
      makeTimeSeriesPanel({
        id: 4,
        title: "Tỷ lệ Thiếu dữ liệu Cuộn 1h của django_5xx_rate (%)",
        description: "Tính bằng Recording Rule prod_django_5xx_missing_ratio_1h:percent (100% = mất trọn 1 giờ)",
        unit: "percent",
        min: 0,
        max: 100,
        decimals: 1,
        thresholds: { warning: 10, critical: 50 },
        gridPos: { x: 12, y: 5, w: 12, h: 7 },
        targets: [
          {
            refId: "A",
            expr: 'prod_django_5xx_missing_ratio_1h:percent{source_mode="$source_mode"}',
            legendFormat: "Missing Ratio 1h (%)",
            color: SEMANTIC_PALETTE.criticalVermilion,
          },
        ],
      }),
    )
    .withRow(makeRow(5, "2. Đối chiếu Hai Bộ Phát hiện Ứng viên Bất thường Thống kê (60m Window)", 12))
    .withPanel(
      makeTimeSeriesPanel({
        id: 6,
        title: `Rolling Z-score (60m) — Toàn bộ 10 Metric (Ngưỡng ±${zThresh})`,
        description:
          "Điểm chuẩn hóa Z-score trên cửa sổ trượt 60 phút từ tầng Gold. Các đỉnh vượt ngưỡng là Ứng viên bất thường thống kê.",
        unit: "short",
        decimals: 2,
        thresholds: { warning: zThresh, critical: zThresh + 1.5 },
        gridPos: { x: 0, y: 13, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: 'prod_telemetry_anomaly_zscore{source_mode="$source_mode"}',
            legendFormat: "{{source_column}}",
          },
        ],
      }),
    )
    .withPanel(
      makeTimeSeriesPanel({
        id: 7,
        title: `Rolling Robust MAD-Z (60m) — Toàn bộ 10 Metric (Ngưỡng ±${madThresh})`,
        description:
          "Điểm Robust MAD chống nhiễu mặt nạ ngoại lai (outlier masking); cần đọc kèm Z-score đối với metric nhiều giá trị 0.",
        unit: "short",
        decimals: 2,
        thresholds: { warning: madThresh, critical: madThresh + 2.5 },
        gridPos: { x: 12, y: 13, w: 12, h: 8 },
        targets: [
          {
            refId: "A",
            expr: 'prod_telemetry_anomaly_robust_mad_score{source_mode="$source_mode"}',
            legendFormat: "{{source_column}}",
          },
        ],
      }),
    )
    .withRow(makeRow(8, "3. Tổng hợp Cờ Ứng viên Bất thường & Độ phủ 10 Metric theo Thời gian", 21))
    .withPanel(
      makeBinaryTimelinePanel({
        id: 9,
        title: "Bản đồ Thời gian Ứng viên Bất thường Thống kê (Theo từng Metric)",
        description:
          "Cờ nhị phân từ prod_telemetry_anomaly_candidate_flag (1 = Ứng viên bất thường thống kê; dataset không có nhãn ground-truth)",
        expr: 'prod_telemetry_anomaly_candidate_flag{source_mode="$source_mode"}',
        legendFormat: "{{source_column}}",
        zeroLabel: "Bình thường",
        oneLabel: "Ứng viên bất thường thống kê",
        zeroColor: SEMANTIC_PALETTE.neutralSlate,
        oneColor: SEMANTIC_PALETTE.warningAmber,
        gridPos: { x: 0, y: 22, w: 14, h: 9 },
      }),
    )
    .withPanel(
      makeTimeSeriesPanel({
        id: 10,
        title: "Số lượng Metric Gốc Bị Thiếu Tại Mỗi Phút (0–10)",
        description: "Tổng hợp sum(prod_telemetry_missing_flag) phản ánh tức thời số chuỗi đang ở trạng thái NaN",
        unit: "short",
        min: 0,
        max: 10,
        decimals: 0,
        thresholds: { warning: 1, critical: 3 },
        gridPos: { x: 14, y: 22, w: 10, h: 9 },
        targets: [
          {
            refId: "A",
            expr: 'sum(prod_telemetry_missing_flag{source_mode="$source_mode"})',
            legendFormat: "Số metric thiếu / phút",
            color: SEMANTIC_PALETTE.criticalVermilion,
          },
        ],
      }),
    )
    .build();
}
