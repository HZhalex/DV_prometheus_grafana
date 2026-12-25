"""Clean Architecture dependency guard tests (ADR-001).

Verifies via Python AST inspection that ``domain/`` never imports adapters,
infrastructure, or external I/O frameworks (pandas, pyarrow, requests, docker).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.architecture

SRC_ROOT = Path(__file__).resolve().parents[2] / "src" / "data_pipeline"
FORBIDDEN_DOMAIN_IMPORTS = {
    "pandas",
    "pyarrow",
    "requests",
    "docker",
    "subprocess",
    "yaml",
    "jsonschema",
    "data_pipeline.adapters",
    "data_pipeline.infrastructure",
    "data_pipeline.application",
}
FORBIDDEN_APPLICATION_IMPORTS = {
    "pandas",
    "pyarrow",
    "requests",
    "docker",
    "subprocess",
    "yaml",
    "jsonschema",
    "data_pipeline.adapters",
    "data_pipeline.infrastructure",
}


def _imported_roots(py_file: Path) -> set[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
                found.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            parts = node.module.split(".")
            found.add(parts[0])
            if len(parts) >= 2:
                found.add(f"{parts[0]}.{parts[1]}")
    return found


def test_domain_has_zero_outer_or_io_dependencies() -> None:
    domain_dir = SRC_ROOT / "domain"
    for py_file in sorted(domain_dir.rglob("*.py")):
        imports = _imported_roots(py_file)
        violations = imports & FORBIDDEN_DOMAIN_IMPORTS
        assert not violations, f"{py_file.name} violated Clean Architecture: {violations}"


def test_application_does_not_import_adapters_or_infrastructure() -> None:
    app_dir = SRC_ROOT / "application"
    for py_file in sorted(app_dir.rglob("*.py")):
        imports = _imported_roots(py_file)
        violations = imports & FORBIDDEN_APPLICATION_IMPORTS
        assert not violations, f"{py_file.name} violated Clean Architecture: {violations}"
