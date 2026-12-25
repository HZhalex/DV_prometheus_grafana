# `apps/telemetry-gateway/` — NestJS Live Replay Exporter & Observability Audit API

## 1. Vai trò thư mục
Dịch vụ backend TypeScript/NestJS tuân thủ Clean Architecture đảm nhiệm 2 vai trò tách bạch:
1. **Live Replay Exporter (`GET /metrics`, `prom-client`):** Phát lại tuần tự telemetry từ `data/silver/` với nhãn `source_mode="live_replay"` để trình diễn Prometheus scrape sống trong buổi thuyết trình (ADR-002).
2. **Observability Audit & Health API (`/api/health`, `/api/audit`, Swagger):** Kiểm tra trạng thái Prometheus/Grafana và cung cấp API tra cứu kết quả kiểm toán.

## 2. Input → Output / Schema
- **Input:** `data/silver/telemetry_validated.parquet` (hoặc CSV mirror), `packages/telemetry-contracts/*.yaml`, biến môi trường `PROMETHEUS_URL`, `GRAFANA_URL`, `REPLAY_SPEED_MULTIPLIER`.
- **Output:** Endpoint Prometheus text exposition tại `/metrics` (cổng `3100`) và JSON REST API có Swagger.
- **Clean Architecture:** `domain/` ← `application/` ← `adapters/` (NestJS Controllers, HTTP clients) ← `infrastructure/` (NestJS Modules & DI).

## 3. File được phép vs. Cấm sửa
- **Cấm:** Tuyệt đối không gắn nhãn `source_mode="historical_backfill"` cho dữ liệu phát lại từ `/metrics`; không tự tạo nhãn giả `host`/`pod`.

## 4. Lệnh chạy & kiểm tra
```powershell
# Chạy kèm profile demo replay (Phase 5)
docker compose --profile replay up -d telemetry-gateway
```
