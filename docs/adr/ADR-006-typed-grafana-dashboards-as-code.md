# ADR-006: Quản Lý 4 Dashboard Grafana Bằng TypeScript (`@grafana/grafana-foundation-sdk`)

- **Trạng thái:** Accepted (`2026-12-25`)
- **Cơ sở lý thuyết:** Observability-as-Code, Visualization Analysis & Design (Tamara Munzner, 2014), Cleveland & McGill (1984), Tufte Data-Ink Ratio.

## Bối cảnh
Dashboard Grafana lưu dạng JSON thường dài 500–1.500 dòng mỗi dashboard. Việc tạo bằng cách bấm tay trong UI Grafana hoặc sửa tay JSON rất dễ gây sai đơn vị (`Bps` vs `short`), quên khóa time-range lịch sử, quên tắt `Connect null values`, hoặc không đồng bộ với `packages/telemetry-contracts/`.

## Quyết định
1. Xây dựng `apps/dashboard-builder/` bằng **TypeScript (`strict: true`) + `@grafana/grafana-foundation-sdk`** (SDK chính thức của Grafana Labs) để sinh 4 file JSON hoàn toàn tất định vào `infra/grafana/provisioning/dashboards/`:
   - `01_executive_overview.json` (RED + USE Executive Overview)
   - `02_app_and_celery_deepdive.json` (Django · WebSocket · Celery Deep-Dive)
   - `03_infra_saturation_correlation.json` (CPU · Memory · Network Saturation)
   - `04_data_quality_and_anomalies.json` (Data Quality `NaN` & Anomaly Audit)
2. Đọc tên metric, đơn vị Grafana, nhãn song ngữ kỹ thuật và ngưỡng cảnh báo trực tiếp từ `packages/telemetry-contracts/*.yaml`.
3. Áp dụng luật trực quan hóa học thuật ngay trong code builder: cấm Pie Chart / 3D / dual-axis lệch tỷ lệ, bật Shared Crosshair đồng bộ thời gian giữa các panel, bật `spanNulls: false` cho các metric có `NaN`.

## Hệ quả & Đánh đổi
- **Tích cực:** Mọi thay đổi trực quan hóa đều review được qua Git diff sạch, kiểm tra kiểu bằng `tsc --noEmit`, viết được unit test kiểm tra mọi panel, và trích xuất tự động 100% PromQL để smoke-test lên Prometheus API.
- **Chi phí:** Cần bước biên dịch `npm run build:dashboards` trước khi khởi động lại Grafana (đã tự động hóa qua CLI).

## Cơ chế kiểm chứng
- Unit test trong `apps/dashboard-builder/tests/` xác minh cấu trúc 4 dashboard, đúng đơn vị, đúng cửa sổ thời gian mặc định, không có Pie/3D, không có `rate()` trên metric gốc.
- Smoke-test gọi Prometheus HTTP API cho toàn bộ truy vấn PromQL sinh ra ở Phase 5.
