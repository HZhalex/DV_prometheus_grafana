# DV_prometheus_grafana — Trực Quan Hóa & Phân Tích Telemetry Cloud-Native Với Prometheus & Grafana

![CI](https://github.com/HZhalex/DV_prometheus_grafana/actions/workflows/ci.yml/badge.svg)

Dự án môn học **Trực quan hóa dữ liệu (Data Visualization)** xây dựng hệ thống xử lý, kiểm toán chất lượng dữ liệu, phát hiện ứng viên bất thường thống kê và trực quan hóa telemetry production bằng **Prometheus** và **Grafana**, trên bộ dữ liệu mở [`ashkantaravati/Production-Prometheus-Telemetry-Dataset`](https://github.com/ashkantaravati/Production-Prometheus-Telemetry-Dataset) (`12.597` phút × `10` metric, bước `60s`, cửa sổ thực tế `2026-05-31 00:00:00 UTC → 2026-06-08 17:56:00 UTC`).

---

## 1. Kiến Trúc Polyglot Monorepo + Clean Architecture + Medallion

Hệ thống kết hợp 4 nền tảng chuẩn kỹ nghệ phần mềm & trực quan hóa:
- **Polyglot Monorepo (`npm workspaces` + Python `.venv`)** với `packages/telemetry-contracts/` làm **Single Source of Truth**.
- **Clean Architecture (Ports & Adapters):** Mọi ứng dụng khóa cứng luật phụ thuộc hướng tâm (`infrastructure → adapters → application → domain`), được bảo vệ tự động bằng **Architecture Fitness Tests**.
- **Medallion Architecture (`Bronze → Silver → Quarantine → Gold → Prometheus TSDB`):** Bất biến dữ liệu thô, phương trình bảo toàn sai lệch `= 0`, đối chiếu 1–1 trực tiếp qua Prometheus HTTP API.
- **Trực quan hóa học thuật (`RED · USE · Munzner · Cleveland & McGill · Tufte`):** Nhãn song ngữ kỹ thuật, bảng màu Okabe–Ito thân thiện mù màu, Shared Crosshair đồng bộ Small Multiples, cấm Pie/3D/Dual-axis lệch tỷ lệ, và giữ nguyên khoảng trống `No Data` (`spanNulls: false`) cho `13,13%` phút thiếu `django_5xx_rate`.

| Bounded Context | Thư mục | Công nghệ | Vai trò |
|---|---|---|---|
| **Shared Contracts** | [packages/telemetry-contracts/](packages/telemetry-contracts/) | YAML + JSON Schema 2020-12 | Single Source of Truth cho 10 metric gốc, 7 recording rules, biên vật lý, ngưỡng cảnh báo & nhãn song ngữ |
| **Data & Stats Engine** | [apps/data-pipeline/](apps/data-pipeline/) | Python 3.12 (`.venv`, `ruff`, `pytest`) | Ingest Bronze, kiểm toán Silver (`NaN`), Rolling Z-score/MAD + Cross-Correlation Lag, xuất OpenMetrics, `promtool` backfill, đối chiếu 1–1 UC-05, xuất `dataset_manifest.json` |
| **Dashboards-as-Code** | [apps/dashboard-builder/](apps/dashboard-builder/) | TypeScript + `@grafana/grafana-foundation-sdk@11.5` + Vitest | Biên dịch 4 Grafana Dashboard JSON có kiểm tra kiểu & kiểm toán ADR-002..006 tự động |
| **Telemetry Gateway** | [apps/telemetry-gateway/](apps/telemetry-gateway/) | TypeScript + NestJS 11 + `prom-client` + `hyparquet` + Swagger + Jest | Live Replay Exporter (`GET /metrics`, `source_mode="live_replay"`) + Audit/Health REST API (`/api/docs`) |
| **Observability IaC** | [infra/](infra/) + [docker-compose.yml](docker-compose.yml) | Docker (`prom/prometheus:v3.2.1`, `grafana/grafana:11.5.2`) | TSDB backfill (`retention=2y`, `lookback-delta=55s`), 7 Recording Rules, 9 Alerting Rules, `promtool test rules`, Grafana auto-provisioning |
| **Tài liệu & ADRs** | [docs/](docs/) & [docs/adr/](docs/adr/) | Markdown | 7 Architecture Decision Records (`ADR-001..007`) |

---

## 2. Hai Chế Độ Thời Gian Tách Biệt (ADR-002)

1. **Historical Backfill (`source_mode="historical_backfill"`):** Nạp chính xác **100% timestamp UTC gốc** (`2026-05-31 00:00 → 2026-06-08 17:56 UTC`, đúng **`124.314` mẫu non-null**) vào Prometheus TSDB qua `promtool tsdb create-blocks-from openmetrics` + `promtool tsdb create-blocks-from rules`, cấu hình `--storage.tsdb.retention.time=2y` và `--query.lookback-delta=55s`.
2. **Live Replay Demo (`source_mode="live_replay"`):** Bật tùy chọn qua `--profile replay` để NestJS Gateway phát lại tuần tự `12.597` khung dữ liệu từ Silver Parquet ra `/metrics` cho Prometheus scrape sống trong buổi thuyết trình — tách nhãn tuyệt đối, không làm ô nhiễm chuỗi lịch sử.

---

## 3. Kết Quả Kiểm Toán & Phát Hiện Thực Nghiệm Đã Xác Minh

| Chỉ số kiểm toán / Phân tích | Giá trị thực đo | Ghi chú khoa học |
|---|---|---|
| **Số dòng Bronze → Silver** | `12.597 → 12.597` (Quarantine: `0`, sai lệch `0`) | 0 timestamp trùng, 0 bước thiếu; phát hiện lệch metadata (`2026-05-24` vs thực tế `2026-05-31`) |
| **Bảo toàn `NaN` (ADR-003)** | `1.656` ô `NaN` (`django_5xx_rate`: `1.654` / `13,13%`, `18` cụm, dài nhất `337` phút) | Cấm `fillna(0)`; tách metric cờ `prod_telemetry_missing_flag`; tắt `spanNulls` trên Grafana |
| **Đối chiếu 1–1 UC-05 (Silver ↔ Prometheus)** | **10/10 metric PASS**, `124.314 == 124.314` mẫu, **sai số lớn nhất `0.00e+00`** | Riêng `django_5xx_rate` khớp chính xác `10.943 / 10.943` mẫu (`0` thiếu TS, `0` dư TS) |
| **Tương quan trễ mạnh nhất (Gold)** | `django_rps → network_tx`: `r = +0.881` (`lag 0m`) · `django_rps → cpu`: `r = +0.840` (**`lag +3m`**) | `django_rps → django_5xx_rate` chỉ `r = +0.029` (lỗi 5xx là spike cục bộ, không tuyến tính theo tải) |
| **Đỉnh ứng viên bất thường thống kê (ADR-005)** | `django_5xx_rate = 11.73/s` (`2026-06-08T08:13Z`, `Z=5.31`) · `celery_queue_depth = 266.887` (`2026-06-02T21:37Z`, `Z=4.38`) | Dataset gốc `Ground-truth labels: none` — mọi mốc gọi đúng *"Ứng viên bất thường thống kê"* |

---

## 4. Danh Mục 4 Dashboard Grafana (Auto-Provisioned)

1. **`dv-01-executive-overview`** — *01. Tổng quan Sức khỏe Hệ thống (RED + USE Executive Overview)*: 6 KPI Stat Cards + Small Multiples đồng bộ Shared Crosshair cho Django/WebSocket RPS, 5xx Ratio, Celery Queue, CPU/Memory và Network Total.
2. **`dv-02-app-celery-deepdive`** — *02. Phân tích Sâu Tầng Ứng dụng & Hàng đợi (Django · WebSocket · Celery)*: Đối chiếu chi tiết từng chuỗi tầng ứng dụng, Rolling P95 1h độ trễ WebSocket, đỉnh cuộn 1h Celery, và điểm Z-score 60m.
3. **`dv-03-infra-saturation`** — *03. Bão hòa Hạ tầng & Tương quan Đa tầng (CPU · Memory · Network)*: Tài nguyên Compute khóa trục `0–100%`, băng thông RX/TX/Total và hàng 3 Small Multiples đối chiếu trực quan độ trễ `+3 phút` giữa Django RPS → CPU & Network TX.
4. **`dv-04-data-quality-anomaly`** — *04. Kiểm toán Chất lượng Dữ liệu & Ứng viên Bất thường*: State Timeline nhị phân cho `18` cụm thiếu `django_5xx_rate`, tỷ lệ thiếu cuộn 1h, so sánh Rolling Z-score vs. Robust MAD-Z, và bản đồ cờ ứng viên bất thường.

---

## 5. Hướng Dẫn Chạy Toàn Trình (Windows PowerShell)

```powershell
# 1. Cài đặt môi trường Python cục bộ (.venv) & Node.js workspaces
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e "apps\data-pipeline[dev]"
npm ci

# 2. Chạy toàn bộ tầng dữ liệu (Download Bronze -> UC-01..UC-04 -> OpenMetrics)
.\.venv\Scripts\python.exe -m data_pipeline.infrastructure.cli --step all-data

# 3. Kiểm chứng rules PromQL & nạp lịch sử TSDB vào Prometheus (cần Docker Desktop đang bật)
.\.venv\Scripts\python.exe -m data_pipeline.infrastructure.cli --step check-rules
.\.venv\Scripts\python.exe -m data_pipeline.infrastructure.cli --step backfill
docker compose up -d prometheus
.\.venv\Scripts\python.exe -m data_pipeline.infrastructure.cli --step backfill-rules
docker compose restart prometheus
.\.venv\Scripts\python.exe -m data_pipeline.infrastructure.cli --step reconcile

# 4. Biên dịch 4 Grafana Dashboard, khởi động Grafana + NestJS Live Replay Gateway & sinh manifest
npm run build:dashboards
docker compose --profile replay up -d --build grafana telemetry-gateway
.\.venv\Scripts\python.exe -m data_pipeline.infrastructure.cli --step manifest
```

Sau khi khởi động xong:
- **Grafana:** `http://localhost:3000` (`admin` / `admin`)
- **Prometheus:** `http://localhost:9090`
- **NestJS Swagger UI:** `http://localhost:3100/api/docs` · **Live Replay Exporter:** `http://localhost:3100/metrics`

---

## 6. Bộ Kiểm Chứng Tự Động (Test Pyramid & CI)

```powershell
# Python: Ruff lint/format + 48 pytest (Architecture, Contract/PromQL, Unit, Integration, Live E2E)
.\.venv\Scripts\ruff.exe check apps\data-pipeline
.\.venv\Scripts\ruff.exe format --check apps\data-pipeline
.\.venv\Scripts\pytest.exe apps\data-pipeline\tests -v

# TypeScript: strict typecheck + Vitest (dashboard-builder) + Jest unit & Supertest E2E (telemetry-gateway)
npm run typecheck:ts
npm run test:ts

# Docker Compose & Prometheus promtool
docker compose config -q
docker compose --profile replay config -q
.\.venv\Scripts\python.exe -m data_pipeline.infrastructure.cli --step check-rules
```

Xem chi tiết luật kiểm soát chất lượng tại [AGENT.md](AGENT.md), bằng chứng SHA-256 tại [outputs/dataset_manifest.json](outputs/dataset_manifest.json), và các quyết định kiến trúc tại [docs/adr/](docs/adr/).
