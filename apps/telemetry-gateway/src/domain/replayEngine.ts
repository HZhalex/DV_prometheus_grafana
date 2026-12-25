/**
 * Pure Domain Replay Cursor & ADR-002/ADR-003 Sample Extraction Engine.
 */

import type {
  FrameExtractionResult,
  ReplayMetricSpec,
  ReplaySample,
  ReplayStatus,
  TelemetryFrame,
} from "./telemetry.types";
import { LIVE_REPLAY_SOURCE_MODE } from "./telemetry.types";

export const MIN_SPEED_MULTIPLIER = 1;
export const MAX_SPEED_MULTIPLIER = 3600;

export function extractNonNullSamples(
  frame: TelemetryFrame,
  specs: readonly ReplayMetricSpec[],
): FrameExtractionResult {
  const emitted: ReplaySample[] = [];
  const omittedColumns: string[] = [];

  for (const spec of specs) {
    const raw = frame.values[spec.sourceColumn];
    if (typeof raw === "number" && Number.isFinite(raw)) {
      emitted.push({
        spec,
        value: raw,
        sourceMode: LIVE_REPLAY_SOURCE_MODE,
      });
    } else {
      // ADR-003: Strictly omit missing/NaN raw samples (never coerce to 0).
      omittedColumns.push(spec.sourceColumn);
    }
  }

  return { emitted, omittedColumns };
}

export class ReplayEngine {
  private cursorIndex = 0;
  private running = true;
  private speedMultiplier: number;
  private lastEmittedCount = 0;
  private lastOmittedNullCount = 0;

  constructor(speedMultiplier = 60) {
    this.speedMultiplier = this.validateSpeed(speedMultiplier);
  }

  private validateSpeed(value: number): number {
    if (!Number.isFinite(value) || value < MIN_SPEED_MULTIPLIER || value > MAX_SPEED_MULTIPLIER) {
      throw new Error(
        `speedMultiplier must be between ${MIN_SPEED_MULTIPLIER} and ${MAX_SPEED_MULTIPLIER}, got ${value}`,
      );
    }
    return Math.round(value);
  }

  public getCurrentFrame(frames: readonly TelemetryFrame[]): TelemetryFrame | null {
    if (frames.length === 0) {
      return null;
    }
    return frames[this.cursorIndex % frames.length] ?? null;
  }

  public advance(frames: readonly TelemetryFrame[]): TelemetryFrame | null {
    if (frames.length === 0) {
      return null;
    }
    const frame = frames[this.cursorIndex % frames.length] ?? null;
    this.cursorIndex = (this.cursorIndex + 1) % frames.length;
    return frame;
  }

  public recordPublishCounts(emittedCount: number, omittedNullCount: number): void {
    this.lastEmittedCount = emittedCount;
    this.lastOmittedNullCount = omittedNullCount;
  }

  public pause(): void {
    this.running = false;
  }

  public resume(): void {
    this.running = true;
  }

  public reset(): void {
    this.cursorIndex = 0;
  }

  public setSpeedMultiplier(multiplier: number): void {
    this.speedMultiplier = this.validateSpeed(multiplier);
  }

  public isRunning(): boolean {
    return this.running;
  }

  public getSpeedMultiplier(): number {
    return this.speedMultiplier;
  }

  public getTickIntervalMs(): number {
    // Dataset resolution is 60s per frame; replay tick interval scales down by speedMultiplier.
    return Math.max(500, Math.round(60000 / this.speedMultiplier));
  }

  public getStatus(frames: readonly TelemetryFrame[]): ReplayStatus {
    const current = this.getCurrentFrame(frames);
    return {
      sourceMode: LIVE_REPLAY_SOURCE_MODE,
      running: this.running,
      cursorIndex: frames.length > 0 ? this.cursorIndex % frames.length : 0,
      totalFrames: frames.length,
      speedMultiplier: this.speedMultiplier,
      currentFrameTimestampUtc: current ? current.timestampUtcIso : null,
      lastEmittedCount: this.lastEmittedCount,
      lastOmittedNullCount: this.lastOmittedNullCount,
    };
  }
}
