# ADR-002: Chiến Lược Hai Chế Độ Thời Gian — TSDB Backfill (`retention=2y`) & Live Replay Tách Biệt

- **Trạng thái:** Accepted (`2026-12-25`)
- **Cơ sở kỹ thuật:** Prometheus TSDB OpenMetrics Backfill (`promtool tsdb create-blocks-from openmetrics`), Prometheus Retention Lifecycle.

## Bối cảnh
Bộ dữ liệu `Production-Prometheus-Telemetry-Dataset` có dấu thời gian thực tế từ `2026-05-31 00:00:00 UTC` đến `2026-06-08 17:56:00 UTC` (8,75 ngày, `12.597` phút). Tại thời điểm thực hiện dự án (`2026-12`), dữ liệu đã cũ ~6,5 tháng. Prometheus mặc định áp `--storage.tsdb.retention.time=15d` nên sẽ xóa sạch toàn bộ block lịch sử ngay sau khi khởi động nếu không cấu hình lại. Ngoài ra, trong buổi bảo vệ môn học, nhóm cần vừa phân tích toàn bộ 8,75 ngày chính xác, vừa có thể trình diễn cảnh Prometheus scrape dữ liệu sống theo thời gian thực.

## Quyết định
1. **Chế độ chính (`source_mode="historical_backfill"`):**
   - Giữ nguyên **100% timestamp UTC gốc** (`2026-05-31 → 2026-06-08`).
   - Cấu hình `docker-compose.yml` với `--storage.tsdb.retention.time=2y`.
   - Nạp TSDB hoàn toàn tất định qua `promtool tsdb create-blocks-from openmetrics`.
   - Khóa time-range mặc định trên 4 Dashboard Grafana đúng cửa sổ `2026-05-31T00:00:00Z → 2026-06-08T17:56:00Z`.
2. **Chế độ demo tùy chọn (`source_mode="live_replay"`):**
   - Bật qua Docker profile `--profile replay` chạy `apps/telemetry-gateway` (NestJS + `prom-client`).
   - Phát lại tuần tự các mẫu từ `data/silver/` ra `/metrics` với nhãn `source_mode="live_replay"` (tốc độ mặc định `60x`).
   - Mọi PromQL trên 4 Dashboard phân tích lịch sử bắt buộc lọc tường minh `source_mode="historical_backfill"` để **tuyệt đối không trộn lẫn** hai chế độ.

## Hệ quả & Đánh đổi
- **Tích cực:** Đảm bảo 100% trung thực khoa học về thời gian gốc, đồng thời đáp ứng trải nghiệm demo Prometheus scrape sống ấn tượng.
- **Chi phí:** Mọi truy vấn PromQL cần kèm selector `source_mode="historical_backfill"`.

## Cơ chế kiểm chứng
- `docker compose config` kiểm tra flag `--storage.tsdb.retention.time=2y`.
- UC-05 (`reconcile_prometheus`) đối chiếu 1–1 số lượng mẫu và giá trị từng phút trên Prometheus HTTP API với `data/silver/telemetry_validated.parquet`.
