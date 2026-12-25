# ADR-007: Chiến Lược Kiểm Thử 7 Lớp & Quản Lý CI Trên GitHub Actions

- **Trạng thái:** Accepted (`2026-12-25`)
- **Cơ sở lý thuyết:** Practical Test Pyramid (Mike Cohn / Martin Fowler), Arrange–Act–Assert & Naming Conventions (Roy Osherove — *The Art of Unit Testing*), Equivalence Partitioning & Boundary Value Analysis (ISTQB / Myers), Evolutionary Fitness Functions (Neal Ford et al.), Prometheus `promtool test rules`.

## Bối cảnh
Hệ thống là một Polyglot Monorepo (`Python + TypeScript/NestJS + Grafana SDK + Prometheus Docker`). Nếu kiểm thử tùy hứng hoặc chỉ test thủ công bằng mắt trên UI, mọi sai sót về biên vật lý, rò rỉ `fillna(0)`, lỗi PromQL `rate()` trên gauge, hoặc vi phạm ranh giới Clean Architecture sẽ dễ dàng lọt lên nhánh `main`.

## Quyết định
1. **Áp dụng Kim tự tháp Kiểm thử 7 lớp:**
   - Static Quality Gates (`ruff check`, `ruff format --check`, `tsc --noEmit`, `docker compose config`).
   - Contract & JSON Schema Tests (`@pytest.mark.contract`).
   - Clean Architecture AST Fitness Tests (`@pytest.mark.architecture`).
   - Pure Domain & Use Case Unit Tests với In-Memory Fake Ports (`@pytest.mark.unit`, chạy `< 2s`).
   - PromQL & Rules Unit Tests bằng công cụ gốc `promtool check config/rules` & `promtool test rules`.
   - Adapter & Gateway Integration Tests trên synthetic fixtures nhỏ (`@pytest.mark.integration`).
   - Live System & Reconciliation E2E trên Docker Prometheus + Grafana (`@pytest.mark.e2e`).
2. **Quy ước đặt tên chuẩn:**
   - Python: `test_<module>.py`, hàm `test_<unit>_<condition>_<expected_result>()`.
   - TypeScript: `<module>.spec.ts` (unit/integration) và `<module>.e2e-spec.ts` (NestJS e2e).
   - Prometheus: `*_test.yml` đặt cạnh `*_rules.yml`.
3. **Tự động hóa trên GitHub Actions (`.github/workflows/ci.yml`):**
   - 3 job song song Fail-Fast (`python-quality-and-tests`, `typescript-quality-and-tests`, `prometheus-config-and-rules`), chạy trên mọi `push` vào `main` và mọi `pull_request`, lưu JUnit XML test artifacts.

## Hệ quả & Đánh đổi
- **Tích cực:** Mọi commit lên `main` đều có dấu kiểm chứng công khai; ngăn chặn sớm vi phạm ADR-001..006; chạy nhanh mà không cần commit dữ liệu thật lên Git.
- **Chi phí:** Mỗi Use Case hoặc quy tắc mới bắt buộc có unit test đi kèm và khai báo marker tường minh (`--strict-markers`).

## Cơ chế kiểm chứng
- Workflow `.github/workflows/ci.yml` xanh 100% trên GitHub Actions sau mỗi commit/PR.
- `pytest --strict-markers` từ chối mọi test gắn marker sai quy ước.
