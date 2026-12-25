# AGENT.md — Luật Tối Cao & Kiến Trúc Monorepo `DV_prometheus_grafana`

Tài liệu này là hợp đồng kỹ thuật bắt buộc cho mọi AI Agent và thành viên phát triển trên repo
**Phân tích & Trực quan hóa Telemetry Hệ thống Cloud-Native bằng Prometheus & Grafana**
(nguồn dữ liệu: `ashkantaravati/Production-Prometheus-Telemetry-Dataset`).

---

## 1. Luật Khóa Cứng (Hard Guardrails)

### 1.1. Quy trình làm việc theo Phase (Inside-Out Clean Architecture)
1. **Đọc trước — Thiết kế — Làm từng Phase — Dừng chờ duyệt:**
   - Bắt buộc đọc cấu trúc và hợp đồng liên quan trước khi sửa mã nguồn.
   - Tuyệt đối **không gộp nhiều Phase** trong một lượt. Kết thúc mỗi Phase phải chạy đủ kiểm chứng tự động (`ruff`, `pytest`, TypeScript check/test, `promtool` / `docker compose config` tùy Phase), xuất **Báo cáo Bàn giao 5 mục** và **DỪNG CHỜ XÁC NHẬN**.
2. **Hợp đồng Báo cáo Bàn giao cuối mỗi Phase (Đủ 5 mục):**
   1. Danh sách chính xác các file đã tạo / sửa / xóa kèm mô tả 1 dòng.
   2. Kết quả thực chạy của toàn bộ công cụ kiểm chứng thuộc Phase đó (`ruff`, `pytest`, `npm` / `tsc`, `promtool`, `docker compose config`, reconciliation audit...).
   3. Xác nhận tuân thủ Data Contract, Clean Architecture Dependency Rule & Phương trình bảo toàn.
   4. Các rủi ro, giả định kỹ thuật hoặc điểm còn mở (nếu có).
   5. Câu hỏi xác nhận để duyệt trước khi chuyển sang Phase tiếp theo.

### 1.2. Luật Bảo Toàn Dữ Liệu & Trung Thực Khoa Học
1. **Bất biến tầng Bronze (`data/bronze/`):** Cấm tuyệt đối sửa tay, ghi đè, nội suy hay xóa bất kỳ file nào tải từ `Production-Prometheus-Telemetry-Dataset`. Mọi kiểm chứng đối chiếu dùng SHA-256.
2. **Cấm `fillna(0)` cho giá trị thiếu (`NaN`):** Dữ liệu gốc phân biệt rõ `0.0` (đã đo được bằng 0) với `NaN` (`1.654` điểm `django_5xx_rate`, `1` điểm `django_rps`, `1` điểm `celery_failure_rate`). Khi xuất OpenMetrics để nạp vào Prometheus, **bắt buộc bỏ qua mẫu `NaN` (omit sample)** để Prometheus lưu đúng khoảng trống *No Data*, đồng thời bật `Connect null values: Never` trên Grafana và tách riêng metric cờ `prod_telemetry_missing_flag`.
3. **Cấm sửa giả timestamp gốc trong chuỗi lịch sử:** Chuỗi TSDB backfill bắt buộc giữ nguyên 100% timestamp UTC gốc (`2026-05-31 00:00:00 UTC → 2026-06-08 17:56:00 UTC`) với nhãn `source_mode="historical_backfill"` và cấu hình `--storage.tsdb.retention.time=2y` (tránh Prometheus xóa sạch block cũ hơn 15 ngày). Chế độ demo phát lại trực tiếp (`apps/telemetry-gateway`) phải tách hoàn toàn bằng nhãn `source_mode="live_replay"` và job scrape riêng.
4. **Toán học PromQL đúng bản chất (`gauge`, cấm `rate()`):** Toàn bộ 10 cột trong dataset đã là **pre-aggregated gauge/rate** trước khi export. Bắt buộc khai báo `# TYPE ... gauge` trong OpenMetrics và **CẤM TUYỆT ĐỐI** gọi `rate()`, `irate()`, hoặc `increase()` lên 10 metric gốc này trong PromQL / Recording Rules / Grafana Dashboards.
5. **Low-Cardinality Labels & Cấm bịa nhãn hạ tầng:** Cấm tự sinh `host`, `pod`, `node`, `instance` giả. Chỉ sử dụng bộ nhãn ngữ nghĩa tĩnh, cardinality thấp định nghĩa tại `packages/telemetry-contracts/metrics_registry.yaml` (`tier`, `subsystem`, `signal`, `source_mode`).
6. **Trung thực với Ground-Truth (`Ground-truth labels: none`):** Cấm gọi bất kỳ spike nào là *"sự cố đã xác nhận (Confirmed Incident)"*. Mọi phát hiện phải gọi đúng thuật ngữ **"Ứng viên bất thường thống kê (Statistical Anomaly Candidate)"** kèm công thức và ngưỡng đọc từ `packages/telemetry-contracts/anomaly_rules.yaml`.

### 1.3. Luật Kiến Trúc (Monorepo + Clean Architecture + Everything-as-Code)
1. **Ranh giới Monorepo:**
   - Các ứng dụng trong `apps/*` **tuyệt đối không import trực tiếp mã nội bộ của nhau**.
   - `packages/telemetry-contracts/` là **Single Source of Truth** duy nhất cho tên metric, đơn vị, biên vật lý, ngưỡng bất thường và nhãn hiển thị — **cấm hardcode** trong Python, TypeScript, hay PromQL.
2. **Clean Architecture Dependency Rule (Luật Phụ thuộc hướng tâm):**
   - Bên trong mỗi app (`apps/data-pipeline`, `apps/dashboard-builder`, `apps/telemetry-gateway`):
     `infrastructure` → `adapters` → `application` → `domain`.
   - Tầng `domain/` **cấm tuyệt đối** import thư viện I/O hoặc framework (`pandas`, `pyarrow`, `requests`, `docker`, `@nestjs/*`, `prom-client`, `fs`). Được ép kiểm tra tự động bằng Architecture Guard Test.
3. **Everything-as-Code (Cấm click tay mất dấu):**
   - 100% cấu hình Prometheus (`infra/prometheus/`), Grafana datasources & dashboards (`infra/grafana/provisioning/`), và `docker-compose.yml` phải lưu dưới dạng code có kiểm tra tự động.
   - Các file JSON trong `infra/grafana/provisioning/dashboards/` do `apps/dashboard-builder` biên dịch ra — không chỉnh tay rồi bỏ qua code builder.
4. **Chuẩn trực quan hóa học thuật (Munzner · Cleveland–McGill · Tufte):**
   - Khóa đúng đơn vị Grafana (`reqps`, `Bps`, `s`, `percent`, `short`), ngôn ngữ **Song ngữ kỹ thuật** (tiêu đề/mô tả/cảnh báo Tiếng Việt, tên chỉ số kỹ thuật chuẩn quốc tế).
   - Cấm Pie Chart, 3D Chart, Dual-axis lệch tỷ lệ; ưu tiên Small Multiples đồng bộ Shared Crosshair.

---

## 2. Tiêu Chuẩn Mã Nguồn Đa Ngôn Ngữ (Polyglot Guardrails)

### 2.1. Python (`apps/data-pipeline/`)
- Chạy qua `.venv` cục bộ trong thư mục gốc repo — không dùng Python global, không dùng `.ipynb`.
- `ruff check .` và `ruff format --check .` đạt 0 lỗi; độ phức tạp `max-complexity <= 10`, `max-branches <= 10`, `max-statements <= 45`, `max-args <= 7`.
- Type annotations 100% (cấm bare `list`/`dict`), Google-style docstring đầy đủ, 100% dùng `pathlib.Path`, băm tất định bằng `hashlib.sha256`.
- Không lách linter bằng `# noqa` / `# type: ignore` nếu không có giải thích kỹ thuật ngay trên dòng đó.

### 2.2. TypeScript (`apps/dashboard-builder/` & `apps/telemetry-gateway/`)
- Quản lý qua root `package.json` (npm workspaces) trên Node.js 24+.
- `strict: true` trong `tsconfig.json`, cấm `any` ngầm định, kiểm tra bằng `tsc --noEmit`, unit test bằng Vitest / Jest.

### 2.3. Prometheus & Docker (`infra/`)
- Mọi thay đổi `prometheus.yml` và `rules/*.yml` phải vượt qua `promtool check config`, `promtool check rules`, và `promtool test rules` trong Docker container `prom/prometheus`.
- Mọi thay đổi `docker-compose.yml` phải vượt qua `docker compose config`.

---

## 3. Lệnh Kiểm Chứng Chuẩn (Windows PowerShell)

```powershell
# Python lint, format & tests
.\.venv\Scripts\ruff.exe check apps\data-pipeline
.\.venv\Scripts\ruff.exe format --check apps\data-pipeline
.\.venv\Scripts\pytest.exe apps\data-pipeline\tests -v

# Docker Compose validation
docker compose config -q
```
