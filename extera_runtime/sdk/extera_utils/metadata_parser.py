"""AST metadata parser matching extera_utils.metadata_parser.pyi."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

_META_KEYS = {
    "__id__": "id",
    "__name__": "name",
    "__description__": "description",
    "__author__": "author",
    "__version__": "version",
    "__icon__": "icon",
    "__min_version__": "min_version",
    "__app_version__": "app_version",
    "__sdk_version__": "sdk_version",
    "__requirements__": "requirements",
    "__category__": "category",
}


def parse_metadata_source(code: str, fallback_id: str = "unknown_plugin") -> dict[str, Any]:
    meta: dict[str, Any] = {
        "id": fallback_id,
        "name": fallback_id,
        "description": "",
        "author": "Unknown",
        "version": "1.0.0",
        "icon": "",
        "min_version": "",
        "app_version": "",
        "sdk_version": "",
        "requirements": [],
        "category": "",
    }
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        meta["syntax_error"] = f"Line {exc.lineno}: {exc.msg}"
        return meta

    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            key = node.targets[0].id
            if key in _META_KEYS:
                try:
                    value = ast.literal_eval(node.value)
                    meta[_META_KEYS[key]] = value
                except Exception:
                    pass
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            key = node.target.id
            if key in _META_KEYS:
                try:
                    value = ast.literal_eval(node.value)
                    meta[_META_KEYS[key]] = value
                except Exception:
                    pass

    if not isinstance(meta["requirements"], list):
        meta["requirements"] = []
    if not meta["min_version"] and meta["app_version"]:
        meta["min_version"] = str(meta["app_version"]).lstrip(">=<~ ")
    return meta


def get_metadata(file_path: str | Path) -> dict[str, Any]:
    p = Path(file_path)
    code = p.read_text(encoding="utf-8", errors="replace")
    return parse_metadata_source(code, fallback_id=p.stem)
