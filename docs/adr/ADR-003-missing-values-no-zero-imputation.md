# ADR-003: Chính Sách Xử Lý Giá Trị Thiếu (`NaN`) — Cấm `fillna(0)` Trước Khi Nạp TSDB

- **Trạng thái:** Accepted (`2026-12-25`)
- **Cơ sở khoa học:** Data Quality Integrity, Munzner Visualization Honesty Principle.

## Bối cảnh
Khảo sát thực tế trên `dataset.csv` (`12.597` dòng) ghi nhận:
- `django_5xx_rate`: **1.654 ô `NaN` (`13,13011%`)**, bên cạnh **9.234 ô bằng `0.0`** và `1.709` ô `> 0`.
- `django_rps`: `1` ô `NaN` (tại dòng 0: `2026-05-31 00:00:00 UTC`).
- `celery_failure_rate`: `1` ô `NaN` (tại dòng 0: `2026-05-31 00:00:00 UTC`).
- 7 cột còn lại: `0` ô `NaN`.

Trong hệ thống giám sát thực tế, `0.0` có nghĩa *"đã đo được và không có lỗi 5xx"*, còn `NaN` có nghĩa *"không có series trả về / scrape gap / chưa đủ cửa sổ rate tại thời điểm khởi tạo"*. Nếu dùng `fillna(0)`, ta sẽ **ngụy tạo 1.654 phút không lỗi**, làm sai lệch nghiêm trọng trung bình lỗi và đánh lừa người xem biểu đồ.

## Quyết định
1. **Tầng Bronze & Silver:** Bảo toàn 100% giá trị `NaN` gốc (`0` ô bị điền khống).
2. **Tầng OpenMetrics (`UC-04`):** Áp dụng `null_policy: omit_never_zero` — bỏ qua mọi ô `NaN` khi ghi mẫu cho 10 metric gốc. Số mẫu gốc xuất ra phải bảo toàn tuyệt đối: `12.597 × 10 − 1.656 = 124.314` mẫu.
3. **Minh bạch hóa trên Prometheus & Grafana:**
   - Xuất thêm metric chất lượng dữ liệu riêng `prod_telemetry_missing_flag{source_column="...", source_mode="historical_backfill"}` (`1` khi thiếu, `0` khi có mặt).
   - Trong `apps/dashboard-builder`, bắt buộc cấu hình **`Connect null values: Never`** (`spanNulls: false`) cho các chuỗi có thiếu dữ liệu để hiển thị trung thực các khoảng đứt gãy.

## Hệ quả & Đánh đổi
- **Tích cực:** Phản ánh trung thực 100% khoảng trống dữ liệu; tạo ra một góc nhìn kiểm toán chất lượng dữ liệu giá trị ở Dashboard 04.
- **Chi phí:** Các công thức PromQL kết hợp `django_5xx_rate` và `django_rps` chỉ xuất giá trị tại các phút cả hai đều tồn tại (đúng bản chất vector matching của PromQL).

## Cơ chế kiểm chứng
- Kiểm toán bảo toàn: `openmetrics_raw_samples == 124314` và `prom_query_count(prod_django_http_5xx_responses_per_second) == 10943`.
- Unit test trong `apps/dashboard-builder` xác nhận `spanNulls === false`.
