/**
 * NestJS HTTP End-to-End Tests using @nestjs/testing + supertest.
 * Overrides external I/O ports with deterministic in-memory fakes (fast, zero Docker needed).
 */

import "reflect-metadata";
import type { INestApplication } from "@nestjs/common";
import { Test } from "@nestjs/testing";
import request from "supertest";
import type {
  AuditDirectoryPort,
  HealthProbePort,
  TelemetryFrameSourcePort,
} from "../src/domain/ports";
import {
  AUDIT_DIRECTORY_PORT,
  HEALTH_PROBE_PORT,
  TELEMETRY_FRAME_SOURCE,
} from "../src/domain/ports";
import type { ReplayMetricSpec, TelemetryFrame } from "../src/domain/telemetry.types";
import { AppModule } from "../src/infrastructure/app.module";

const FAKE_SPECS: readonly ReplayMetricSpec[] = [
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

const FAKE_FRAMES: readonly TelemetryFrame[] = [
  {
    index: 0,
    timestampUtcIso: "2026-05-31T00:00:00.000Z",
    values: { django_rps: 142.5, django_5xx_rate: null },
  },
  {
    index: 1,
    timestampUtcIso: "2026-05-31T00:01:00.000Z",
    values: { django_rps: 155.0, django_5xx_rate: 1.25 },
  },
];

describe("Telemetry Gateway HTTP E2E (NestJS + Supertest)", () => {
  let app: INestApplication;

  beforeAll(async () => {
    process.env["REPLAY_AUTO_START"] = "false";

    const fakeSource: TelemetryFrameSourcePort = {
      getMetricSpecs: () => FAKE_SPECS,
      loadFrames: async () => FAKE_FRAMES,
    };
    const fakeHealth: HealthProbePort = {
      checkHttpReady: async () => true,
    };
    const fakeAudit: AuditDirectoryPort = {
      listAuditFiles: () => ["01_ingest_audit.md", "06_prometheus_reconciliation.md"],
      readAuditFile: (filename: string) =>
        filename === "06_prometheus_reconciliation.md"
          ? "# UC-05\n- **Kết quả tổng hợp:** `PASS`\n"
          : null,
    };

    const moduleRef = await Test.createTestingModule({
      imports: [AppModule],
    })
      .overrideProvider(TELEMETRY_FRAME_SOURCE)
      .useValue(fakeSource)
      .overrideProvider(HEALTH_PROBE_PORT)
      .useValue(fakeHealth)
      .overrideProvider(AUDIT_DIRECTORY_PORT)
      .useValue(fakeAudit)
      .compile();

    app = moduleRef.createNestApplication();
    await app.init();
  });

  afterAll(async () => {
    await app.close();
  });

  it("GET /metrics exposes source_mode='live_replay' and omits null django_5xx_rate (ADR-002/003)", async () => {
    const res = await request(app.getHttpServer()).get("/metrics").expect(200);
    expect(res.headers["content-type"]).toContain("text/plain");
    expect(res.text).toContain(
      'prod_django_requests_per_second{tier="app",subsystem="django",signal="rate",source_mode="live_replay"} 142.5',
    );
    expect(res.text).toContain(
      'prod_telemetry_missing_flag{tier="app",subsystem="django",signal="error",source_column="django_5xx_rate",source_mode="live_replay"} 1',
    );
    expect(res.text).not.toContain("historical_backfill");
  });

  it("POST /api/replay/advance publishes frame 1 including non-null 5xx and updates status", async () => {
    const adv = await request(app.getHttpServer()).post("/api/replay/advance").expect(201);
    expect(adv.body.sourceMode).toBe("live_replay");
    expect(adv.body.lastEmittedCount).toBe(2);
    expect(adv.body.lastOmittedNullCount).toBe(0);

    const metrics = await request(app.getHttpServer()).get("/metrics").expect(200);
    expect(metrics.text).toContain(
      'prod_django_http_5xx_responses_per_second{tier="app",subsystem="django",signal="error",source_mode="live_replay"} 1.25',
    );
  });

  it("GET /api/health and /api/audit/reports return stack status and block path traversal", async () => {
    const health = await request(app.getHttpServer()).get("/api/health").expect(200);
    expect(health.body.status).toBe("ok");
    expect(health.body.framesLoaded).toBe(2);

    const inv = await request(app.getHttpServer()).get("/api/audit/reports").expect(200);
    expect(inv.body.uc05ReconciliationPassed).toBe(true);
    expect(inv.body.reports).toContain("06_prometheus_reconciliation.md");

    const rep = await request(app.getHttpServer())
      .get("/api/audit/reports/06_prometheus_reconciliation.md")
      .expect(200);
    expect(rep.body.content).toContain("`PASS`");

    await request(app.getHttpServer()).get("/api/audit/reports/..%2F..%2FAGENT.md").expect(404);
  });
});
