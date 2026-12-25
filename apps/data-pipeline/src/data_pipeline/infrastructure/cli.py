"""CLI entrypoint orchestrating Clean Architecture Use Cases UC-01 through UC-05."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from data_pipeline.adapters.bronze_parquet_adapter import download_bronze_dataset
from data_pipeline.adapters.grafana_audit_adapter import run_live_grafana_audit
from data_pipeline.adapters.manifest_adapter import write_dataset_manifest
from data_pipeline.domain.entities import EnrichedMetricScores
from data_pipeline.infrastructure.container import PipelineContainer, PipelinePaths


def _default_repo_root() -> Path:
    """Resolve the monorepo root from this module's filesystem location.

    Returns:
        Absolute path to ``DV_prometheus_grafana`` root.
    """
    return Path(__file__).resolve().parents[5]


def _run_download(container: PipelineContainer) -> None:
    """Download immutable Bronze files from upstream GitHub repository if missing.

    Args:
        container: Wired ``PipelineContainer``.
    """
    res = download_bronze_dataset(container.paths.bronze_dir, container.contract)
    print(f"[download] processed {len(res)} Bronze files -> {container.paths.bronze_dir}")


def _run_data_stages(
    container: PipelineContainer,
    step: str,
) -> dict[str, EnrichedMetricScores] | None:
    """Execute requested Medallion data stages (UC-01 through UC-04).

    Args:
        container: Wired ``PipelineContainer``.
        step: Selected CLI step name.

    Returns:
        Per-metric Gold score bundles when UC-03 ran, otherwise ``None``.

    Raises:
        RuntimeError: If any hard verification gate fails.
    """
    scores: dict[str, EnrichedMetricScores] | None = None

    if step in ("download", "all-data"):
        _run_download(container)

    if step in ("ingest", "all-data"):
        t0 = time.perf_counter()
        res_uc1 = container.ingest_verify().execute()
        print(
            f"[UC-01] rows={res_uc1.row_count} dups={res_uc1.duplicate_timestamps} "
            f"gaps={res_uc1.non_step_gaps} drift={res_uc1.metadata_start_drift_detected} "
            f"passed={res_uc1.passed} ({time.perf_counter() - t0:.2f}s)"
        )
        if not res_uc1.passed:
            raise RuntimeError("UC-01 Bronze integrity gate FAILED.")

    if step in ("silver", "all-data"):
        t0 = time.perf_counter()
        res_uc2 = container.validate_silver().execute()
        print(
            f"[UC-02] in={res_uc2.ledger.input_count} kept={res_uc2.ledger.kept_count} "
            f"quarantine={res_uc2.ledger.quarantined_count} diff={res_uc2.ledger.diff} "
            f"passed={res_uc2.passed} ({time.perf_counter() - t0:.2f}s)"
        )
        if not res_uc2.passed:
            raise RuntimeError("UC-02 Silver conservation gate FAILED.")

    if step in ("gold", "all-data"):
        t0 = time.perf_counter()
        res_uc3 = container.analyze_gold().execute()
        scores = res_uc3.metric_scores
        print(
            f"[UC-03] rows={res_uc3.row_count} anomaly_candidates={res_uc3.total_candidates} "
            f"correlations={len(res_uc3.cross_correlations)} ({time.perf_counter() - t0:.2f}s)"
        )

    if step in ("openmetrics", "all-data"):
        t0 = time.perf_counter()
        res_uc4 = container.export_openmetrics().execute(scores=scores)
        print(
            f"[UC-04] raw_emitted={res_uc4.raw_ledger.kept_count} "
            f"raw_omitted_nan={res_uc4.raw_ledger.omitted_count} "
            f"diff={res_uc4.raw_ledger.diff} derived={res_uc4.derived_samples_emitted} "
            f"passed={res_uc4.passed} ({time.perf_counter() - t0:.2f}s)"
        )
        if not res_uc4.passed:
            raise RuntimeError("UC-04 OpenMetrics conservation gate FAILED.")

    return scores


def _run_prometheus_step(
    container: PipelineContainer,
    step: str,
    *,
    internal_prom_url: str,
) -> None:
    """Execute Dockerized ``promtool`` validation, TSDB backfill, or UC-05 reconciliation.

    Args:
        container: Wired ``PipelineContainer``.
        step: One of ``check-rules``, ``backfill``, ``backfill-rules``, or ``reconcile``.
        internal_prom_url: Container-network Prometheus URL used by ``backfill-rules``.
    """
    t0 = time.perf_counter()
    if step == "check-rules":
        container.promtool.check_config()
        container.promtool.check_rules()
        container.promtool.test_rules()
        print(
            f"[promtool] config + rules + promtool test rules PASSED "
            f"({time.perf_counter() - t0:.2f}s)"
        )
        return

    if step == "backfill":
        summary = container.promtool.backfill_openmetrics(
            container.paths.openmetrics_dir,
            container.paths.tsdb_dir,
        )
        print(
            f"[backfill] files={list(summary.files_loaded)} removed={summary.removed_entries} "
            f"blocks={summary.block_dirs_created} ({time.perf_counter() - t0:.2f}s)"
        )
        return

    if step == "backfill-rules":
        rows = container.silver.read_validated_rows()
        if not rows:
            raise RuntimeError("Silver parquet is empty; run --step silver before backfill-rules.")
        container.promtool.backfill_recording_rules(
            container.paths.tsdb_dir,
            start_ts_sec=rows[0].timestamp_utc_sec,
            end_ts_sec=rows[-1].timestamp_utc_sec,
            prometheus_url=internal_prom_url,
        )
        print(
            f"[backfill-rules] materialized recording rules for "
            f"{rows[0].timestamp_utc_sec}..{rows[-1].timestamp_utc_sec} "
            f"({time.perf_counter() - t0:.2f}s)"
        )
        return

    res_uc5 = container.reconcile_prometheus().execute()
    print(
        f"[UC-05] metrics={len(res_uc5.results)} passed={res_uc5.passed} "
        f"({time.perf_counter() - t0:.2f}s)"
    )
    if not res_uc5.passed:
        sys.exit(1)


def main(argv: list[str] | None = None) -> None:
    """CLI entrypoint for executing Clean Architecture data-pipeline steps.

    Args:
        argv: Optional CLI argument list for testability.
    """
    parser = argparse.ArgumentParser(
        description="DV Prometheus Telemetry Clean Architecture Data Pipeline"
    )
    parser.add_argument(
        "--step",
        choices=(
            "download",
            "ingest",
            "silver",
            "gold",
            "openmetrics",
            "check-rules",
            "backfill",
            "backfill-rules",
            "reconcile",
            "audit-grafana",
            "manifest",
            "all-data",
        ),
        default="all-data",
    )
    parser.add_argument("--repo-root", type=Path, default=_default_repo_root())
    parser.add_argument("--prometheus-url", type=str, default="http://localhost:9090")
    parser.add_argument("--grafana-url", type=str, default="http://localhost:3000")
    parser.add_argument(
        "--internal-prometheus-url",
        type=str,
        default="http://prometheus:9090",
    )
    args = parser.parse_args(argv)

    paths = PipelinePaths.from_repo_root(args.repo_root)
    container = PipelineContainer(paths, prometheus_url=args.prometheus_url)

    if args.step == "audit-grafana":
        t0 = time.perf_counter()
        res_g = run_live_grafana_audit(args.grafana_url, container.contract, paths.audit_dir)
        print(
            f"[audit-grafana] dashboards={len(res_g.dashboards_checked)} "
            f"queries={len(res_g.queries)} passed={res_g.passed} ({time.perf_counter() - t0:.2f}s)"
        )
        if not res_g.passed:
            sys.exit(1)
        return

    if args.step == "manifest":
        t0 = time.perf_counter()
        out = write_dataset_manifest(paths.repo_root, container.contract)
        print(f"[manifest] wrote {out} ({time.perf_counter() - t0:.2f}s)")
        return

    if args.step in ("check-rules", "backfill", "backfill-rules", "reconcile"):
        _run_prometheus_step(
            container,
            args.step,
            internal_prom_url=args.internal_prometheus_url,
        )
        return

    _run_data_stages(container, args.step)


if __name__ == "__main__":
    main()
