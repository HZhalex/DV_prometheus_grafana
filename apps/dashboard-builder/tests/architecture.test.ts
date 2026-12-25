/**
 * Clean Architecture Dependency Guard for apps/dashboard-builder/src/domain/ (ADR-001).
 */

import { readdirSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const THIS_DIR = dirname(fileURLToPath(import.meta.url));
const DOMAIN_DIR = resolve(THIS_DIR, "../src/domain");

const FORBIDDEN_DOMAIN_IMPORT_PATTERNS = [
  /from\s+["']node:/,
  /from\s+["']fs["']/,
  /from\s+["']path["']/,
  /from\s+["']yaml["']/,
  /from\s+["']@grafana\//,
  /from\s+["']\.\.\/adapters/,
  /from\s+["']\.\.\/application/,
  /from\s+["']\.\.\/infrastructure/,
];

describe("Clean Architecture Dependency Rule (dashboard-builder/domain)", () => {
  it("forbids external I/O, YAML, Grafana SDK, and outer-layer imports in src/domain/", () => {
    const files = readdirSync(DOMAIN_DIR).filter((f) => f.endsWith(".ts"));
    expect(files.length).toBeGreaterThanOrEqual(2);

    for (const file of files) {
      const content = readFileSync(join(DOMAIN_DIR, file), "utf-8");
      for (const pattern of FORBIDDEN_DOMAIN_IMPORT_PATTERNS) {
        expect(content, `${file} violated Clean Architecture (${pattern})`).not.toMatch(pattern);
      }
    }
  });
});
