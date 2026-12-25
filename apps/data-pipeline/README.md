# `apps/data-pipeline/` — Python Data & Statistical Engine (Clean Architecture)

## 1. Vai trò thư mục
Ứng dụng Python 3.12 thực thi vòng đời xử lý dữ liệu Medallion (`Bronze → Silver → Gold`), phân tích thống kê chuỗi thời gian (Rolling Z-score, Robust MAD, Cross-Correlation Lag), xuất chuẩn OpenMetrics 1.0, và đối chiếu 1–1 dữ liệu qua Prometheus HTTP API.

## 2. Input → Output / Schema
- **Clean Architecture Dependency Rule:** `infrastructure` → `adapters` → `application` → `domain`.
  - `src/data_pipeline/domain/`: Entities, Value Objects, Pure Domain Rules & Port Interfaces (**0 phụ thuộc thư viện ngoài**).
  - `src/data_pipeline/application/`: Use Cases (`UC-01` → `UC-05`).
  - `src/data_pipeline/adapters/`: Triển khai Ports (Parquet, OpenMetrics, Docker `promtool`, Prometheus HTTP API).
  - `src/data_pipeline/infrastructure/`: Composition Root (DI), YAML Contract Loader, CLI.
- **Đọc cấu hình duy nhất từ:** `packages/telemetry-contracts/*.yaml`.

## 3. File được phép vs. Cấm sửa
- **Cấm tuyệt đối:** Không import `pandas`, `pyarrow`, `requests`, `subprocess`, `docker` bên trong `src/data_pipeline/domain/`.
- **Cấm:** Không hardcode tên metric, đơn vị, biên vật lý hay ngưỡng cảnh báo trong `.py`.

## 4. Lệnh chạy & kiểm tra
```powershell
.\.venv\Scripts\ruff.exe check apps\data-pipeline
.\.venv\Scripts\ruff.exe format --check apps\data-pipeline
.\.venv\Scripts\pytest.exe apps\data-pipeline\tests -v
```
