"""AST static security analyzer mirroring exteraGram's PluginAnalyzer."""

from __future__ import annotations

import ast
import sys
from pathlib import Path
from typing import Any

_SDK_DIR = str(Path(__file__).resolve().parent.parent / "sdk")
if _SDK_DIR not in sys.path:
    sys.path.insert(0, _SDK_DIR)

from extera_utils.metadata_parser import parse_metadata_source

_HIGH_CALLS = {
    "eval": "Динамическое выполнение кода eval()",
    "exec": "Динамическое выполнение кода exec()",
    "__import__": "Динамический импорт модулей __import__()",
    "os.system": "Запуск системных команд os.system()",
    "os.popen": "Запуск системных команд os.popen()",
    "subprocess.Popen": "Запуск подпроцессов subprocess.Popen()",
    "subprocess.run": "Запуск подпроцессов subprocess.run()",
    "subprocess.call": "Запуск подпроцессов subprocess.call()",
}

_MEDIUM_CALLS = {
    "shutil.rmtree": "Рекурсивное удаление директорий shutil.rmtree()",
    "socket.socket": "Низкоуровневое сетевое соединение socket.socket()",
}

_NETWORK_IMPORTS = {"requests", "aiohttp", "urllib", "httpx", "socket", "websockets"}
_FS_IMPORTS = {"os", "shutil", "pathlib", "file_utils"}
_ANDROID_IMPORTS = {"java", "android", "de.robv.android.xposed", "com.exteragram", "org.telegram"}


def _call_name(node: ast.Call) -> str:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        parts: list[str] = [node.func.attr]
        cur = node.func.value
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if isinstance(cur, ast.Name):
            parts.append(cur.id)
        return ".".join(reversed(parts))
    return ""


def analyze_plugin_source(code: str, filename: str = "") -> dict[str, Any]:
    """Statically inspect Python plugin code for metadata, capabilities, and security risks."""
    fallback_id = Path(filename).stem if filename else "custom_plugin"
    metadata = parse_metadata_source(code, fallback_id=fallback_id)
    findings: list[dict[str, Any]] = []
    capabilities: set[str] = set()

    if metadata.get("syntax_error"):
        return {
            "metadata": metadata,
            "capabilities": [],
            "findings": [
                {
                    "severity": "high",
                    "line": 1,
                    "symbol": "SyntaxError",
                    "message": metadata["syntax_error"],
                }
            ],
            "risk_level": "high",
            "has_plugin_class": False,
        }

    tree = ast.parse(code)
    has_plugin_class = False

    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for base in node.bases:
                if (isinstance(base, ast.Name) and base.id == "BasePlugin") or (
                    isinstance(base, ast.Attribute) and base.attr == "BasePlugin"
                ):
                    has_plugin_class = True

        elif isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in _NETWORK_IMPORTS:
                    capabilities.add("network")
                    findings.append(
                        {
                            "severity": "low",
                            "line": node.lineno,
                            "symbol": alias.name,
                            "message": f"Импорт сетевого модуля {alias.name}",
                        }
                    )
                if root in _FS_IMPORTS:
                    capabilities.add("filesystem")
                if alias.name.startswith(tuple(_ANDROID_IMPORTS)):
                    capabilities.add("android_xposed")
                    findings.append(
                        {
                            "severity": "low",
                            "line": node.lineno,
                            "symbol": alias.name,
                            "message": f"Android-зависимость {alias.name} (на ПК работает через compat-заглушки)",
                        }
                    )

        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            root = mod.split(".")[0]
            if root in _NETWORK_IMPORTS:
                capabilities.add("network")
                findings.append(
                    {
                        "severity": "low",
                        "line": node.lineno,
                        "symbol": mod,
                        "message": f"Импорт сетевого модуля {mod}",
                    }
                )
            if root in _FS_IMPORTS:
                capabilities.add("filesystem")
            if mod in ("ui.settings", "ui.bulletin", "ui.alert", "ui"):
                capabilities.add("ui")
            if mod in ("client_utils", "markdown_utils"):
                capabilities.add("messages")
            if mod in ("hook_utils",):
                capabilities.add("hooks")
            if mod.startswith(tuple(_ANDROID_IMPORTS)):
                capabilities.add("android_xposed")
                findings.append(
                    {
                        "severity": "low",
                        "line": node.lineno,
                        "symbol": mod,
                        "message": f"Android-зависимость {mod} (на ПК работает через compat-заглушки)",
                    }
                )

        elif isinstance(node, ast.Call):
            cname = _call_name(node)
            if cname in _HIGH_CALLS:
                findings.append(
                    {
                        "severity": "high",
                        "line": node.lineno,
                        "symbol": cname,
                        "message": _HIGH_CALLS[cname],
                    }
                )
            elif cname in _MEDIUM_CALLS:
                findings.append(
                    {
                        "severity": "medium",
                        "line": node.lineno,
                        "symbol": cname,
                        "message": _MEDIUM_CALLS[cname],
                    }
                )
            if cname.endswith(("add_hook", "add_on_send_message_hook", "hook_method", "hook_all_methods")):
                capabilities.add("hooks")
            if cname.endswith(("send_text", "send_message", "edit_message")):
                capabilities.add("messages")
            if cname.endswith(("show_info", "show_error", "show_success", "add_menu_item")):
                capabilities.add("ui")
            if cname == "open":
                capabilities.add("filesystem")

        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            low = node.value.lower()
            if ".session" in low:
                findings.append(
                    {
                        "severity": "medium",
                        "line": node.lineno,
                        "symbol": node.value[:48],
                        "message": "Упоминание файла сессии Telegram (.session)",
                    }
                )

    if not has_plugin_class:
        findings.append(
            {
                "severity": "medium",
                "line": 1,
                "symbol": "BasePlugin",
                "message": "В файле не найден класс, наследующий BasePlugin",
            }
        )

    severities = {f["severity"] for f in findings}
    if "high" in severities:
        risk_level = "high"
    elif "medium" in severities:
        risk_level = "medium"
    elif "low" in severities:
        risk_level = "low"
    else:
        risk_level = "safe"

    return {
        "metadata": metadata,
        "capabilities": sorted(capabilities),
        "findings": findings,
        "risk_level": risk_level,
        "has_plugin_class": has_plugin_class,
    }
