"""UC-05: 1-to-1 Prometheus HTTP API reconciliation against Silver Parquet."""

from __future__ import annotations

from data_pipeline.domain.entities import (
    AnomalyRuleConfig,
    MetricReconciliationResult,
    ReconciliationSummary,
    TelemetryContract,
)
from data_pipeline.domain.ports import (
    AuditReportPort,
    PrometheusQueryPort,
    SilverRepositoryPort,
)
from data_pipeline.domain.rules import is_missing, reconcile_series


def _render_reconciliation_md(summary: ReconciliationSummary) -> str:
    """Render Markdown audit log ``06_prometheus_reconciliation.md``.

    Args:
        summary: Computed ``ReconciliationSummary``.

    Returns:
        Formatted Markdown report string.
    """
    lines = [
        "# UC-05 — Đối Chiếu 1–1 Prometheus HTTP API vs. Silver Parquet\n",
        f"- **Kết quả tổng hợp:** `{'PASS' if summary.passed else 'FAIL'}`\n",
        (
            "| Metric gốc | Prometheus Metric | Mẫu Silver | Mẫu Prometheus | "
            "Thiếu TS | Dư TS | Sai số lớn nhất | Kết quả |"
        ),
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for r in summary.results:
        lines.append(
            f"| `{r.metric}` | `{r.prometheus_name}` | {r.expected_count:,} | "
            f"{r.actual_count:,} | {r.missing_timestamps} | {r.extra_timestamps} | "
            f"{r.max_abs_diff:.2e} | {'PASS' if r.passed else 'FAIL'} |"
        )
    return "\n".join(lines) + "\n"


class ReconcilePrometheusUseCase:
    """Verify every backfilled metric in Prometheus matches Silver Parquet 1-to-1."""

    def __init__(
        self,
        silver_port: SilverRepositoryPort,
        prometheus_port: PrometheusQueryPort,
        audit_port: AuditReportPort,
        contract: TelemetryContract,
        rules: AnomalyRuleConfig,
    ) -> None:
        """Initialize UC-05 with injected ports and contract tolerances.

        Args:
            silver_port: Read port for validated Silver rows.
            prometheus_port: HTTP range query port against Prometheus.
            audit_port: Markdown audit report writer port.
            contract: Shared ``TelemetryContract``.
            rules: Shared ``AnomalyRuleConfig`` specifying diff tolerance.
        """
        self._silver = silver_port
        self._prom = prometheus_port
        self._audit = audit_port
        self._contract = contract
        self._rules = rules

    def execute(self) -> ReconciliationSummary:
        """Query all 10 raw metrics from Prometheus and compare against Silver points.

        Returns:
            ``ReconciliationSummary`` detailing exact count and float parity.
        """
        rows = self._silver.read_validated_rows()
        if not rows:
            empty_summary = ReconciliationSummary(results=(), passed=False)
            self._audit.write_markdown(
                "06_prometheus_reconciliation.md", _render_reconciliation_md(empty_summary)
            )
            return empty_summary

        start_ts = rows[0].timestamp_utc_sec
        end_ts = rows[-1].timestamp_utc_sec
        step_sec = self._contract.dataset.expected_step_seconds
        mode = self._contract.historical_mode_label

        results: list[MetricReconciliationResult] = []
        for spec in self._contract.raw_metrics:
            expected_points = {
                row.timestamp_utc_sec: val
                for row in rows
                if (val := row.values.get(spec.source_column)) is not None and not is_missing(val)
            }
            promql = f'{spec.prometheus_name}{{source_mode="{mode}"}}'
            actual_points = self._prom.query_range(promql, start_ts, end_ts, step_sec)
            results.append(
                reconcile_series(
                    expected_points,
                    actual_points,
                    metric=spec.source_column,
                    prometheus_name=spec.prometheus_name,
                    max_abs_diff_tol=self._rules.reconciliation_max_abs_diff,
                    require_exact_count=self._rules.require_exact_sample_count,
                )
            )

        summary = ReconciliationSummary(
            results=tuple(results),
            passed=all(r.passed for r in results),
        )
        self._audit.write_markdown(
            "06_prometheus_reconciliation.md", _render_reconciliation_md(summary)
        )
        return summary
