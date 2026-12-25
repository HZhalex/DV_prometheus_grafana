/**
 * Adapter writing compiled Grafana Dashboard JSON files deterministically.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

export interface CompiledDashboardArtifact {
  readonly filename: string;
  readonly uid: string;
  readonly dashboard: unknown;
}

export function writeDashboardArtifacts(
  outputDir: string,
  artifacts: readonly CompiledDashboardArtifact[],
): string[] {
  mkdirSync(outputDir, { recursive: true });
  const writtenPaths: string[] = [];
  for (const artifact of artifacts) {
    const outPath = join(outputDir, artifact.filename);
    const json = `${JSON.stringify(artifact.dashboard, null, 2)}\n`;
    writeFileSync(outPath, json, "utf-8");
    writtenPaths.push(outPath);
  }
  return writtenPaths;
}
