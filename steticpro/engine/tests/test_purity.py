"""Protege la separación del motor respecto a UI, BD y servicios externos."""

import ast
from pathlib import Path


ENGINE_ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_IMPORT_ROOTS = {
    "streamlit",
    "sqlite3",
    "database",
    "repositories",
    "services",
    "requests",
    "httpx",
}


def test_engine_modules_do_not_import_ui_database_or_network_modules():
    violations = []
    for module_path in ENGINE_ROOT.glob("*.py"):
        if module_path.name == "__init__.py":
            paths = [module_path]
        else:
            paths = [module_path]
        for source_path in paths:
            tree = ast.parse(source_path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    roots = [alias.name.split(".", 1)[0] for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    roots = [node.module.split(".", 1)[0]]
                else:
                    continue
                for root in roots:
                    if root in FORBIDDEN_IMPORT_ROOTS:
                        violations.append(f"{source_path.name}: {root}")

    assert violations == []
