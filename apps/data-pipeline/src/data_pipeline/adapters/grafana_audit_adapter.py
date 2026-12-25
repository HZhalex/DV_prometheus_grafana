"""Clean Architecture Adapter auditing all provisioned Grafana dashboards live via HTTP API.

Fetches each provisioned dashboard from Grafana (`/api/dashboards/uid/{uid}`),
executes every panel's PromQL query through Grafana's own `/api/ds/query` engine
over the historical backfill window, and writes `outputs/audit_logs/07_grafana_audit.md`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from data_pipeline.domain.entities import TelemetryContract

_HTTP_OK = 200


@dataclass(frozen=True)
class GrafanaPanelQueryAudit:
    """Result of executing one dashboard panel query through live Grafana.

    Attributes:
        dashboard_uid: Provisioned Grafana dashboard UID.
        panel_title: Panel title displayed to users.
        ref_id: Query reference ID (e.g., ``A``, ``B``).
        expr: Resolved PromQL expression executed.
        frame_count: Number of data frames returned by Grafana.
        point_count: Total non-empty timestamp points across returned frames.
        error: Error message if Grafana returned an error, else ``None``.
        passed: ``True`` when HTTP 200, zero errors, and ``point_count > 0``.
    """

    dashboard_uid: str
    panel_title: str
    ref_id: str
    expr: str
    frame_count: int
    point_count: int
    error: str | None
    passed: bool


@dataclass(frozen=True)
class GrafanaAuditSummary:
    """Aggregate audit result across all provisioned Grafana dashboards.

    Attributes:
        dashboards_checked: Ordered list of verified dashboard UIDs.
        queries: Per-query execution results.
        passed: ``True`` iff all dashboards exist and every query passed.
    """

    dashboards_checked: tuple[str, ...]
    queries: tuple[GrafanaPanelQueryAudit, ...]
    passed: bool


def _iter_panel_targets(
    panels: list[dict[str, Any]],
) -> list[tuple[str, str, str]]:
    """Extract ``(panel_title, ref_id, raw_expr)`` tuples recursively from Grafana panels.

    Args:
        panels: List of Grafana panel or row JSON objects.

    Returns:
        Flattened list of panel query specifications.
    """
    extracted: list[tuple[str, str, str]] = []
    for panel in panels:
        if panel.get("type") == "row":
            nested = panel.get("panels")
            if isinstance(nested, list):
                extracted.extend(_iter_panel_targets(nested))
            continue
        title = str(panel.get("title", "<untitled>"))
        for target in panel.get("targets") or []:
            expr = target.get("expr")
            if isinstance(expr, str) and expr.strip():
                ref_id = str(target.get("refId", "A"))
                extracted.append((title, ref_id, expr))
    return extracted


def _execute_grafana_query(
    session: requests.Session,
    grafana_url: str,
    expr: str,
    start_iso: str,
    end_iso: str,
) -> tuple[int, int, str | None]:
    """Run one PromQL query via Grafana ``/api/ds/query`` proxy endpoint.

    Args:
        session: Authenticated ``requests.Session``.
        grafana_url: Base URL of Grafana (no trailing slash).
        expr: Resolved PromQL expression.
        start_iso: Range start ISO-8601 UTC timestamp.
        end_iso: Range end ISO-8601 UTC timestamp.

    Returns:
        Tuple of ``(frame_count, point_count, error_message)``.
    """
    resp = session.post(
        f"{grafana_url}/api/ds/query",
        json={
            "from": start_iso,
            "to": end_iso,
            "queries": [
                {
                    "refId": "A",
                    "datasource": {"type": "prometheus", "uid": "prometheus-main"},
                    "expr": expr,
                    "intervalMs": 60000,
                    "maxDataPoints": 1500,
                }
            ],
        },
        timeout=20,
    )
    if resp.status_code != _HTTP_OK:
        return 0, 0, f"HTTP {resp.status_code}: {resp.text[:200]}"
    result = resp.json().get("results", {}).get("A", {})
    if result.get("error"):
        return 0, 0, str(result["error"])
    frames = result.get("frames") or []
    points = 0
    for frame in frames:
        values = frame.get("data", {}).get("values") or []
        if values and isinstance(values[0], list):
            points += len(values[0])
    return len(frames), points, None


def _render_grafana_audit_md(summary: GrafanaAuditSummary) -> str:
    """Format ``07_grafana_audit.md`` summarizing every live Grafana panel query.

    Args:
        summary: Completed ``GrafanaAuditSummary``.

    Returns:
        Markdown report text.
    """
    passed_count = sum(1 for q in summary.queries if q.passed)
    lines = [
        "# Kiểm Toán Live Grafana Provisioning & Toàn Bộ Truy Vấn Panel (`07_grafana_audit.md`)\n",
        f"- **Kết quả tổng hợp:** `{'PASS' if summary.passed else 'FAIL'}`",
        f"- **Số dashboard tự động nạp (auto-provisioned):** `{len(summary.dashboards_checked)}`",
        f"- **Số truy vấn panel đạt chuẩn:** `{passed_count} / {len(summary.queries)}`\n",
        "| Dashboard UID | Panel | Ref | Frames | Points | Lỗi | Trạng thái |",
        "|---|---|---|---:|---:|---|---|",
    ]
    for q in summary.queries:
        err = q.error or "—"
        lines.append(
            f"| `{q.dashboard_uid}` | {q.panel_title} | `{q.ref_id}` | "
            f"{q.frame_count} | {q.point_count:,} | {err} | {'PASS' if q.passed else 'FAIL'} |"
        )
    return "\n".join(lines) + "\n"


def run_live_grafana_audit(
    grafana_url: str,
    contract: TelemetryContract,
    audit_dir: Path,
    *,
    username: str = "admin",
    password: str = "admin",
    dashboard_uids: tuple[str, ...] = (
        "dv-01-executive-overview",
        "dv-02-app-celery-deepdive",
        "dv-03-infra-saturation",
        "dv-04-data-quality-anomaly",
    ),
) -> GrafanaAuditSummary:
    """Verify all provisioned Grafana dashboards and every panel query end-to-end.

    Args:
        grafana_url: Live Grafana base URL (e.g., ``http://localhost:3000``).
        contract: Shared ``TelemetryContract`` providing window bounds & mode label.
        audit_dir: Output directory for ``07_grafana_audit.md``.
        username: Grafana Basic Auth username.
        password: Grafana Basic Auth password.
        dashboard_uids: Provisioned dashboard UIDs to verify.

    Returns:
        ``GrafanaAuditSummary`` capturing every executed panel query.
    """
    base = grafana_url.rstrip("/")
    session = requests.Session()
    session.auth = (username, password)
    mode = contract.historical_mode_label
    start_iso = contract.dataset.expected_actual_start_utc
    end_iso = contract.dataset.expected_actual_end_utc

    checked: list[str] = []
    audits: list[GrafanaPanelQueryAudit] = []

    for uid in dashboard_uids:
        resp = session.get(f"{base}/api/dashboards/uid/{uid}", timeout=10)
        if resp.status_code != _HTTP_OK:
            audits.append(
                GrafanaPanelQueryAudit(
                    dashboard_uid=uid,
                    panel_title="<dashboard missing>",
                    ref_id="-",
                    expr="",
                    frame_count=0,
                    point_count=0,
                    error=f"HTTP {resp.status_code}",
                    passed=False,
                )
            )
            continue
        checked.append(uid)
        dash = resp.json().get("dashboard", {})
        targets = _iter_panel_targets(dash.get("panels") or [])
        for panel_title, ref_id, raw_expr in targets:
            resolved = raw_expr.replace("$source_mode", mode).replace("${source_mode}", mode)
            frames, points, err = _execute_grafana_query(
                session, base, resolved, start_iso, end_iso
            )
            audits.append(
                GrafanaPanelQueryAudit(
                    dashboard_uid=uid,
                    panel_title=panel_title,
                    ref_id=ref_id,
                    expr=resolved,
                    frame_count=frames,
                    point_count=points,
                    error=err,
                    passed=(err is None and points > 0),
                )
            )

    summary = GrafanaAuditSummary(
        dashboards_checked=tuple(checked),
        queries=tuple(audits),
        passed=(len(checked) == len(dashboard_uids) and all(a.passed for a in audits)),
    )
    audit_dir.mkdir(parents=True, exist_ok=True)
    (audit_dir / "07_grafana_audit.md").write_text(
        _render_grafana_audit_md(summary),
        encoding="utf-8",
    )
    return summary
