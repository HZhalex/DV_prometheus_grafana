# `apps/dashboard-builder/` — TypeScript Dashboards-as-Code (`@grafana/grafana-foundation-sdk`)

## 1. Vai trò thư mục
Biên dịch toàn bộ **4 Dashboard Grafana** (chuẩn RED · USE · Munzner · Cleveland–McGill · Tufte) từ mã TypeScript có kiểm tra kiểu sang JSON tự động nạp vào `infra/grafana/provisioning/dashboards/` (ADR-006).

## 2. Input → Output / Schema
- **Input:** `packages/telemetry-contracts/{metrics_registry,anomaly_rules,labels_vi}.yaml`.
- **Output:** 4 file JSON tất định tại `infra/grafana/provisioning/dashboards/01..04_*.json`.
- **Clean Architecture:** `domain/` (palette, unit mapping, null policy, time range) ← `application/` (4 builders + PromQL extractor) ← `adapters/` (YAML loader, JSON writer, Grafana verifier) ← `infrastructure/` (CLI).

## 3. File được phép vs. Cấm sửa
- **Được phép:** Sửa mã TypeScript tại `src/` và chạy build để tái sinh JSON; thêm unit test tại `tests/`.
- **Cấm:** Không sửa tay trực tiếp JSON trong `infra/grafana/provisioning/dashboards/`; không tạo Pie Chart, 3D Chart, Dual-axis lệch tỷ lệ, hoặc dùng `rate()` trên 10 metric gốc.

## 4. Lệnh chạy & kiểm tra
```powershell
# Cài đặt và kiểm tra TypeScript (Phase 5)
npm run typecheck:ts
npm run test:ts
npm run build:dashboards
```
