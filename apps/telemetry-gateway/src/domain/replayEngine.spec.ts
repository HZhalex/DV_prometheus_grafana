/**
 * Unit tests for pure ReplayEngine and ADR-002/ADR-003 sample extraction.
 */

import { extractNonNullSamples, ReplayEngine } from "./replayEngine";
import type { ReplayMetricSpec, TelemetryFrame } from "./telemetry.types";
import { LIVE_REPLAY_SOURCE_MODE } from "./telemetry.types";

const SPECS: readonly ReplayMetricSpec[] = [
  {
    sourceColumn: "django_rps",
    prometheusName: "prod_django_requests_per_second",
    labels: { tier: "app", subsystem: "django", signal: "rate" },
    help: "Django RPS",
  },
  {
    sourceColumn: "django_5xx_rate",
    prometheusName: "prod_django_http_5xx_responses_per_second",
    labels: { tier: "app", subsystem: "django", signal: "error" },
    help: "Django 5xx",
  },
];

const FRAMES: readonly TelemetryFrame[] = [
  {
    index: 0,
    timestampUtcIso: "2026-05-31T00:00:00.000Z",
    values: { django_rps: 120.5, django_5xx_rate: null },
  },
  {
    index: 1,
    timestampUtcIso: "2026-05-31T00:01:00.000Z",
    values: { django_rps: 130.0, django_5xx_rate: 0.0 },
  },
];

describe("ReplayEngine (Domain Unit Tests)", () => {
  it("omits null/NaN samples instead of filling zero (ADR-003) and preserves genuine 0.0", () => {
    const r0 = extractNonNullSamples(FRAMES[0]!, SPECS);
    expect(r0.emitted).toHaveLength(1);
    expect(r0.emitted[0]?.spec.sourceColumn).toBe("django_rps");
    expect(r0.emitted[0]?.sourceMode).toBe(LIVE_REPLAY_SOURCE_MODE);
    expect(r0.omittedColumns).toEqual(["django_5xx_rate"]);

    const r1 = extractNonNullSamples(FRAMES[1]!, SPECS);
    expect(r1.emitted).toHaveLength(2);
    expect(r1.emitted[1]?.value).toBe(0.0);
    expect(r1.omittedColumns).toEqual([]);
  });

  it("wraps around circularly, enforces speed bounds, and supports pause/resume/reset", () => {
    const engine = new ReplayEngine(60);
    expect(engine.advance(FRAMES)?.index).toBe(0);
    expect(engine.advance(FRAMES)?.index).toBe(1);
    expect(engine.advance(FRAMES)?.index).toBe(0);

    engine.pause();
    expect(engine.isRunning()).toBe(false);
    engine.resume();
    expect(engine.isRunning()).toBe(true);

    engine.setSpeedMultiplier(120);
    expect(engine.getSpeedMultiplier()).toBe(120);
    expect(engine.getTickIntervalMs()).toBe(500);

    expect(() => engine.setSpeedMultiplier(0)).toThrow(/speedMultiplier/);
    expect(() => engine.setSpeedMultiplier(5000)).toThrow(/speedMultiplier/);

    engine.reset();
    expect(engine.getStatus(FRAMES).cursorIndex).toBe(0);
    expect(engine.getStatus(FRAMES).sourceMode).toBe("live_replay");
  });
});
