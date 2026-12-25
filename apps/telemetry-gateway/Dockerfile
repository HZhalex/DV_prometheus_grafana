# Multi-stage Dockerfile for NestJS Telemetry Gateway (profile: replay)
FROM node:24-alpine AS builder
WORKDIR /app

COPY package.json package-lock.json ./
COPY packages/telemetry-contracts/package.json ./packages/telemetry-contracts/
COPY apps/dashboard-builder/package.json ./apps/dashboard-builder/
COPY apps/telemetry-gateway/package.json ./apps/telemetry-gateway/

RUN npm ci --workspace=@dv/telemetry-gateway --include-workspace-root

COPY apps/telemetry-gateway ./apps/telemetry-gateway
RUN npm run build --workspace=@dv/telemetry-gateway

FROM node:24-alpine AS runtime
WORKDIR /app
ENV NODE_ENV=production
ENV PORT=3100
ENV CONTRACTS_DIR=/app/packages/telemetry-contracts
ENV SILVER_DIR=/app/data/silver
ENV AUDIT_DIR=/app/outputs/audit_logs

COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/apps/telemetry-gateway/package.json ./apps/telemetry-gateway/
COPY --from=builder /app/apps/telemetry-gateway/dist ./apps/telemetry-gateway/dist

EXPOSE 3100
CMD ["node", "apps/telemetry-gateway/dist/main.js"]
