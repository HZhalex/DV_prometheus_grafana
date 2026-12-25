# `packages/telemetry-contracts/` — Hợp Đồng Dữ Liệu Dùng Chung (Single Source of Truth)

## 1. Vai trò thư mục
Lưu trữ toàn bộ hợp đồng dữ liệu (Data Contracts), từ điển metric, luật phát hiện ứng viên bất thường, nhãn song ngữ kỹ thuật và JSON Schema kiểm định cho **toàn bộ Monorepo** (Python `apps/data-pipeline`, TypeScript `apps/dashboard-builder`, NestJS `apps/telemetry-gateway`, và `infra/prometheus/`).

## 2. Input → Output / Schema
- `schemas/metrics_registry.schema.json`: JSON Schema kiểm định tính hợp lệ cấu trúc của `metrics_registry.yaml`.
- `schemas/anomaly_rules.schema.json`: JSON Schema kiểm định `anomaly_rules.yaml`.
- `metrics_registry.yaml`: Ánh xạ 1–1 toàn bộ 10 cột gốc của `Production-Prometheus-Telemetry-Dataset` và các metric dẫn xuất sang tên Prometheus (`prod_*`), đơn vị Grafana (`reqps`, `Bps`, `s`, `percent`, `short`), loại `# TYPE gauge`, cờ `allow_promql_rate: false`, chính sách `null_policy: omit_never_zero`, biên vật lý và nhãn cardinality thấp (`tier`, `subsystem`, `signal`).
- `anomaly_rules.yaml`: Cấu hình cửa sổ & ngưỡng cho Rolling Z-score, Rolling Robust MAD, Cross-Correlation Lag và Prometheus Alerting Rules.
- `labels_vi.yaml`: Bộ nhãn song ngữ kỹ thuật (tiêu đề/mô tả Tiếng Việt + tên chỉ số chuẩn quốc tế).

## 3. File được phép vs. Cấm sửa
- **Được phép:** Cập nhật YAML khi thay đổi hợp đồng và bắt buộc chạy lại `pytest` kiểm định JSON Schema.
- **Cấm:** Không khai báo `allow_promql_rate: true` hoặc `prometheus_type: counter` cho 10 metric pre-aggregated gốc; không đặt `null_policy` thành điền `0` cho dữ liệu đưa vào TSDB.

## 4. Lệnh chạy & kiểm tra
```powershell
.\.venv\Scripts\pytest.exe apps\data-pipeline\tests\contracts\test_telemetry_contracts.py -v
```
