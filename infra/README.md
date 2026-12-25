# `infra/` — Infrastructure & Observability as Code (Prometheus + Grafana)

## 1. Vai trò thư mục
Lưu trữ toàn bộ cấu hình hạ tầng giám sát dưới dạng mã (Infrastructure-as-Code): cấu hình Prometheus, Recording/Alerting Rules, unit test PromQL (`promtool test rules`), và auto-provisioning của Grafana.

## 2. Input → Output / Schema
- `prometheus/prometheus.yml`: Cấu hình scrape `prometheus` self-metrics và `telemetry-gateway` (live replay profile), trỏ tới `rules/*.yml`.
- `prometheus/rules/`: `recording_rules.yml`, `alerting_rules.yml`, và `rules_test.yml` (triển khai đầy đủ ở Phase 4).
- `prometheus/tsdb_data/`: Bị chặn bởi `.gitignore`; chứa TSDB blocks sinh tất định bằng `promtool tsdb create-blocks-from openmetrics`.
- `grafana/provisioning/datasources/prometheus.yml`: Tự động nối datasource Prometheus (UID cố định `prometheus-main`).
- `grafana/provisioning/dashboards/provider.yml`: Tự động nạp 4 file JSON dashboard do `apps/dashboard-builder/` biên dịch.

## 3. File được phép vs. Cấm sửa
- **Được phép:** Chỉnh `prometheus.yml`, `rules/*.yml`, `datasources/prometheus.yml` qua Git và kiểm chứng bằng `promtool`.
- **Cấm:** Không chỉnh tay JSON dashboard trong `grafana/provisioning/dashboards/` mà bỏ qua `apps/dashboard-builder/`; không commit `tsdb_data/`.

## 4. Lệnh chạy & kiểm tra
```powershell
docker compose config
```
