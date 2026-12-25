# ADR-005: Phát Hiện Ứng Viên Bất Thường Thống Kê Không Có Nhãn Ground-Truth

- **Trạng thái:** Accepted (`2026-12-25`)
- **Cơ sở khoa học:** Robust Statistics (Leys et al., 2013 — MAD vs. Mean/Std), Time-Series Cross-Correlation Analysis.

## Bối cảnh
Bộ dữ liệu `Production-Prometheus-Telemetry-Dataset` ghi rõ `Ground-truth labels: none` (không có log sự cố độc lập xác nhận). Tuy nhiên, dữ liệu chứa các biến động cực mạnh: `django_5xx_rate` vọt từ `p99 = 0,011` lên `11,73/s`, `celery_queue_depth` dồn lên `266.887` tasks, `cpu_utilization` đạt `98,39%`, `websocket_avg_latency` đạt `0,800s`.

Nếu chỉ dùng Rolling Z-score (trung bình + độ lệch chuẩn), chính một spike cực lớn sẽ kéo lệch trung bình và phóng đại độ lệch chuẩn (*masking effect*), làm sót các bất thường liền kề.

## Quyết định
1. Dùng **2 bộ dò thống kê song song** (cấu hình hoàn toàn trong `packages/telemetry-contracts/anomaly_rules.yaml`):
   - **Rolling Z-score** (cửa sổ `60` phút & `1440` phút, ngưỡng `|Z| >= 3.0`).
   - **Rolling Robust MAD-Z** (`0.6745 * (x - median) / MAD`, tương đương chia cho `1.4826 * MAD`, ngưỡng `|MAD-Z| >= 3.5`) để kháng lại outlier cực trị.
2. Kết hợp **Phân tích tương quan chéo có độ trễ (`Cross-Correlation Lag ±15 phút`)** giữa 8 cặp metric liên tầng App–Worker–Infra nhằm kiểm tra xem các bất thường có lan truyền dây chuyền hay độc lập.
3. **Quy tắc truyền thông trung thực:** Mọi nhãn hiển thị trên Grafana, Alerting Rules và báo cáo đều dùng thuật ngữ **"Ứng viên bất thường thống kê (Statistical Anomaly Candidate)"**, kèm cảnh báo rõ dataset không có ground-truth.

## Hệ quả & Đánh đổi
- **Tích cực:** Kết hợp trực quan hóa thời gian thực (Prometheus Alerting Rules) với nền tảng thống kê vững (Robust MAD), chống ảo giác nguyên nhân gốc rễ.
- **Chi phí:** Không tính được Precision/Recall truyền thống do thiếu nhãn ground-truth; thay vào đó đánh giá bằng tính nhất quán giữa 2 bộ dò và đối chứng liên tầng.

## Cơ chế kiểm chứng
- Unit test trên chuỗi tổng hợp có spike nhân tạo kiểm chứng cả Rolling Z-score và Robust MAD phát hiện đúng vị trí spike mà không bị lỗi chia cho 0 (`MAD == 0`).
