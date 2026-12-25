/**
 * NestJS Controller exposing Prometheus scrape endpoint `GET /metrics` (source_mode="live_replay").
 */

import { Controller, Get, Header, Inject } from "@nestjs/common";
import { ApiOperation, ApiProduces, ApiResponse, ApiTags } from "@nestjs/swagger";
import { ReplayTelemetryUseCase } from "../../application/replay.usecase";

@ApiTags("Prometheus Exporter")
@Controller()
export class MetricsController {
  constructor(
    @Inject(ReplayTelemetryUseCase)
    private readonly replayUseCase: ReplayTelemetryUseCase,
  ) {}

  @Get("metrics")
  @Header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
  @ApiOperation({
    summary: "Prometheus live_replay scrape endpoint (ADR-002)",
    description:
      "Exposes Silver telemetry metrics tagged strictly with source_mode='live_replay'; omits NaN raw samples (ADR-003).",
  })
  @ApiProduces("text/plain")
  @ApiResponse({ status: 200, description: "Prometheus text exposition payload" })
  public async getMetrics(): Promise<string> {
    const rendered = await this.replayUseCase.renderMetrics();
    return rendered.body;
  }
}
