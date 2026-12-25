/**
 * Unit tests for PromClientMetricsAdapter (ADR-002 live_replay tag & ADR-003 NaN omission).
 */

import type { ReplayMetricSpec, TelemetryFrame } from "../domain/telemetry.types";
import { PromClientMetricsAdapter } from "./promClientMetrics.adapter";

const SPECS: readonly ReplayMetricSpec[] = [
  {
    sourceColumn: "django_rps",
    prometheusName: "prod_django_requests_per_second",
    labels: { tier: "app", subsystem: "django", signal: "rate" },
    help: "Django RPS gauge",
  },
  {
    sourceColumn: "django_5xx_rate",
    prometheusName: "prod_django_http_5xx_responses_per_second",
    labels: { tier: "app", subsystem: "django", signal: "error" },
    help: "Django 5xx gauge",
  },
];

describe("PromClientMetricsAdapter", () => {
  it("tags all series with source_mode='live_replay', omits null raw gauges, and sets missing_flag=1", async () => {
    const adapter = new PromClientMetricsAdapter();
    const frameWithNull5xx: TelemetryFrame = {
      index: 0,
      timestampUtcIso: "2026-05-31T00:00:00.000Z",
      values: { django_rps: 95.25, django_5xx_rate: null },
    };

    const res = adapter.publishFrame(frameWithNull5xx, SPECS, 0, 10);
    expect(res.emitted).toHaveLength(1);
    expect(res.omittedColumns).toEqual(["django_5xx_rate"]);

    const text = await adapter.renderPrometheusText();
    expect(text).toContain("# TYPE prod_django_requests_per_second gauge");
    expect(text).toContain(
      'prod_django_requests_per_second{tier="app",subsystem="django",signal="rate",source_mode="live_replay"} 95.25',
    );
    // ADR-003: django_5xx_rate must NOT emit a sample value when null
    expect(text).not.toMatch(/prod_django_http_5xx_responses_per_second\{.*\}\s+0/);
    expect(text).toContain(
      'prod_telemetry_missing_flag{tier="app",subsystem="django",signal="error",source_column="django_5xx_rate",source_mode="live_replay"} 1',
    );
    expect(text).toContain(
      'prod_telemetry_missing_flag{tier="app",subsystem="django",signal="rate",source_column="django_rps",source_mode="live_replay"} 0',
    );
    // ADR-002: never emit historical_backfill from live gateway
    expect(text).not.toContain("historical_backfill");
  });
});
