/**
 * Application Use Case: Observability Stack Health & Audit Log Inspection.
 */

import type { AuditDirectoryPort, HealthProbePort } from "../domain/ports";
import type { AuditInventory, GatewayHealthSnapshot } from "../domain/telemetry.types";
import { LIVE_REPLAY_SOURCE_MODE } from "../domain/telemetry.types";

export class ObservabilityAuditUseCase {
  constructor(
    private readonly healthProbe: HealthProbePort,
    private readonly auditDir: AuditDirectoryPort,
    private readonly prometheusUrl: string,
    private readonly grafanaUrl: string,
  ) {}

  public async checkHealth(framesLoaded: number): Promise<GatewayHealthSnapshot> {
    const [prometheusReady, grafanaHealthy] = await Promise.all([
      this.healthProbe.checkHttpReady(`${this.prometheusUrl.replace(/\/$/, "")}/-/ready`),
      this.healthProbe.checkHttpReady(`${this.grafanaUrl.replace(/\/$/, "")}/api/health`),
    ]);

    return {
      status: prometheusReady && grafanaHealthy ? "ok" : "degraded",
      service: "telemetry-gateway",
      sourceMode: LIVE_REPLAY_SOURCE_MODE,
      framesLoaded,
      dependencies: {
        prometheusReady,
        grafanaHealthy,
      },
    };
  }

  public getAuditInventory(): AuditInventory {
    const reports = this.auditDir.listAuditFiles();
    const uc05 = this.auditDir.readAuditFile("06_prometheus_reconciliation.md");
    let uc05Passed: boolean | null = null;
    if (uc05 !== null) {
      if (uc05.includes("`PASS`")) {
        uc05Passed = true;
      } else if (uc05.includes("`FAIL`")) {
        uc05Passed = false;
      }
    }
    return {
      reports,
      uc05ReconciliationPassed: uc05Passed,
    };
  }

  public readAuditReport(filename: string): string | null {
    return this.auditDir.readAuditFile(filename);
  }
}
