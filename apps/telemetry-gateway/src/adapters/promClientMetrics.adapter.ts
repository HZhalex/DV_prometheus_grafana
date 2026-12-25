/**
 * Adapter implementing MetricsRegistryPort using isolated prom-client Registry.
 * Strictly tags all exposed series with source_mode="live_replay" (ADR-002)
 * and omits missing/NaN raw gauge samples while setting prod_telemetry_missing_flag=1 (ADR-003).
 */

import { Gauge, Registry } from "prom-client";
import type { MetricsRegistryPort } from "../domain/ports";
import { extractNonNullSamples } from "../domain/replayEngine";
import type {
  FrameExtractionResult,
  ReplayMetricSpec,
  TelemetryFrame,
} from "../domain/telemetry.types";
import { LIVE_REPLAY_SOURCE_MODE } from "../domain/telemetry.types";

export class PromClientMetricsAdapter implements MetricsRegistryPort {
  private readonly registry: Registry;
  private readonly rawGauges = new Map<string, Gauge<string>>();
  private readonly missingFlagGauge: Gauge<string>;
  private readonly cursorGauge: Gauge<string>;
  private readonly totalFramesGauge: Gauge<string>;

  constructor() {
    this.registry = new Registry();

    this.missingFlagGauge = new Gauge({
      name: "prod_telemetry_missing_flag",
      help: "Binary indicator (1 = missing in raw export, 0 = observed) preserving NaN provenance",
      labelNames: ["tier", "subsystem", "signal", "source_column", "source_mode"],
      registers: [this.registry],
    });

    this.cursorGauge = new Gauge({
      name: "gateway_replay_cursor_index",
      help: "Current 0-based Silver frame cursor index emitted by telemetry-gateway",
      labelNames: ["source_mode"],
      registers: [this.registry],
    });

    this.totalFramesGauge = new Gauge({
      name: "gateway_replay_total_frames",
      help: "Total Silver telemetry frames loaded by telemetry-gateway",
      labelNames: ["source_mode"],
      registers: [this.registry],
    });
  }

  private getOrCreateRawGauge(spec: ReplayMetricSpec): Gauge<string> {
    const existing = this.rawGauges.get(spec.prometheusName);
    if (existing) {
      return existing;
    }
    const created = new Gauge({
      name: spec.prometheusName,
      help: spec.help,
      labelNames: ["tier", "subsystem", "signal", "source_mode"],
      registers: [this.registry],
    });
    this.rawGauges.set(spec.prometheusName, created);
    return created;
  }

  public publishFrame(
    frame: TelemetryFrame,
    specs: readonly ReplayMetricSpec[],
    cursorIndex: number,
    totalFrames: number,
  ): FrameExtractionResult {
    // Ensure gauges exist and clear prior frame values so missing metrics emit NO sample.
    for (const spec of specs) {
      this.getOrCreateRawGauge(spec).reset();
    }
    this.missingFlagGauge.reset();

    const extraction = extractNonNullSamples(frame, specs);
    const emittedCols = new Set(extraction.emitted.map((s) => s.spec.sourceColumn));

    for (const sample of extraction.emitted) {
      const gauge = this.getOrCreateRawGauge(sample.spec);
      gauge.set(
        {
          tier: sample.spec.labels.tier,
          subsystem: sample.spec.labels.subsystem,
          signal: sample.spec.labels.signal,
          source_mode: sample.sourceMode,
        },
        sample.value,
      );
    }

    for (const spec of specs) {
      this.missingFlagGauge.set(
        {
          tier: spec.labels.tier,
          subsystem: spec.labels.subsystem,
          signal: spec.labels.signal,
          source_column: spec.sourceColumn,
          source_mode: LIVE_REPLAY_SOURCE_MODE,
        },
        emittedCols.has(spec.sourceColumn) ? 0 : 1,
      );
    }

    this.cursorGauge.set({ source_mode: LIVE_REPLAY_SOURCE_MODE }, cursorIndex);
    this.totalFramesGauge.set({ source_mode: LIVE_REPLAY_SOURCE_MODE }, totalFrames);
    return extraction;
  }

  public async renderPrometheusText(): Promise<string> {
    return this.registry.metrics();
  }

  public getContentType(): string {
    return this.registry.contentType;
  }
}
