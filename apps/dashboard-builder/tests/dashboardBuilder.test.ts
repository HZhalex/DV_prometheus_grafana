/**
 * Unit & Contract Tests for the 4 Grafana Dashboards-as-Code builders.
 */

import { createHash } from "node:crypto";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { loadTelemetryContracts } from "../src/adapters/yamlContractLoader.js";
import { buildAllDashboards } from "../src/application/buildAllDashboards.js";
import { auditCompiledDashboard } from "../src/domain/vizPolicy.js";

const THIS_DIR = dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = resolve(THIS_DIR, "../../..");
const CONTRACTS_DIR = resolve(REPO_ROOT, "packages/telemetry-contracts");

describe("Grafana Dashboard Builder (Foundation SDK v11.5)", () => {
  const contracts = loadTelemetryContracts(CONTRACTS_DIR);

  it("compiles all 4 dashboards passing ADR-002..006 audits with zero violations", () => {
    const output = buildAllDashboards(contracts);

    expect(output.artifacts).toHaveLength(4);
    expect(output.allPassed).toBe(true);

    const expectedUids = [
      "dv-01-executive-overview",
      "dv-02-app-celery-deepdive",
      "dv-03-infra-saturation",
      "dv-04-data-quality-anomaly",
    ];
    expect(output.artifacts.map((a) => a.uid)).toEqual(expectedUids);

    for (const audit of output.audits) {
      expect(audit.violations, `Violations on ${audit.uid}`).toEqual([]);
      expect(audit.panelCount).toBeGreaterThanOrEqual(6);
      expect(audit.queryCount).toBeGreaterThanOrEqual(6);
    }
  });

  it("produces byte-identical deterministic JSON across repeated builds", () => {
    const run1 = buildAllDashboards(contracts);
    const run2 = buildAllDashboards(contracts);

    for (let i = 0; i < run1.artifacts.length; i += 1) {
      const h1 = createHash("sha256").update(JSON.stringify(run1.artifacts[i]?.dashboard)).digest("hex");
      const h2 = createHash("sha256").update(JSON.stringify(run2.artifacts[i]?.dashboard)).digest("hex");
      expect(h1).toBe(h2);
    }
  });

  it("auditCompiledDashboard catches ADR-003, ADR-004, ADR-005, and ADR-006 violations", () => {
    const badDashboard = {
      uid: "bad-dash",
      title: "Confirmed Incident Overview",
      schemaVersion: 39,
      graphTooltip: 0,
      time: { from: "now-6h", to: "now" },
      templating: { list: [] },
      panels: [
        {
          type: "piechart",
          title: "Bad Pie",
          datasource: { uid: "prometheus-main" },
          targets: [],
        },
        {
          type: "timeseries",
          title: "Bad 5xx Query",
          datasource: { uid: "prometheus-main" },
          fieldConfig: { defaults: { custom: { spanNulls: true } } },
          targets: [
            {
              expr: "rate(prod_django_http_5xx_responses_per_second[5m])",
              datasource: { uid: "prometheus-main" },
            },
          ],
        },
      ],
    };

    const result = auditCompiledDashboard(badDashboard, contracts);
    expect(result.passed).toBe(false);
    const joined = result.violations.join("\n");
    expect(joined).toContain("Shared Crosshair");
    expect(joined).toContain("ADR-002");
    expect(joined).toContain("ADR-003");
    expect(joined).toContain("ADR-004");
    expect(joined).toContain("ADR-005");
    expect(joined).toContain("ADR-006");
  });
});
