# `apps/` — Các Ứng Dụng Độc Lập Trong Polyglot Monorepo

## 1. Vai trò thư mục
Chứa các đơn vị thực thi/triển khai độc lập (Deployable Units) theo từng Bounded Context, mỗi ứng dụng đều tuân thủ nội bộ **Clean Architecture** (`infrastructure → adapters → application → domain`).

## 2. Input → Output / Schema
- `apps/data-pipeline/` (**Python 3.12**): Data ingestion, kiểm toán Silver, tính Anomaly Candidates & Cross-Correlation Lag, xuất OpenMetrics 1.0, và đối chiếu Prometheus HTTP API.
- `apps/dashboard-builder/` (**TypeScript + `@grafana/grafana-foundation-sdk`**): Biên dịch 4 Dashboard Grafana JSON có kiểm tra kiểu sang `infra/grafana/provisioning/dashboards/`.
- `apps/telemetry-gateway/` (**TypeScript + NestJS + `prom-client`**): Live Replay Exporter (`/metrics`) và Audit/Health REST API có Swagger.

## 3. File được phép vs. Cấm sửa
- **Cấm tuyệt đối:** Các thư mục con trong `apps/*` **không được import trực tiếp mã nội bộ của nhau**. Mọi chia sẻ hợp đồng bắt buộc đi qua `packages/telemetry-contracts/` hoặc giao tiếp qua artifact/HTTP API.

## 4. Lệnh chạy & kiểm tra
```powershell
.\.venv\Scripts\pytest.exe apps\data-pipeline\tests -v
npm run typecheck:ts
```
