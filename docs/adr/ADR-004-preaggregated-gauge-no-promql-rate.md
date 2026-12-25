# ADR-004: Khai Báo 10 Metric Gốc Là `# TYPE gauge` & Cấm Gọi `rate()`/`irate()` Trong PromQL

- **Trạng thái:** Accepted (`2026-12-25`)
- **Cơ sở kỹ thuật:** Prometheus Metric Types Specification & OpenMetrics 1.0 Standard.

## Bối cảnh
Mặc dù 5 cột trong `Production-Prometheus-Telemetry-Dataset` có tên chứa từ `rps`, `rate`, hoặc `per_sec` (`django_rps`, `django_5xx_rate`, `websocket_rps`, `celery_failure_rate`, `network_rx_bytes_per_sec`, `network_tx_bytes_per_sec`), tài liệu tác giả xác nhận mọi truy vấn đã được tổng hợp (tính `rate()` / `avg()`) trước khi export thành CSV/Parquet. Giá trị các cột này tăng giảm tùy ý theo từng phút — không phải counter đơn điệu tăng tích lũy.

Nếu khai báo nhầm thành `counter` hoặc gọi `rate(prod_django_requests_per_second[5m])` trong PromQL, Prometheus sẽ hiểu mỗi lần giảm giá trị là một lần *counter reset* và lấy đạo hàm bậc hai, tạo ra con số vô nghĩa hoàn toàn.

## Quyết định
1. Khai báo **10/10 metric gốc** là `# TYPE <name> gauge` trong `packages/telemetry-contracts/metrics_registry.yaml` và đặt cờ khóa `allow_promql_rate: false`.
2. Toàn bộ Recording Rules, Alerting Rules và panel Grafana **cấm tuyệt đối** dùng `rate()`, `irate()`, hoặc `increase()` trên 10 metric gốc này.
3. Sử dụng đúng các hàm PromQL dành cho gauge: `avg_over_time`, `max_over_time`, `min_over_time`, `quantile_over_time`, `stddev_over_time`, `deriv`, `delta`, và phép chia vector tính tỷ lệ lỗi:
   `100 * prod_django_http_5xx_responses_per_second / clamp_min(prod_django_requests_per_second, 1e-6)`.

## Hệ quả & Đánh đổi
- **Tích cực:** Đảm bảo 100% tính đúng đắn toán học của PromQL và loại trừ lỗi phổ biến nhất khi dùng Prometheus trên dữ liệu pre-aggregated.
- **Chi phí:** Cần kiểm tra tự động mọi biểu thức PromQL bằng unit test regex + `promtool test rules`.

## Cơ chế kiểm chứng
- `metrics_registry.schema.json` khóa cứng `prometheus_type: const "gauge"` và `allow_promql_rate: const false`.
- Test tự động kiểm tra mọi file `infra/prometheus/rules/*.yml` và dashboard JSON không chứa `rate(prod_` / `irate(prod_` / `increase(prod_`.
