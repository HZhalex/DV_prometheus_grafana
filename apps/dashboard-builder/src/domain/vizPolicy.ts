/**
 * Visualization Policy & Static Dashboard Contract Auditor (Pure Domain).
 * Enforces Munzner/Cleveland-McGill/Tufte rules and ADR-002..006 invariants.
 */

import type { TelemetryContracts } from "./contracts.js";
import { PROMETHEUS_DATASOURCE_UID } from "./contracts.js";

/** Okabe-Ito colorblind-safe semantic palette for observability panels. */
export const SEMANTIC_PALETTE = {
  primaryBlue: "#0072B2",
  skyBlue: "#56B4E9",
  healthyTeal: "#009E73",
  warningAmber: "#E69F00",
  criticalVermilion: "#D55E00",
  accentMagenta: "#CC79A7",
  neutralSlate: "#6C757D",
} as const;

export const FORBIDDEN_PANEL_TYPES: ReadonlySet<string> = new Set([
  "piechart",
  "grafana-piechart-panel",
]);

export const FORBIDDEN_PROMQL_RATE_RE = /\b(?:i?rate|increase)\s*\(\s*prod_/;

export const FORBIDDEN_GROUND_TRUTH_PHRASES: readonly string[] = [
  "confirmed incident",
  "sự cố xác nhận",
  "sự cố đã xác nhận",
  "ground truth incident",
];

export interface DashboardAuditResult {
  readonly uid: string;
  readonly panelCount: number;
  readonly queryCount: number;
  readonly violations: readonly string[];
  readonly passed: boolean;
}

interface LooseTarget {
  readonly expr?: unknown;
  readonly datasource?: { readonly uid?: unknown };
}

interface LoosePanel {
  readonly type?: unknown;
  readonly title?: unknown;
  readonly description?: unknown;
  readonly datasource?: { readonly uid?: unknown };
  readonly targets?: readonly LooseTarget[];
  readonly panels?: readonly LoosePanel[];
  readonly fieldConfig?: {
    readonly defaults?: {
      readonly custom?: {
        readonly spanNulls?: unknown;
      };
    };
  };
  readonly options?: {
    readonly content?: unknown;
  };
}

interface LooseDashboard {
  readonly uid?: unknown;
  readonly title?: unknown;
  readonly description?: unknown;
  readonly schemaVersion?: unknown;
  readonly graphTooltip?: unknown;
  readonly time?: { readonly from?: unknown; readonly to?: unknown };
  readonly templating?: { readonly list?: readonly { readonly name?: unknown }[] };
  readonly panels?: readonly LoosePanel[];
}

function collectLeafPanels(panels: readonly LoosePanel[]): LoosePanel[] {
  const result: LoosePanel[] = [];
  for (const panel of panels) {
    if (panel.type === "row") {
      if (Array.isArray(panel.panels)) {
        result.push(...collectLeafPanels(panel.panels));
      }
      continue;
    }
    result.push(panel);
  }
  return result;
}

function checkTextHonesty(label: string, text: string, violations: string[]): void {
  const lowered = text.toLowerCase();
  for (const forbidden of FORBIDDEN_GROUND_TRUTH_PHRASES) {
    if (lowered.includes(forbidden)) {
      violations.push(`ADR-005 violation in ${label}: forbidden phrase "${forbidden}"`);
    }
  }
}

export function auditCompiledDashboard(
  doc: unknown,
  contracts: TelemetryContracts,
): DashboardAuditResult {
  const dash = doc as LooseDashboard;
  const violations: string[] = [];
  const uid = typeof dash.uid === "string" ? dash.uid : "";

  if (!uid) {
    violations.push("Dashboard missing non-empty uid.");
  }
  if (typeof dash.title !== "string" || dash.title.trim().length === 0) {
    violations.push("Dashboard missing non-empty title.");
  }
  if (typeof dash.schemaVersion !== "number" || dash.schemaVersion < 39) {
    violations.push(`Expected Grafana schemaVersion >= 39, got ${String(dash.schemaVersion)}`);
  }
  if (dash.graphTooltip !== 1) {
    violations.push(`Expected Shared Crosshair (graphTooltip=1), got ${String(dash.graphTooltip)}`);
  }

  const expectedFrom = contracts.registry.dataset.expected_actual_start_utc;
  const expectedTo = contracts.registry.dataset.expected_actual_end_utc;
  if (dash.time?.from !== expectedFrom || dash.time?.to !== expectedTo) {
    violations.push(
      `Dashboard default time range mismatch: expected ${expectedFrom}..${expectedTo}, ` +
        `got ${String(dash.time?.from)}..${String(dash.time?.to)}`,
    );
  }

  const varNames = new Set((dash.templating?.list ?? []).map((v) => String(v.name ?? "")));
  if (!varNames.has("source_mode")) {
    violations.push("ADR-002 violation: dashboard missing required $source_mode template variable.");
  }

  checkTextHonesty("dashboard.title", String(dash.title ?? ""), violations);
  checkTextHonesty("dashboard.description", String(dash.description ?? ""), violations);

  const leafPanels = collectLeafPanels(dash.panels ?? []);
  let queryCount = 0;

  for (const panel of leafPanels) {
    const panelType = String(panel.type ?? "");
    const panelTitle = String(panel.title ?? "<untitled>");

    if (FORBIDDEN_PANEL_TYPES.has(panelType)) {
      violations.push(`ADR-006 violation: forbidden panel type "${panelType}" in "${panelTitle}"`);
    }

    checkTextHonesty(`panel[${panelTitle}].title`, panelTitle, violations);
    checkTextHonesty(`panel[${panelTitle}].description`, String(panel.description ?? ""), violations);
    if (typeof panel.options?.content === "string") {
      checkTextHonesty(`panel[${panelTitle}].content`, panel.options.content, violations);
    }

    const targets = panel.targets ?? [];
    let targets5xxSeries = false;

    for (const target of targets) {
      if (typeof target.expr !== "string") {
        continue;
      }
      queryCount += 1;
      const expr = target.expr;

      const rateMatch = FORBIDDEN_PROMQL_RATE_RE.exec(expr);
      if (rateMatch) {
        violations.push(
          `ADR-004 violation in "${panelTitle}": forbidden "${rateMatch[0]}" in PromQL "${expr}"`,
        );
      }

      if (
        expr.includes("prod_django_http_5xx_responses_per_second") ||
        expr.includes("prod_django_http_5xx_ratio:percent")
      ) {
        targets5xxSeries = true;
      }

      const dsUid = target.datasource?.uid ?? panel.datasource?.uid;
      if (dsUid !== PROMETHEUS_DATASOURCE_UID) {
        violations.push(
          `Panel "${panelTitle}" must use datasource uid "${PROMETHEUS_DATASOURCE_UID}", got "${String(dsUid)}"`,
        );
      }
    }

    if (targets5xxSeries && panelType === "timeseries") {
      const spanNulls = panel.fieldConfig?.defaults?.custom?.spanNulls;
      if (spanNulls !== false) {
        violations.push(
          `ADR-003 violation in "${panelTitle}": 5xx timeseries must explicitly set spanNulls=false`,
        );
      }
    }
  }

  return {
    uid,
    panelCount: leafPanels.length,
    queryCount,
    violations,
    passed: violations.length === 0,
  };
}
