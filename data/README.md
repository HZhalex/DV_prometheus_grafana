# `data/` — Lưu Trữ Dữ Liệu Cục Bộ Chuẩn Medallion Architecture

## 1. Vai trò thư mục
Lưu trữ toàn bộ vòng đời dữ liệu theo mô hình **Medallion Architecture (Bronze / Silver / Gold + Quarantine)** 100% cục bộ. Toàn bộ file dữ liệu bị chặn bởi `.gitignore` (chỉ giữ `README.md` và `.gitkeep`).

## 2. Input → Output / Schema
- `bronze/` **(Bất biến)**: Dữ liệu nguyên trạng tải từ `ashkantaravati/Production-Prometheus-Telemetry-Dataset` (`raw/*.parquet`, `merged/dataset.parquet`, `merged/metadata.json`) kèm tệp kiểm chứng SHA-256.
- `silver/`: `telemetry_validated.parquet` đã kiểm chứng schema, timestamp UTC 60s đều và biên vật lý — **bảo toàn 100% giá trị `NaN` gốc** (ADR-003).
- `quarantine/`: Các điểm vi phạm biên vật lý (nếu có) kèm cột `quarantine_reason` để đảm bảo bảo toàn `Bronze == Silver + Quarantine`.
- `gold/`: Bảng phân tích dẫn xuất (`telemetry_enriched.parquet`, `anomaly_candidates.csv`, `cross_correlation_lags.csv`, `diurnal_profiles.csv`) và `gold/openmetrics/*.om` (chuẩn OpenMetrics 1.0 dùng cho `promtool` backfill).

## 3. File được phép vs. Cấm sửa
- **Cấm tuyệt đối sửa/xóa:** Bất kỳ tệp nào trong `data/bronze/`.
- **Được phép ghi đè tự động (Idempotent):** `silver/`, `quarantine/`, `gold/` tái tạo sạch mỗi khi chạy `apps/data-pipeline`.

## 4. Lệnh chạy & kiểm tra
```powershell
Get-ChildItem -Path "data" -Recurse -File
```
