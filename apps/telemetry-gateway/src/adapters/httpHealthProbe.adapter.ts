/**
 * Adapter probing HTTP readiness endpoints of Prometheus and Grafana.
 */

import type { HealthProbePort } from "../domain/ports";

export class HttpHealthProbeAdapter implements HealthProbePort {
  public async checkHttpReady(url: string): Promise<boolean> {
    try {
      const response = await fetch(url, {
        method: "GET",
        signal: AbortSignal.timeout(2000),
      });
      return response.ok;
    } catch {
      return false;
    }
  }
}
