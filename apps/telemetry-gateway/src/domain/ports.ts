/**
 * Clean Architecture Port Interfaces (Dependency Inversion Principle, ADR-001).
 */

import type {
  FrameExtractionResult,
  ReplayMetricSpec,
  TelemetryFrame,
} from "./telemetry.types";

export const TELEMETRY_FRAME_SOURCE = Symbol("TELEMETRY_FRAME_SOURCE");
export const METRICS_REGISTRY_PORT = Symbol("METRICS_REGISTRY_PORT");
export const HEALTH_PROBE_PORT = Symbol("HEALTH_PROBE_PORT");
export const AUDIT_DIRECTORY_PORT = Symbol("AUDIT_DIRECTORY_PORT");

export interface TelemetryFrameSourcePort {
  getMetricSpecs(): readonly ReplayMetricSpec[];
  loadFrames(): Promise<readonly TelemetryFrame[]>;
}

export interface MetricsRegistryPort {
  publishFrame(
    frame: TelemetryFrame,
    specs: readonly ReplayMetricSpec[],
    cursorIndex: number,
    totalFrames: number,
  ): FrameExtractionResult;
  renderPrometheusText(): Promise<string>;
  getContentType(): string;
}

export interface HealthProbePort {
  checkHttpReady(url: string): Promise<boolean>;
}

export interface AuditDirectoryPort {
  listAuditFiles(): readonly string[];
  readAuditFile(filename: string): string | null;
}
