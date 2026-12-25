/**
 * Clean Architecture Dependency Guard for apps/telemetry-gateway (ADR-001).
 * Verifies src/domain/ and src/application/ never import NestJS, prom-client, fs, or hyparquet.
 */

import { readdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";

const DOMAIN_DIR = resolve(__dirname);
const APPLICATION_DIR = resolve(__dirname, "../application");

const FORBIDDEN_PATTERNS = [
  /from\s+["']@nestjs\//,
  /from\s+["']prom-client["']/,
  /from\s+["']hyparquet/,
  /from\s+["']yaml["']/,
  /from\s+["']node:fs["']/,
  /from\s+["']fs["']/,
  /from\s+["']\.\.\/adapters/,
  /from\s+["']\.\.\/infrastructure/,
];

function listProductionTsFiles(dir: string): string[] {
  return readdirSync(dir)
    .filter((f) => f.endsWith(".ts") && !f.endsWith(".spec.ts"))
    .map((f) => join(dir, f));
}

describe("Clean Architecture Dependency Rule (telemetry-gateway)", () => {
  it("forbids framework and I/O imports in src/domain/", () => {
    const files = listProductionTsFiles(DOMAIN_DIR);
    expect(files.length).toBeGreaterThanOrEqual(3);

    for (const file of files) {
      const content = readFileSync(file, "utf-8");
      for (const pattern of FORBIDDEN_PATTERNS) {
        expect(content).not.toMatch(pattern);
      }
      expect(content).not.toMatch(/from\s+["']\.\.\/application/);
    }
  });

  it("forbids framework and I/O imports in src/application/", () => {
    const files = listProductionTsFiles(APPLICATION_DIR);
    expect(files.length).toBeGreaterThanOrEqual(2);

    for (const file of files) {
      const content = readFileSync(file, "utf-8");
      for (const pattern of FORBIDDEN_PATTERNS) {
        expect(content).not.toMatch(pattern);
      }
    }
  });
});
