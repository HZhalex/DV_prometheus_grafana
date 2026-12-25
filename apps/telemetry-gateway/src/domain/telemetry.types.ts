/**
 * Clean Architecture Domain Types for Telemetry Live Replay Gateway.
 * Zero NestJS, prom-client, or filesystem dependencies (ADR-001).
 */

export const LIVE_REPLAY_SOURCE_MODE = "live_replay" as const;

export interface ReplayMetricSpec {
  readonly sourceColumn: string;
  readonly prometheusName: string;
  readonly labels: {
    readonly tier: string;
    readonly subsystem: string;
    readonly signal: string;
  };
  readonly help: string;
}

export interface TelemetryFrame {
  readonly index: number;
  readonly timestampUtcIso: string;
  readonly values: Readonly<Record<string, number | null>>;
}

export interface ReplaySample {
  readonly spec: ReplayMetricSpec;
  readonly value: number;
  readonly sourceMode: typeof LIVE_REPLAY_SOURCE_MODE;
}

export interface FrameExtractionResult {
  readonly emitted: readonly ReplaySample[];
  readonly omittedColumns: readonly string[];
}

export interface ReplayStatus {
  readonly sourceMode: typeof LIVE_REPLAY_SOURCE_MODE;
  readonly running: boolean;
  readonly cursorIndex: number;
  readonly totalFrames: number;
  readonly speedMultiplier: number;
  readonly currentFrameTimestampUtc: string | null;
  readonly lastEmittedCount: number;
  readonly lastOmittedNullCount: number;
}

export interface GatewayHealthSnapshot {
  readonly status: "ok" | "degraded";
  readonly service: "telemetry-gateway";
  readonly sourceMode: typeof LIVE_REPLAY_SOURCE_MODE;
  readonly framesLoaded: number;
  readonly dependencies: {
    readonly prometheusReady: boolean;
    readonly grafanaHealthy: boolean;
  };
}

export interface AuditInventory {
  readonly reports: readonly string[];
  readonly uc05ReconciliationPassed: boolean | null;
}
