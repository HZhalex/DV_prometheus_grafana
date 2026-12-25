# `docs/` — Tài Liệu Kiến Trúc, ADRs & Phương Pháp Luận

## 1. Vai trò thư mục
Lưu trữ toàn bộ tài liệu thiết kế hệ thống có cơ sở khoa học, các Bản ghi Quyết định Kiến trúc (**ADR** theo chuẩn Michael Nygard), tài liệu PromQL và phương pháp luận trực quan hóa cho dự án `DV_prometheus_grafana`.

## 2. Input → Output / Schema
- `adr/ADR-001-polyglot-monorepo-clean-architecture.md`: Lý do chọn Polyglot Monorepo (`Python + TypeScript/NestJS + Grafana SDK`) và Clean Architecture.
- `adr/ADR-002-prometheus-tsdb-backfill-and-live-replay.md`: Chiến lược hai chế độ thời gian tách biệt (`historical_backfill` `retention=2y` vs. `live_replay`).
- `adr/ADR-003-missing-values-no-zero-imputation.md`: Luật xử lý `1.654` giá trị `NaN` của `django_5xx_rate` (cấm `fillna(0)`).
- `adr/ADR-004-preaggregated-gauge-no-promql-rate.md`: Luật khai báo `# TYPE gauge` và cấm `rate()`/`irate()` trong PromQL.
- `adr/ADR-005-statistical-anomaly-candidates-no-ground-truth.md`: Cơ sở thống kê phát hiện ứng viên bất thường không nhãn ground-truth.
- `adr/ADR-006-typed-grafana-dashboards-as-code.md`: Quản lý 4 Dashboard Grafana bằng TypeScript Foundation SDK (Dashboards-as-Code).
- `adr/ADR-007-testing-strategy-and-github-ci.md`: Chiến lược kiểm thử 7 lớp, quy ước đặt tên và tự động hóa CI trên GitHub Actions.

## 3. File được phép vs. Cấm sửa
- **Được phép:** Thêm ADR mới khi có quyết định kiến trúc mới hoặc bổ sung tài liệu ở các Phase sau.
- **Cấm:** Không sửa âm thầm quyết định đã khóa trong ADR cũ mà không cập nhật trạng thái (`Superseded by ADR-XXX`).

## 4. Lệnh chạy & kiểm tra
```powershell
Get-ChildItem -Path "docs" -Recurse -File
```
