/**
 * CLI Entrypoint compiling all 4 typed Grafana dashboards into provisioning JSON.
 */

import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { writeDashboardArtifacts } from "../adapters/dashboardJsonWriter.js";
import { loadTelemetryContracts } from "../adapters/yamlContractLoader.js";
import { buildAllDashboards } from "../application/buildAllDashboards.js";

function resolveRepoRoot(): string {
  const thisDir = dirname(fileURLToPath(import.meta.url));
  return resolve(thisDir, "../../../..");
}

function main(): void {
  const repoRoot = resolveRepoRoot();
  const contractsDir = resolve(repoRoot, "packages/telemetry-contracts");
  const outputDir = resolve(repoRoot, "infra/grafana/provisioning/dashboards");

  const contracts = loadTelemetryContracts(contractsDir);
  const result = buildAllDashboards(contracts);

  for (const audit of result.audits) {
    const status = audit.passed ? "PASS" : "FAIL";
    console.log(
      `[dashboard-builder] ${audit.uid}: panels=${audit.panelCount} queries=${audit.queryCount} audit=${status}`,
    );
    for (const violation of audit.violations) {
      console.error(`  - VIOLATION: ${violation}`);
    }
  }

  if (!result.allPassed) {
    throw new Error("Dashboard audit gate FAILED; refusing to emit non-compliant JSON.");
  }

  const written = writeDashboardArtifacts(outputDir, result.artifacts);
  console.log(`[dashboard-builder] wrote ${written.length} dashboards -> ${outputDir}`);
}

main();
