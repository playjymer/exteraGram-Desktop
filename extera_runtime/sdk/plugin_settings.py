"""Per-plugin persistent settings storage matching exteraGram SDK plugin_settings.pyi."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

_lock = threading.RLock()
_settings_dir: Path = Path("data/plugin_settings")
_cache: dict[str, dict[str, Any]] = {}


def init(plugins_dir_path: str, all_shared_prefs: Any = None) -> None:
    global _settings_dir
    with _lock:
        base = Path(plugins_dir_path).parent if plugins_dir_path else Path("data")
        new_dir = base / "plugin_settings"
        if new_dir != _settings_dir:
            _cache.clear()
        _settings_dir = new_dir
        _settings_dir.mkdir(parents=True, exist_ok=True)


def _file_for(plugin_id: str) -> Path:
    safe = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in plugin_id)
    return _settings_dir / f"{safe}.json"


def _load(plugin_id: str) -> dict[str, Any]:
    if plugin_id in _cache:
        return _cache[plugin_id]
    path = _file_for(plugin_id)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                _cache[plugin_id] = data
                return data
        except Exception:
            pass
    _cache[plugin_id] = {}
    return _cache[plugin_id]


def _save(plugin_id: str) -> None:
    _settings_dir.mkdir(parents=True, exist_ok=True)
    path = _file_for(plugin_id)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(_cache.get(plugin_id, {}), ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def get_setting(plugin_id: str, key: str, default: Any = None) -> Any:
    with _lock:
        return _load(plugin_id).get(key, default)


def set_setting(plugin_id: str, key: str, value: Any) -> None:
    with _lock:
        data = _load(plugin_id)
        data[key] = value
        _save(plugin_id)


def clear_settings(plugin_id: str) -> None:
    with _lock:
        _cache[plugin_id] = {}
        path = _file_for(plugin_id)
        if path.exists():
            try:
                path.unlink()
            except OSError:
                pass


def get_all_settings(plugin_id: str) -> dict[str, Any]:
    with _lock:
        return dict(_load(plugin_id))


def set_all_settings(plugin_id: str, settings: dict[str, Any]) -> None:
    with _lock:
        _cache[plugin_id] = dict(settings)
        _save(plugin_id)
