/**
 * NestJS Controller for Live Replay demo controls (Swagger-documented).
 */

import { BadRequestException, Body, Controller, Get, Inject, Post } from "@nestjs/common";
import { ApiOperation, ApiProperty, ApiResponse, ApiTags } from "@nestjs/swagger";
import { ReplayTelemetryUseCase } from "../../application/replay.usecase";
import type { ReplayStatus } from "../../domain/telemetry.types";

class SetReplaySpeedDto {
  @ApiProperty({ example: 60, minimum: 1, maximum: 3600 })
  public speedMultiplier!: number;
}

@ApiTags("Live Replay Control")
@Controller("api/replay")
export class ReplayController {
  constructor(
    @Inject(ReplayTelemetryUseCase)
    private readonly replayUseCase: ReplayTelemetryUseCase,
  ) {}

  @Get("status")
  @ApiOperation({ summary: "Inspect current live_replay cursor, speed, and omitted-null counters" })
  @ApiResponse({ status: 200, description: "Current ReplayStatus snapshot" })
  public getStatus(): ReplayStatus {
    return this.replayUseCase.getStatus();
  }

  @Post("advance")
  @ApiOperation({ summary: "Advance replay stream by exactly one Silver telemetry frame" })
  public advanceOnce(): ReplayStatus {
    return this.replayUseCase.advanceOnce();
  }

  @Post("pause")
  @ApiOperation({ summary: "Pause automatic live replay progression" })
  public pause(): ReplayStatus {
    return this.replayUseCase.pause();
  }

  @Post("resume")
  @ApiOperation({ summary: "Resume automatic live replay progression" })
  public resume(): ReplayStatus {
    return this.replayUseCase.resume();
  }

  @Post("reset")
  @ApiOperation({ summary: "Reset replay cursor to frame 0 (2026-05-31T00:00:00Z)" })
  public reset(): ReplayStatus {
    return this.replayUseCase.reset();
  }

  @Post("speed")
  @ApiOperation({ summary: "Update live replay speed multiplier (1x - 3600x)" })
  public setSpeed(@Body() body: SetReplaySpeedDto): ReplayStatus {
    try {
      return this.replayUseCase.setSpeed(Number(body?.speedMultiplier));
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Invalid speedMultiplier";
      throw new BadRequestException(msg);
    }
  }
}
