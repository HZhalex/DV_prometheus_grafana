/**
 * NestJS HTTP Server Entrypoint with OpenAPI/Swagger UI at /api/docs.
 */

import "reflect-metadata";
import { NestFactory } from "@nestjs/core";
import { DocumentBuilder, SwaggerModule } from "@nestjs/swagger";
import { AppModule } from "./infrastructure/app.module";

async function bootstrap(): Promise<void> {
  const app = await NestFactory.create(AppModule);
  app.enableShutdownHooks();

  const swaggerConfig = new DocumentBuilder()
    .setTitle("DV Telemetry Gateway — Live Replay & Audit API")
    .setDescription(
      "Clean Architecture NestJS Prometheus Exporter (source_mode='live_replay') and Observability Audit REST API",
    )
    .setVersion("0.1.0")
    .build();

  const document = SwaggerModule.createDocument(app, swaggerConfig);
  SwaggerModule.setup("api/docs", app, document);

  const port = Number(process.env["PORT"] ?? 3100);
  await app.listen(port, "0.0.0.0");
  console.log(`[telemetry-gateway] listening on http://0.0.0.0:${port} (Swagger: /api/docs, Prometheus: /metrics)`);
}

void bootstrap();
