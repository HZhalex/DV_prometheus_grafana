/**
 * Application Use Case: Manage Live Replay Stream and Prometheus Exposition.
 * Depends strictly on src/domain/ (zero NestJS or prom-client imports).
 */

import type { MetricsRegistryPort, TelemetryFrameSourcePort } from "../domain/ports";
import { ReplayEngine } from "../domain/replayEngine";
import type { ReplayMetricSpec, ReplayStatus, TelemetryFrame } from "../domain/telemetry.types";

export class ReplayTelemetryUseCase {
  private readonly engine: ReplayEngine;
  private frames: readonly TelemetryFrame[] = [];
  private specs: readonly ReplayMetricSpec[] = [];
  private initialized = false;

  constructor(
    private readonly frameSource: TelemetryFrameSourcePort,
    private readonly metricsRegistry: MetricsRegistryPort,
    initialSpeedMultiplier = 60,
  ) {
    this.engine = new ReplayEngine(initialSpeedMultiplier);
  }

  public async initialize(): Promise<void> {
    if (this.initialized) {
      return;
    }
    this.specs = this.frameSource.getMetricSpecs();
    this.frames = await this.frameSource.loadFrames();
    this.initialized = true;
    this.advanceOnce();
  }

  public advanceOnce(): ReplayStatus {
    const frame = this.engine.advance(this.frames);
    if (frame) {
      const result = this.metricsRegistry.publishFrame(
        frame,
        this.specs,
        frame.index,
        this.frames.length,
      );
      this.engine.recordPublishCounts(result.emitted.length, result.omittedColumns.length);
    }
    return this.getStatus();
  }

  public tickIfRunning(): void {
    if (this.engine.isRunning() && this.frames.length > 0) {
      this.advanceOnce();
    }
  }

  public getStatus(): ReplayStatus {
    return this.engine.getStatus(this.frames);
  }

  public getFrameCount(): number {
    return this.frames.length;
  }

  public getTickIntervalMs(): number {
    return this.engine.getTickIntervalMs();
  }

  public pause(): ReplayStatus {
    this.engine.pause();
    return this.getStatus();
  }

  public resume(): ReplayStatus {
    this.engine.resume();
    return this.getStatus();
  }

  public reset(): ReplayStatus {
    this.engine.reset();
    return this.advanceOnce();
  }

  public setSpeed(multiplier: number): ReplayStatus {
    this.engine.setSpeedMultiplier(multiplier);
    return this.getStatus();
  }

  public async renderMetrics(): Promise<{ contentType: string; body: string }> {
    const body = await this.metricsRegistry.renderPrometheusText();
    return {
      contentType: this.metricsRegistry.getContentType(),
      body,
    };
  }
}
