/**
 * Shared Grafana Foundation SDK v11.5 Panel & Dashboard Builders (Application Layer).
 * Encodes Tufte Data-Ink, Cleveland-McGill scale alignment, and ADR-002..006 guardrails.
 */

import * as common from "@grafana/grafana-foundation-sdk/common";
import * as dashboard from "@grafana/grafana-foundation-sdk/dashboard";
import * as prometheus from "@grafana/grafana-foundation-sdk/prometheus";
import * as stat from "@grafana/grafana-foundation-sdk/stat";
import * as statetimeline from "@grafana/grafana-foundation-sdk/statetimeline";
import * as text from "@grafana/grafana-foundation-sdk/text";
import * as timeseries from "@grafana/grafana-foundation-sdk/timeseries";
import type { DashboardMetaLabel, TelemetryContracts } from "../domain/contracts.js";
import { PROMETHEUS_DATASOURCE_REF } from "../domain/contracts.js";
import { SEMANTIC_PALETTE } from "../domain/vizPolicy.js";

export interface PromTargetSpec {
  readonly refId: string;
  readonly expr: string;
  readonly legendFormat: string;
  readonly color?: string;
}

export interface ThresholdPair {
  readonly warning: number;
  readonly critical: number;
}

export interface TimeSeriesPanelOptions {
  readonly id: number;
  readonly title: string;
  readonly description: string;
  readonly unit: string;
  readonly gridPos: dashboard.GridPos;
  readonly targets: readonly PromTargetSpec[];
  readonly min?: number;
  readonly max?: number;
  readonly decimals?: number;
  readonly thresholds?: ThresholdPair;
  readonly fillOpacity?: number;
}

export interface StatPanelOptions {
  readonly id: number;
  readonly title: string;
  readonly description: string;
  readonly expr: string;
  readonly unit: string;
  readonly calc: "mean" | "max" | "lastNotNull";
  readonly gridPos: dashboard.GridPos;
  readonly decimals?: number;
  readonly thresholds?: ThresholdPair;
  readonly fixedColor?: string;
}

export function promQuery(spec: PromTargetSpec): prometheus.DataqueryBuilder {
  return new prometheus.DataqueryBuilder()
    .datasource(PROMETHEUS_DATASOURCE_REF)
    .refId(spec.refId)
    .expr(spec.expr)
    .legendFormat(spec.legendFormat)
    .interval("1m")
    .range();
}

export function buildThresholdSteps(thresholds?: ThresholdPair): dashboard.ThresholdsConfigBuilder {
  const steps: dashboard.Threshold[] = [{ value: null, color: SEMANTIC_PALETTE.healthyTeal }];
  if (thresholds) {
    steps.push({ value: thresholds.warning, color: SEMANTIC_PALETTE.warningAmber });
    steps.push({ value: thresholds.critical, color: SEMANTIC_PALETTE.criticalVermilion });
  }
  return new dashboard.ThresholdsConfigBuilder()
    .mode(dashboard.ThresholdsMode.Absolute)
    .steps(steps);
}

export function createBaseDashboard(
  meta: DashboardMetaLabel,
  tags: string[],
  contracts: TelemetryContracts,
): dashboard.DashboardBuilder {
  const historical = contracts.registry.source_modes.historical_backfill;
  const replay = contracts.registry.source_modes.live_replay;

  const sourceModeVar = new dashboard.CustomVariableBuilder("source_mode")
    .label("Nguồn chuỗi thời gian (source_mode)")
    .description("Tách bạch tuyệt đối dữ liệu lịch sử 2026-05-31..06-08 và chế độ phát lại demo (ADR-002)")
    .values(`${historical},${replay}`)
    .options([
      { text: `${historical} (Dữ liệu lịch sử 8,75 ngày)`, value: historical, selected: true },
      { text: `${replay} (Demo phát lại trực tiếp)`, value: replay, selected: false },
    ])
    .current({ text: `${historical} (Dữ liệu lịch sử 8,75 ngày)`, value: historical, selected: true })
    .multi(false)
    .includeAll(false);

  const navLink = new dashboard.DashboardLinkBuilder("Điều hướng 4 Dashboard Telemetry")
    .type(dashboard.DashboardLinkType.Dashboards)
    .tags(["dv-telemetry"])
    .asDropdown(false)
    .includeVars(true)
    .keepTime(true);

  return new dashboard.DashboardBuilder(meta.title)
    .uid(meta.uid)
    .description(meta.description)
    .tags(["dv-telemetry", ...tags])
    .timezone("utc")
    .time({
      from: contracts.registry.dataset.expected_actual_start_utc,
      to: contracts.registry.dataset.expected_actual_end_utc,
    })
    .tooltip(dashboard.DashboardCursorSync.Crosshair)
    .readonly()
    .refresh("")
    .version(1)
    .withVariable(sourceModeVar)
    .link(navLink);
}

export function makeRow(id: number, title: string, y: number): dashboard.RowBuilder {
  return new dashboard.RowBuilder(title).id(id).collapsed(false).gridPos({ x: 0, y, w: 24, h: 1 });
}

export function makeNotePanel(
  id: number,
  title: string,
  markdownContent: string,
  gridPos: dashboard.GridPos,
): text.PanelBuilder {
  return new text.PanelBuilder()
    .id(id)
    .title(title)
    .transparent(true)
    .mode(text.TextMode.Markdown)
    .content(markdownContent)
    .gridPos(gridPos);
}

export function makeTimeSeriesPanel(opts: TimeSeriesPanelOptions): timeseries.PanelBuilder {
  const builder = new timeseries.PanelBuilder()
    .id(opts.id)
    .title(opts.title)
    .description(opts.description)
    .datasource(PROMETHEUS_DATASOURCE_REF)
    .interval("1m")
    .unit(opts.unit)
    .gridPos(opts.gridPos)
    .drawStyle(common.GraphDrawStyle.Line)
    .lineInterpolation(common.LineInterpolation.Linear)
    .lineWidth(2)
    .fillOpacity(opts.fillOpacity ?? 12)
    .gradientMode(common.GraphGradientMode.Opacity)
    .showPoints(common.VisibilityMode.Never)
    // CRITICAL (ADR-003): Never visually bridge missing/NaN gaps!
    .spanNulls(false)
    .legend(
      new common.VizLegendOptionsBuilder()
        .showLegend(true)
        .displayMode(common.LegendDisplayMode.Table)
        .placement(common.LegendPlacement.Bottom)
        .calcs(["mean", "max", "lastNotNull"]),
    )
    .tooltip(
      new common.VizTooltipOptionsBuilder()
        .mode(common.TooltipDisplayMode.Multi)
        .sort(common.SortOrder.Descending),
    );

  if (opts.min !== undefined) {
    builder.min(opts.min);
  }
  if (opts.max !== undefined) {
    builder.max(opts.max);
  }
  if (opts.decimals !== undefined) {
    builder.decimals(opts.decimals);
  }

  if (opts.thresholds) {
    builder
      .thresholds(buildThresholdSteps(opts.thresholds))
      .thresholdsStyle(
        new common.GraphThresholdsStyleConfigBuilder().mode(common.GraphThresholdsStyleMode.Dashed),
      );
  }

  for (const target of opts.targets) {
    builder.withTarget(promQuery(target));
    if (target.color) {
      builder.overrideByQuery(target.refId, [
        { id: "color", value: { mode: "fixed", fixedColor: target.color } },
      ]);
    }
  }

  return builder;
}

export function makeStatPanel(opts: StatPanelOptions): stat.PanelBuilder {
  const builder = new stat.PanelBuilder()
    .id(opts.id)
    .title(opts.title)
    .description(opts.description)
    .datasource(PROMETHEUS_DATASOURCE_REF)
    .interval("1m")
    .unit(opts.unit)
    .gridPos(opts.gridPos)
    .graphMode(common.BigValueGraphMode.Area)
    .colorMode(common.BigValueColorMode.Value)
    .reduceOptions(new common.ReduceDataOptionsBuilder().calcs([opts.calc]).values(false))
    .withTarget(
      promQuery({
        refId: "A",
        expr: opts.expr,
        legendFormat: opts.title,
      }),
    );

  if (opts.decimals !== undefined) {
    builder.decimals(opts.decimals);
  }
  if (opts.thresholds) {
    builder.thresholds(buildThresholdSteps(opts.thresholds));
  } else if (opts.fixedColor) {
    builder.colorScheme(
      new dashboard.FieldColorBuilder()
        .mode(dashboard.FieldColorModeId.Fixed)
        .fixedColor(opts.fixedColor),
    );
  }
  return builder;
}

export function makeBinaryTimelinePanel(opts: {
  readonly id: number;
  readonly title: string;
  readonly description: string;
  readonly expr: string;
  readonly legendFormat: string;
  readonly zeroLabel: string;
  readonly oneLabel: string;
  readonly zeroColor: string;
  readonly oneColor: string;
  readonly gridPos: dashboard.GridPos;
}): statetimeline.PanelBuilder {
  const mappings: dashboard.ValueMapping[] = [
    {
      type: dashboard.MappingType.ValueToText,
      options: {
        "0": { text: opts.zeroLabel, color: opts.zeroColor, index: 0 },
        "1": { text: opts.oneLabel, color: opts.oneColor, index: 1 },
      },
    },
  ];

  return new statetimeline.PanelBuilder()
    .id(opts.id)
    .title(opts.title)
    .description(opts.description)
    .datasource(PROMETHEUS_DATASOURCE_REF)
    .interval("1m")
    .gridPos(opts.gridPos)
    .mergeValues(true)
    .showValue(common.VisibilityMode.Auto)
    .rowHeight(0.85)
    .mappings(mappings)
    .legend(
      new common.VizLegendOptionsBuilder()
        .showLegend(true)
        .displayMode(common.LegendDisplayMode.List)
        .placement(common.LegendPlacement.Bottom)
        .calcs([]),
    )
    .tooltip(
      new common.VizTooltipOptionsBuilder()
        .mode(common.TooltipDisplayMode.Single)
        .sort(common.SortOrder.None),
    )
    .withTarget(
      promQuery({
        refId: "A",
        expr: opts.expr,
        legendFormat: opts.legendFormat,
      }),
    );
}
