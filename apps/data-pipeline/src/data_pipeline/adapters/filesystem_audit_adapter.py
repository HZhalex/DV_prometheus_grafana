"""Filesystem adapter implementing ``AuditReportPort`` for Markdown audit logs."""

from __future__ import annotations

from pathlib import Path


class FilesystemAuditAdapter:
    """Persist UTF-8 Markdown audit reports atomically into ``outputs/audit_logs/``."""

    def __init__(self, audit_dir: Path) -> None:
        """Initialize the filesystem audit adapter.

        Args:
            audit_dir: Target directory for Markdown audit reports.
        """
        self._audit_dir = audit_dir

    def write_markdown(self, filename: str, content: str) -> None:
        """Write a Markdown audit report atomically via temporary ``.part`` swap.

        Args:
            filename: Report filename inside ``audit_dir``.
            content: Full UTF-8 Markdown document text.
        """
        self._audit_dir.mkdir(parents=True, exist_ok=True)
        dest = self._audit_dir / filename
        part = dest.with_name(dest.name + ".part")
        part.write_text(content, encoding="utf-8")
        part.replace(dest)
