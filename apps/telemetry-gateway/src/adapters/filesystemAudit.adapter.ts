/**
 * Adapter listing and reading Markdown audit logs safely from outputs/audit_logs/.
 */

import { existsSync, readdirSync, readFileSync } from "node:fs";
import { basename, join } from "node:path";
import type { AuditDirectoryPort } from "../domain/ports";

const SAFE_AUDIT_FILENAME_RE = /^[A-Za-z0-9_.-]+\.md$/;

export class FilesystemAuditAdapter implements AuditDirectoryPort {
  constructor(private readonly auditDir: string) {}

  public listAuditFiles(): readonly string[] {
    if (!existsSync(this.auditDir)) {
      return [];
    }
    return readdirSync(this.auditDir)
      .filter((name) => SAFE_AUDIT_FILENAME_RE.test(name))
      .sort();
  }

  public readAuditFile(filename: string): string | null {
    const clean = basename(filename);
    if (clean !== filename || !SAFE_AUDIT_FILENAME_RE.test(clean)) {
      return null;
    }
    const target = join(this.auditDir, clean);
    if (!existsSync(target)) {
      return null;
    }
    return readFileSync(target, "utf-8");
  }
}
