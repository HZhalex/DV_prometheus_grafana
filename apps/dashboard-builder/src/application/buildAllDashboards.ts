/**
 * Application orchestrator compiling and auditing all 4 Grafana Dashboards.
 */

import type { TelemetryContracts } from "../domain/contracts.js";
import type { DashboardAuditResult } from "../domain/vizPolicy.js";
import { auditCompiledDashboard } from "../domain/vizPolicy.js";
import type { CompiledDashboardArtifact } from "../adapters/dashboardJsonWriter.js";
import { buildAppCeleryDeepDive } from "./dashboards/buildAppCeleryDeepDive.js";
import { buildDataQualityAnomaly } from "./dashboards/buildDataQualityAnomaly.js";
import { buildExecutiveOverview } from "./dashboards/buildExecutiveOverview.js";
import { buildInfraSaturation } from "./dashboards/buildInfraSaturation.js";

export interface BuildDashboardsOutput {
  readonly artifacts: readonly CompiledDashboardArtifact[];
  readonly audits: readonly DashboardAuditResult[];
  readonly allPassed: boolean;
}

export function buildAllDashboards(contracts: TelemetryContracts): BuildDashboardsOutput {
  const specs: readonly { filename: string; build: () => unknown }[] = [
    {
      filename: "01_executive_overview.json",
      build: () => buildExecutiveOverview(contracts),
    },
    {
      filename: "02_app_celery_deepdive.json",
      build: () => buildAppCeleryDeepDive(contracts),
    },
    {
      filename: "03_infra_saturation.json",
      build: () => buildInfraSaturation(contracts),
    },
    {
      filename: "04_data_quality_anomaly.json",
      build: () => buildDataQualityAnomaly(contracts),
    },
  ];

  const artifacts: CompiledDashboardArtifact[] = [];
  const audits: DashboardAuditResult[] = [];

  for (const spec of specs) {
    const built = spec.build();
    const audit = auditCompiledDashboard(built, contracts);
    audits.push(audit);
    artifacts.push({
      filename: spec.filename,
      uid: audit.uid,
      dashboard: built,
    });
  }

  return {
    artifacts,
    audits,
    allPassed: audits.every((a) => a.passed),
  };
}
