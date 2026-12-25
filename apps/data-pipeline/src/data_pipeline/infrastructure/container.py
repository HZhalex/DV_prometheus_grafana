"""Clean Architecture Composition Root wiring contracts, adapters, and use cases."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from data_pipeline.adapters.bronze_parquet_adapter import BronzeParquetAdapter
from data_pipeline.adapters.filesystem_audit_adapter import FilesystemAuditAdapter
from data_pipeline.adapters.parquet_repositories import (
    ParquetGoldRepository,
    ParquetSilverRepository,
)
from data_pipeline.adapters.prometheus_http_adapter import PrometheusHttpAdapter
from data_pipeline.adapters.promtool_docker_adapter import PromtoolDockerAdapter
from data_pipeline.application.analyze_gold import AnalyzeGoldUseCase
from data_pipeline.application.export_openmetrics import ExportOpenMetricsUseCase
from data_pipeline.application.ingest_verify import IngestVerifyUseCase
from data_pipeline.application.reconcile_prometheus import ReconcilePrometheusUseCase
from data_pipeline.application.validate_silver import ValidateSilverUseCase
from data_pipeline.domain.entities import AnomalyRuleConfig, TelemetryContract
from data_pipeline.infrastructure.contract_loader import (
    load_anomaly_rules,
    load_telemetry_contract,
)


@dataclass(frozen=True)
class PipelinePaths:
    """Resolved workspace directories for the Medallion data pipeline.

    Attributes:
        repo_root: Monorepo root directory.
        contracts_dir: Shared ``packages/telemetry-contracts`` directory.
        bronze_dir: Immutable Bronze directory.
        silver_dir: Validated Silver directory.
        quarantine_dir: Out-of-bounds Quarantine directory.
        gold_dir: Gold analytical + OpenMetrics directory.
        audit_dir: Markdown audit logs output directory.
    """

    repo_root: Path
    contracts_dir: Path
    bronze_dir: Path
    silver_dir: Path
    quarantine_dir: Path
    gold_dir: Path
    audit_dir: Path

    @property
    def openmetrics_dir(self) -> Path:
        """Return OpenMetrics output directory under Gold."""
        return self.gold_dir / "openmetrics"

    @property
    def prometheus_dir(self) -> Path:
        """Return Prometheus configuration & rules directory."""
        return self.repo_root / "infra" / "prometheus"

    @property
    def tsdb_dir(self) -> Path:
        """Return Prometheus TSDB data directory mounted into the container."""
        return self.prometheus_dir / "tsdb_data"

    @classmethod
    def from_repo_root(cls, repo_root: Path) -> PipelinePaths:
        """Build default workspace paths relative to ``repo_root``.

        Args:
            repo_root: Root directory of ``DV_prometheus_grafana``.

        Returns:
            Populated ``PipelinePaths`` instance.
        """
        return cls(
            repo_root=repo_root,
            contracts_dir=repo_root / "packages" / "telemetry-contracts",
            bronze_dir=repo_root / "data" / "bronze",
            silver_dir=repo_root / "data" / "silver",
            quarantine_dir=repo_root / "data" / "quarantine",
            gold_dir=repo_root / "data" / "gold",
            audit_dir=repo_root / "outputs" / "audit_logs",
        )


class PipelineContainer:
    """Dependency Injection container constructing all Clean Architecture use cases."""

    def __init__(
        self,
        paths: PipelinePaths,
        *,
        prometheus_url: str = "http://localhost:9090",
    ) -> None:
        """Load validated contracts and instantiate all concrete adapters.

        Args:
            paths: Resolved ``PipelinePaths`` configuration.
            prometheus_url: Live Prometheus HTTP API base URL for UC-05 reconciliation.
        """
        self.paths = paths
        self.contract: TelemetryContract = load_telemetry_contract(paths.contracts_dir)
        self.rules: AnomalyRuleConfig = load_anomaly_rules(paths.contracts_dir)
        metric_cols = tuple(m.source_column for m in self.contract.raw_metrics)

        self.bronze = BronzeParquetAdapter(paths.bronze_dir, metric_cols)
        self.silver = ParquetSilverRepository(paths.silver_dir, paths.quarantine_dir, metric_cols)
        self.gold = ParquetGoldRepository(paths.gold_dir, metric_cols)
        self.audit = FilesystemAuditAdapter(paths.audit_dir)
        self.prometheus = PrometheusHttpAdapter(prometheus_url)
        self.promtool = PromtoolDockerAdapter(paths.prometheus_dir)

    def ingest_verify(self) -> IngestVerifyUseCase:
        """Build UC-01 ``IngestVerifyUseCase``.

        Returns:
            Wired ``IngestVerifyUseCase`` instance.
        """
        return IngestVerifyUseCase(self.bronze, self.audit, self.contract)

    def validate_silver(self) -> ValidateSilverUseCase:
        """Build UC-02 ``ValidateSilverUseCase``.

        Returns:
            Wired ``ValidateSilverUseCase`` instance.
        """
        return ValidateSilverUseCase(self.bronze, self.silver, self.audit, self.contract)

    def analyze_gold(self) -> AnalyzeGoldUseCase:
        """Build UC-03 ``AnalyzeGoldUseCase``.

        Returns:
            Wired ``AnalyzeGoldUseCase`` instance.
        """
        return AnalyzeGoldUseCase(self.silver, self.gold, self.contract, self.rules)

    def export_openmetrics(self) -> ExportOpenMetricsUseCase:
        """Build UC-04 ``ExportOpenMetricsUseCase``.

        Returns:
            Wired ``ExportOpenMetricsUseCase`` instance.
        """
        return ExportOpenMetricsUseCase(self.silver, self.gold, self.contract)

    def reconcile_prometheus(self) -> ReconcilePrometheusUseCase:
        """Build UC-05 ``ReconcilePrometheusUseCase``.

        Returns:
            Wired ``ReconcilePrometheusUseCase`` instance.
        """
        return ReconcilePrometheusUseCase(
            self.silver, self.prometheus, self.audit, self.contract, self.rules
        )
