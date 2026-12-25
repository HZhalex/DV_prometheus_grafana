# `infra/` — Infrastructure & Observability as Code (Prometheus + Grafana)

## 1. Vai trò thư mục
Lưu trữ toàn bộ cấu hình hạ tầng giám sát dưới dạng mã (Infrastructure-as-Code): cấu hình Prometheus (`--storage.tsdb.retention.time=2y`, `--query.lookback-delta=55s`), Recording/Alerting Rules, unit test PromQL (`promtool test rules`), và auto-provisioning của Grafana.

## 2. Input → Output / Schema
- `prometheus/prometheus.yml`: Cấu hình scrape `prometheus` self-metrics và `telemetry-gateway` (`live_replay` profile), nạp `rules/*_rules.yml`.
- `prometheus/rules/recording_rules.yml`: 7 Recording Rules tính tỷ lệ 5xx, tổng lưu lượng mạng RX+TX, và các chuỗi tổng hợp cuộn 1h (`*_over_time` trên gauge, cấm `rate()` theo ADR-004).
- `prometheus/rules/alerting_rules.yml`: 9 Alerting Rules đọc ngưỡng từ `packages/telemetry-contracts/anomaly_rules.yaml`, gắn nhãn bắt buộc `ground_truth="none"` (ADR-005).
- `prometheus/rules/rules_test.yml`: Bộ unit test PromQL chạy qua `promtool test rules` kiểm tra chia 0, khoảng trống NaN, tách biệt `source_mode`, và thời lượng `for:`.
- `prometheus/tsdb_data/`: Bị chặn bởi `.gitignore`; chứa TSDB blocks sinh tất định qua `promtool tsdb create-blocks-from openmetrics` và `promtool tsdb create-blocks-from rules`.
- `grafana/provisioning/datasources/prometheus.yml`: Tự động nối datasource Prometheus (UID cố định `prometheus-main`).
- `grafana/provisioning/dashboards/provider.yml`: Tự động nạp 4 file JSON dashboard do `apps/dashboard-builder/` biên dịch.

## 3. File được phép vs. Cấm sửa
- **Được phép:** Chỉnh `prometheus.yml`, `rules/*.yml`, `datasources/prometheus.yml` qua Git và kiểm chứng bằng `promtool` + `tests/contracts/test_promql_rules.py`.
- **Cấm:** Không gọi `rate()`/`irate()`/`increase()` lên 10 metric `prod_*` gốc; không chỉnh tay JSON dashboard trong `grafana/provisioning/dashboards/`; không commit `tsdb_data/`.

## 4. Lệnh chạy & kiểm tra
```powershell
docker compose config -q
.\.venv\Scripts\python.exe -m data_pipeline.infrastructure.cli --step check-rules
.\.venv\Scripts\python.exe -m data_pipeline.infrastructure.cli --step backfill
docker compose up -d prometheus
.\.venv\Scripts\python.exe -m data_pipeline.infrastructure.cli --step backfill-rules
docker compose restart prometheus
.\.venv\Scripts\python.exe -m data_pipeline.infrastructure.cli --step reconcile
```
