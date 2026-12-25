# ADR-001: Chọn Kiến Trúc Polyglot Monorepo + Clean Architecture

- **Trạng thái:** Accepted (`2026-12-25`)
- **Cơ sở lý thuyết:** Domain-Driven Design Bounded Contexts (Eric Evans), Clean Architecture (Robert C. Martin, 2017), Ports & Adapters (Alistair Cockburn), Monorepo Architecture (Martin Fowler).

## Bối cảnh
Dự án cần xử lý đồng thời 4 bài toán có bản chất hoàn toàn khác nhau: (1) xử lý bảng Apache Parquet & phân tích thống kê chuỗi thời gian, (2) backfill và truy vấn Prometheus TSDB, (3) vận hành dịch vụ HTTP phát lại telemetry `/metrics` & kiểm tra sức khỏe phục vụ thuyết trình, và (4) biên dịch 4 Dashboard Grafana phức tạp có kiểm tra kiểu. Ép dùng 1 ngôn ngữ duy nhất sẽ làm suy giảm chất lượng kỹ thuật ở ít nhất một tầng.

## Quyết định
1. Tổ chức repository theo chuẩn **Polyglot Monorepo**:
   - `packages/telemetry-contracts/`: Single Source of Truth bằng YAML + JSON Schema cho cả Python, TypeScript, Prometheus và Grafana.
   - `apps/data-pipeline/` (**Python 3.12**): Data ingestion, kiểm toán chất lượng, Rolling Z-score/Robust MAD, Cross-Correlation Lag, OpenMetrics export và đối chiếu Prometheus HTTP API.
   - `apps/dashboard-builder/` (**TypeScript + `@grafana/grafana-foundation-sdk`**): Biên dịch 4 Dashboard Grafana JSON có kiểm tra kiểu.
   - `apps/telemetry-gateway/` (**TypeScript + NestJS + `prom-client`**): Live Replay Exporter (`/metrics`) và Audit/Health REST API có Swagger.
   - `infra/`: Docker Compose, cấu hình Prometheus (`prometheus.yml`, `rules/*.yml`) và thư mục Grafana provisioning.
2. Áp dụng **Clean Architecture** bên trong từng app: `infrastructure → adapters → application → domain`. Tầng `domain/` có **0 phụ thuộc** vào thư viện I/O hoặc framework.

## Hệ quả & Đánh đổi
- **Tích cực:** Mỗi công nghệ làm đúng sở trường; `domain/` và `application/` có thể unit test `< 1s` không cần Docker; hợp đồng không bao giờ lệch nhau giữa Python và TypeScript.
- **Chi phí:** Phải duy trì 2 bộ công cụ kiểm định (`ruff + pytest` cho Python; `tsc + vitest/jest` cho TypeScript) và tuân thủ chặt không import chéo giữa các `apps/*`.

## Cơ chế kiểm chứng
- Architecture Guard Test trong `apps/data-pipeline/tests/architecture/` kiểm tra AST tự động cấm `domain/` import `pandas`, `pyarrow`, `requests`, `docker`.
- JSON Schema validation trong `tests/test_contracts.py` bảo vệ tính toàn vẹn của `packages/telemetry-contracts/`.
