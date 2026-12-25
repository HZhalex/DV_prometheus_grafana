# `packages/` — Các Gói Hợp Đồng & Thành Phần Dùng Chung

## 1. Vai trò thư mục
Lưu trữ các hợp đồng dữ liệu, schema và thành phần tái sử dụng chung giữa Python và TypeScript trong Monorepo để đảm bảo nguyên tắc **Single Source of Truth**.

## 2. Input → Output / Schema
- `packages/telemetry-contracts/`: Chứa `metrics_registry.yaml`, `anomaly_rules.yaml`, `labels_vi.yaml` và JSON Schemas kiểm định tự động (`schemas/*.schema.json`).

## 3. File được phép vs. Cấm sửa
- **Được phép:** Nâng cấp phiên bản hợp đồng khi có ADR đi kèm và vượt qua toàn bộ bộ test schema.
- **Cấm:** Không đưa logic phụ thuộc framework (NestJS/Docker/pandas) vào `packages/telemetry-contracts/`.

## 4. Lệnh chạy & kiểm tra
```powershell
.\.venv\Scripts\pytest.exe apps\data-pipeline\tests\contracts\test_telemetry_contracts.py -v
```
