# DV_prometheus_grafana — Trực Quan Hóa & Phân Tích Telemetry Cloud-Native Với Prometheus & Grafana

![CI](https://github.com/HZhalex/DV_prometheus_grafana/actions/workflows/ci.yml/badge.svg)

Dự án môn học **Trực quan hóa dữ liệu (Data Visualization)** xây dựng đường ống xử lý, kiểm toán chất lượng, phát hiện ứng viên bất thường thống kê và trực quan hóa telemetry hệ thống production bằng **Prometheus** và **Grafana**, dựa trên bộ dữ liệu mở `ashkantaravati/Production-Prometheus-Telemetry-Dataset` (`12.597` điểm × `10` metric, bước `60s`, `2026-05-31 → 2026-06-08 UTC`).

---

## 1. Kiến Trúc Polyglot Monorepo + Clean Architecture

Hệ thống áp dụng **Monorepo Architecture**, **Clean Architecture (Ports & Adapters)**, **Medallion Architecture (Bronze / Silver / Gold)**, và các khung trực quan hóa **RED Method · USE Method · Munzner Nested Model · Cleveland & McGill · Tufte**.

| Bounded Context | Thư mục | Công nghệ | Vai trò |
|---|---|---|---|
| **Shared Contracts** | `packages/telemetry-contracts/` | YAML + JSON Schema | Single Source of Truth cho 10 metric gốc, đơn vị, biên vật lý, ngưỡng bất thường & nhãn song ngữ |
| **Data & Stats Engine** | `apps/data-pipeline/` | Python 3.12 (`.venv`) | Ingest Bronze, kiểm toán Silver (`NaN`), tính Rolling Z-score/MAD + Cross-Correlation Lag, xuất OpenMetrics, đối chiếu 1–1 Prometheus API |
| **Dashboards-as-Code** | `apps/dashboard-builder/` | TypeScript + Grafana Foundation SDK | Sinh 4 Dashboard Grafana JSON có kiểm tra kiểu, chống lỗi schema và kiểm thử PromQL tự động |
| **Telemetry Gateway** | `apps/telemetry-gateway/` | TypeScript + NestJS (`prom-client`) | Live Replay Exporter (`/metrics` cho demo scrape sống tách biệt) + Audit/Health REST API (Swagger) |
| **Observability IaC** | `infra/` + `docker-compose.yml` | Docker (`prom/prometheus` + `grafana/grafana`) | TSDB backfill (`retention=2y`), Recording/Alerting Rules, `promtool test rules`, Grafana auto-provisioning |
| **Tài liệu & ADRs** | `docs/` & `docs/adr/` | Markdown | 6 Architecture Decision Records (`ADR-001..006`), kiến trúc, PromQL reference & phương pháp luận |

---

## 2. Hai Chế Độ Thời Gian Tách Biệt (Không Ô Nhiễm Dữ Liệu)

1. **Historical Backfill (`source_mode="historical_backfill"`):** Nạp chính xác **100% timestamp UTC gốc** (`2026-05-31 00:00 → 2026-06-08 17:56 UTC`, đúng `124.314` mẫu non-null) vào Prometheus TSDB bằng `promtool tsdb create-blocks-from openmetrics` với `--storage.tsdb.retention.time=2y`. Phục vụ phân tích toàn bộ 8,75 ngày trên 4 Dashboard Grafana.
2. **Live Replay Demo (`source_mode="live_replay"`):** Tùy chọn bật profile `replay` để NestJS Gateway phát lại chuỗi thật ra `/metrics` theo tốc độ tùy chỉnh cho Prometheus scrape sống trong buổi bảo vệ — hoàn toàn tách nhãn với chuỗi lịch sử.

---

## 3. Cài Đặt & Kiểm Chứng Nhanh (Windows PowerShell)

```powershell
# 1. Tạo môi trường Python cục bộ và cài đặt data-pipeline
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e "apps\data-pipeline[dev]"

# 2. Kiểm tra hợp đồng & chất lượng mã nguồn Python
.\.venv\Scripts\ruff.exe check apps\data-pipeline
.\.venv\Scripts\ruff.exe format --check apps\data-pipeline
.\.venv\Scripts\pytest.exe apps\data-pipeline\tests -v

# 3. Kiểm tra cấu hình Docker Compose
docker compose config
```

Xem chi tiết các quy định bất biến tại [AGENT.md](AGENT.md) và các quyết định kiến trúc tại [docs/adr/](docs/adr/).
