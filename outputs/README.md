# `outputs/` — Báo Cáo Kiểm Toán, Ảnh Chụp Grafana & Dataset Manifest

## 1. Vai trò thư mục
Lưu trữ toàn bộ bằng chứng kiểm chứng tự động (audit logs), ảnh chụp độ phân giải cao các dashboard Grafana phục vụ báo cáo môn học (`snapshots/`), và tệp `dataset_manifest.json` truy vết phiên bản & mã băm SHA-256.

## 2. Input → Output / Schema
- `audit_logs/`: `01_ingest_audit.md`, `02_quality_report.md`, `06_prometheus_reconciliation.md`, `07_grafana_audit.md` (bị chặn bởi `.gitignore`).
- `snapshots/`: Ảnh chụp độ phân giải cao 4 Dashboard Grafana cho báo cáo cuối kỳ (bị chặn bởi `.gitignore`).
- `dataset_manifest.json`: Được theo dõi bởi Git; chứa `version`, `git_commit`, `generated_at_utc`, số dòng/mẫu từng tầng, trạng thái bảo toàn & đối chiếu Prometheus API (`reconciliation_passed`), và SHA-256 các artifact chính.

## 3. File được phép vs. Cấm sửa
- **Được phép ghi đè tự động:** Sinh tự động bởi `apps/data-pipeline`.
- **Cấm:** Không sửa tay số liệu kiểm toán hay mã băm SHA-256 trong `dataset_manifest.json`.

## 4. Lệnh chạy & kiểm tra
```powershell
Get-ChildItem -Path "outputs" -Recurse -File
```
