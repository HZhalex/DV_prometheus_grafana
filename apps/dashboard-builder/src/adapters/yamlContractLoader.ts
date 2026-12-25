/**
 * Adapter loading shared YAML contracts from packages/telemetry-contracts/.
 */

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { parse } from "yaml";
import type {
  AnomalyRulesContract,
  LabelsViContract,
  MetricsRegistryContract,
  TelemetryContracts,
} from "../domain/contracts.js";

function readYamlFile<T>(filePath: string): T {
  const raw = readFileSync(filePath, "utf-8");
  return parse(raw) as T;
}

export function loadTelemetryContracts(contractsDir: string): TelemetryContracts {
  const registry = readYamlFile<MetricsRegistryContract>(
    join(contractsDir, "metrics_registry.yaml"),
  );
  const anomalyRules = readYamlFile<AnomalyRulesContract>(
    join(contractsDir, "anomaly_rules.yaml"),
  );
  const labelsVi = readYamlFile<LabelsViContract>(join(contractsDir, "labels_vi.yaml"));
  return { registry, anomalyRules, labelsVi };
}
