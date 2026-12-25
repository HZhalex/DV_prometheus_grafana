/**
 * Adapter reading shared YAML metric specs and validated Silver Parquet frames via hyparquet.
 */

import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { parse } from "yaml";
import type { TelemetryFrameSourcePort } from "../domain/ports";
import type { ReplayMetricSpec, TelemetryFrame } from "../domain/telemetry.types";

interface RawMetricYaml {
  readonly source_column: string;
  readonly prometheus_name: string;
  readonly labels: {
    readonly tier: string;
    readonly subsystem: string;
    readonly signal: string;
  };
  readonly help: string;
}

interface RegistryYaml {
  readonly raw_metrics: readonly RawMetricYaml[];
}

interface HyparquetModule {
  asyncBufferFromFile(filename: string): Promise<unknown>;
  parquetReadObjects(options: {
    file: unknown;
    compressors?: unknown;
  }): Promise<Record<string, unknown>[]>;
}

interface CompressorsModule {
  compressors: unknown;
}

const dynamicImport = new Function("specifier", "return import(specifier)") as <T>(
  specifier: string,
) => Promise<T>;

function toNullableNumber(value: unknown): number | null {
  if (value === null || value === undefined) {
    return null;
  }
  const num = Number(value);
  return Number.isFinite(num) ? num : null;
}

function toIsoTimestamp(value: unknown): string {
  if (value instanceof Date) {
    return value.toISOString();
  }
  if (typeof value === "bigint") {
    // Parquet timestamp_millis or micros normalized safely
    const ms = value > 10000000000000n ? Number(value / 1000n) : Number(value);
    return new Date(ms).toISOString();
  }
  if (typeof value === "number" && Number.isFinite(value)) {
    const ms = value < 1e11 ? value * 1000 : value;
    return new Date(ms).toISOString();
  }
  return String(value ?? "");
}

export class SilverParquetSourceAdapter implements TelemetryFrameSourcePort {
  private readonly specs: readonly ReplayMetricSpec[];

  constructor(
    private readonly contractsDir: string,
    private readonly silverDir: string,
  ) {
    const registryPath = join(this.contractsDir, "metrics_registry.yaml");
    const parsed = parse(readFileSync(registryPath, "utf-8")) as RegistryYaml;
    this.specs = parsed.raw_metrics.map((m) => ({
      sourceColumn: m.source_column,
      prometheusName: m.prometheus_name,
      labels: {
        tier: m.labels.tier,
        subsystem: m.labels.subsystem,
        signal: m.labels.signal,
      },
      help: m.help,
    }));
  }

  public getMetricSpecs(): readonly ReplayMetricSpec[] {
    return this.specs;
  }

  public async loadFrames(): Promise<readonly TelemetryFrame[]> {
    const parquetPath = join(this.silverDir, "telemetry_validated.parquet");
    if (!existsSync(parquetPath)) {
      return [];
    }

    const hyparquet = await dynamicImport<HyparquetModule>("hyparquet");
    const { compressors } = await dynamicImport<CompressorsModule>("hyparquet-compressors");
    const file = await hyparquet.asyncBufferFromFile(parquetPath);
    const rows = await hyparquet.parquetReadObjects({ file, compressors });

    return rows.map((row, idx) => {
      const values: Record<string, number | null> = {};
      for (const spec of this.specs) {
        values[spec.sourceColumn] = toNullableNumber(row[spec.sourceColumn]);
      }
      return {
        index: idx,
        timestampUtcIso: toIsoTimestamp(row["timestamp"]),
        values,
      };
    });
  }
}
