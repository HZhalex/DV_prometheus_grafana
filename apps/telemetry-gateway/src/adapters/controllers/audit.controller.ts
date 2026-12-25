/**
 * NestJS Controller for Stack Health & Audit Reports API (Swagger-documented).
 */

import { Controller, Get, Inject, NotFoundException, Param } from "@nestjs/common";
import { ApiOperation, ApiParam, ApiResponse, ApiTags } from "@nestjs/swagger";
import { ObservabilityAuditUseCase } from "../../application/observabilityAudit.usecase";
import { ReplayTelemetryUseCase } from "../../application/replay.usecase";
import type { AuditInventory, GatewayHealthSnapshot } from "../../domain/telemetry.types";

@ApiTags("Observability Health & Audit")
@Controller("api")
export class AuditController {
  constructor(
    @Inject(ObservabilityAuditUseCase)
    private readonly auditUseCase: ObservabilityAuditUseCase,
    @Inject(ReplayTelemetryUseCase)
    private readonly replayUseCase: ReplayTelemetryUseCase,
  ) {}

  @Get("health")
  @ApiOperation({ summary: "Check gateway, Prometheus, and Grafana readiness" })
  @ApiResponse({ status: 200, description: "Live observability dependency health" })
  public async getHealth(): Promise<GatewayHealthSnapshot> {
    return this.auditUseCase.checkHealth(this.replayUseCase.getFrameCount());
  }

  @Get("audit/reports")
  @ApiOperation({ summary: "List generated Markdown audit reports and UC-05 reconciliation status" })
  public getAuditInventory(): AuditInventory {
    return this.auditUseCase.getAuditInventory();
  }

  @Get("audit/reports/:filename")
  @ApiOperation({ summary: "Read one generated Markdown audit report safely" })
  @ApiParam({ name: "filename", example: "06_prometheus_reconciliation.md" })
  public getAuditReport(@Param("filename") filename: string): {
    filename: string;
    content: string;
  } {
    const content = this.auditUseCase.readAuditReport(filename);
    if (content === null) {
      throw new NotFoundException(`Audit report not found or invalid filename: ${filename}`);
    }
    return { filename, content };
  }
}
