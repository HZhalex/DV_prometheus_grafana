/**
 * NestJS Clean Architecture Composition Root (Infrastructure Layer).
 * Wires shared YAML contracts, Silver Parquet source, prom-client registry,
 * health/audit adapters, and background replay ticker lifecycle.
 */

import { Inject, Module, OnModuleDestroy, OnModuleInit } from "@nestjs/common";
import { resolve } from "node:path";
import { AuditController } from "../adapters/controllers/audit.controller";
import { MetricsController } from "../adapters/controllers/metrics.controller";
import { ReplayController } from "../adapters/controllers/replay.controller";
import { FilesystemAuditAdapter } from "../adapters/filesystemAudit.adapter";
import { HttpHealthProbeAdapter } from "../adapters/httpHealthProbe.adapter";
import { PromClientMetricsAdapter } from "../adapters/promClientMetrics.adapter";
import { SilverParquetSourceAdapter } from "../adapters/silverParquetSource.adapter";
import { ObservabilityAuditUseCase } from "../application/observabilityAudit.usecase";
import { ReplayTelemetryUseCase } from "../application/replay.usecase";
import type {
  AuditDirectoryPort,
  HealthProbePort,
  MetricsRegistryPort,
  TelemetryFrameSourcePort,
} from "../domain/ports";
import {
  AUDIT_DIRECTORY_PORT,
  HEALTH_PROBE_PORT,
  METRICS_REGISTRY_PORT,
  TELEMETRY_FRAME_SOURCE,
} from "../domain/ports";

function defaultRepoRoot(): string {
  return resolve(__dirname, "../../../..");
}

@Module({
  controllers: [MetricsController, ReplayController, AuditController],
  providers: [
    {
      provide: TELEMETRY_FRAME_SOURCE,
      useFactory: (): TelemetryFrameSourcePort => {
        const root = defaultRepoRoot();
        const contractsDir = process.env["CONTRACTS_DIR"] ?? resolve(root, "packages/telemetry-contracts");
        const silverDir = process.env["SILVER_DIR"] ?? resolve(root, "data/silver");
        return new SilverParquetSourceAdapter(contractsDir, silverDir);
      },
    },
    {
      provide: METRICS_REGISTRY_PORT,
      useClass: PromClientMetricsAdapter,
    },
    {
      provide: HEALTH_PROBE_PORT,
      useClass: HttpHealthProbeAdapter,
    },
    {
      provide: AUDIT_DIRECTORY_PORT,
      useFactory: (): AuditDirectoryPort => {
        const root = defaultRepoRoot();
        const auditDir = process.env["AUDIT_DIR"] ?? resolve(root, "outputs/audit_logs");
        return new FilesystemAuditAdapter(auditDir);
      },
    },
    {
      provide: ReplayTelemetryUseCase,
      inject: [TELEMETRY_FRAME_SOURCE, METRICS_REGISTRY_PORT],
      useFactory: (
        source: TelemetryFrameSourcePort,
        metrics: MetricsRegistryPort,
      ): ReplayTelemetryUseCase => {
        const speed = Number(process.env["REPLAY_SPEED_MULTIPLIER"] ?? 60);
        return new ReplayTelemetryUseCase(source, metrics, Number.isFinite(speed) ? speed : 60);
      },
    },
    {
      provide: ObservabilityAuditUseCase,
      inject: [HEALTH_PROBE_PORT, AUDIT_DIRECTORY_PORT],
      useFactory: (
        health: HealthProbePort,
        audit: AuditDirectoryPort,
      ): ObservabilityAuditUseCase => {
        const promUrl = process.env["PROMETHEUS_URL"] ?? "http://localhost:9090";
        const grafanaUrl = process.env["GRAFANA_URL"] ?? "http://localhost:3000";
        return new ObservabilityAuditUseCase(health, audit, promUrl, grafanaUrl);
      },
    },
  ],
})
export class AppModule implements OnModuleInit, OnModuleDestroy {
  private timer: NodeJS.Timeout | null = null;

  constructor(
    @Inject(ReplayTelemetryUseCase)
    private readonly replayUseCase: ReplayTelemetryUseCase,
  ) {}

  public async onModuleInit(): Promise<void> {
    await this.replayUseCase.initialize();
    if (process.env["REPLAY_AUTO_START"] === "false") {
      return;
    }
    const intervalMs = this.replayUseCase.getTickIntervalMs();
    this.timer = setInterval(() => {
      this.replayUseCase.tickIfRunning();
    }, intervalMs);
    this.timer.unref();
  }

  public onModuleDestroy(): void {
    if (this.timer) {
      clearInterval(this.timer);
      this.timer = null;
    }
  }
}
