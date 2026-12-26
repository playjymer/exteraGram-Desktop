"""PluginsManager: native exteraGram .plugin loader, hook dispatcher, watchdog, hot-reloader."""

from __future__ import annotations

import asyncio
import importlib.machinery
import importlib.util
import inspect
import json
import sys
import threading
import traceback
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_SDK_DIR = str(Path(__file__).resolve().parent.parent / "sdk")
if _SDK_DIR not in sys.path:
    sys.path.insert(0, _SDK_DIR)

import plugin_settings
from _bridge import bridge
from _tl_compat import SendMessageParams
from base_plugin import AppEvent, BasePlugin, HookResult, HookStrategy, MenuItemData, MenuItemType
from extera_utils import lifecycle
from extera_utils.metadata_parser import get_metadata
from extera_runtime.plugins.analyzer import analyze_plugin_source

MAX_CONSECUTIVE_FAILURES = 3


@dataclass
class PluginRecord:
    id: str
    path: Path
    metadata: dict[str, Any]
    enabled: bool = True
    loaded: bool = False
    instance: BasePlugin | None = None
    error_message: str | None = None
    traceback: str | None = None
    consecutive_failures: int = 0
    analysis: dict[str, Any] = field(default_factory=dict)
    module_name: str = ""
    _sub_fragments: dict[int, list[Any]] = field(default_factory=dict)

    def to_public_dict(self, pinned_ids: set[str] | None = None) -> dict[str, Any]:
        inst = self.instance
        hooks: list[str] = []
        menu_items: list[dict[str, Any]] = []
        has_settings = False
        if inst is not None:
            if inst._send_message_hook_priority is not None:
                hooks.append("send_message_hook")
            hooks.extend(h["name"] for h in inst._registered_hooks)
            for item_id, item in inst._menu_items.items():
                menu_items.append(
                    {
                        "item_id": item_id,
                        "menu_type": item.menu_type.value,
                        "text": item.text,
                        "subtext": item.subtext or "",
                        "icon": item.icon or "",
                        "priority": item.priority,
                    }
                )
            has_settings = (
                getattr(type(inst), "create_settings", None)
                is not getattr(BasePlugin, "create_settings", None)
                and type(inst).create_settings is not BasePlugin.create_settings
            )
            if "create_settings" in type(inst).__dict__:
                has_settings = True
        return {
            "id": self.id,
            "filename": self.path.name,
            "name": self.metadata.get("name") or self.id,
            "description": self.metadata.get("description") or "",
            "author": self.metadata.get("author") or "Unknown",
            "version": str(self.metadata.get("version") or "1.0.0"),
            "icon": self.metadata.get("icon") or "",
            "min_version": str(self.metadata.get("min_version") or ""),
            "sdk_version": str(self.metadata.get("sdk_version") or ""),
            "requirements": self.metadata.get("requirements") or [],
            "enabled": self.enabled,
            "loaded": self.loaded,
            "error_message": self.error_message,
            "traceback": self.traceback,
            "consecutive_failures": self.consecutive_failures,
            "pinned": self.id in (pinned_ids or set()),
            "has_settings": has_settings,
            "hooks": hooks,
            "menu_items": menu_items,
            "risk_level": self.analysis.get("risk_level", "safe"),
            "capabilities": self.analysis.get("capabilities", []),
        }


class PluginsManager:
    """Manages lifecycle, hooks, UI settings, menus, watchdog, and hot-reload for exteraGram plugins."""

    def __init__(self, plugins_dir: Path, data_dir: Path, config_store: Any) -> None:
        self.plugins_dir = Path(plugins_dir)
        self.data_dir = Path(data_dir)
        self.config_store = config_store
        self.state_path = self.data_dir / "plugins_state.json"
        self.plugins_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        plugin_settings.init(str(self.plugins_dir))

        self._lock = threading.RLock()
        self._records: dict[str, PluginRecord] = {}
        self._state: dict[str, bool] = self._load_state()
        self._logs: deque[dict[str, Any]] = deque(maxlen=600)
        self._watcher_task: asyncio.Task[Any] | None = None
        self._reload_counter = 0

        bridge.bind(
            plugin_manager=self,
            plugins_dir=str(self.plugins_dir),
            data_dir=str(self.data_dir),
            plugin_logs_sink=self.append_log,
        )

    def _load_state(self) -> dict[str, bool]:
        if self.state_path.exists():
            try:
                raw = json.loads(self.state_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    return {str(k): bool(v) for k, v in raw.items()}
            except Exception:
                pass
        return {}

    def _save_state(self) -> None:
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._state, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.state_path)

    def append_log(self, record_dict: dict[str, Any]) -> None:
        self._logs.append(record_dict)

    def get_logs(self, plugin_id: str | None = None) -> list[dict[str, Any]]:
        items = list(self._logs)
        if plugin_id:
            items = [r for r in items if plugin_id.lower() in str(r.get("tag", "")).lower()]
        return items

    def clear_logs(self) -> None:
        self._logs.clear()

    def _notify_changed(self) -> None:
        bridge.emit_event({"type": "plugins_changed", "data": {"plugins": self.list_plugins()}})

    def _engine_active(self) -> bool:
        cfg = self.config_store.get()
        return bool(cfg.pluginsEngine and not cfg.pluginsSafeMode)

    def discover_and_load_all(self) -> list[dict[str, Any]]:
        with self._lock:
            self.unload_all(notify=False)
            files = sorted(
                [p for p in self.plugins_dir.iterdir() if p.is_file() and p.suffix.lower() in (".plugin", ".py")],
                key=lambda x: x.name.lower(),
            )
            for fp in files:
                self._register_and_maybe_load(fp)
        self._notify_changed()
        return self.list_plugins()

    def _register_and_maybe_load(self, fp: Path) -> PluginRecord:
        code = fp.read_text(encoding="utf-8", errors="replace")
        meta = get_metadata(fp)
        pid = str(meta.get("id") or fp.stem).strip()
        analysis = analyze_plugin_source(code, fp.name)
        enabled = self._state.get(pid, True)
        rec = PluginRecord(
            id=pid,
            path=fp,
            metadata=meta,
            enabled=enabled,
            analysis=analysis,
        )
        self._records[pid] = rec
        if enabled and self._engine_active():
            self._load_record(rec)
        return rec

    def _load_record(self, rec: PluginRecord) -> None:
        self._unload_record(rec)
        if not self._engine_active():
            rec.error_message = None
            return
        if rec.metadata.get("syntax_error"):
            rec.error_message = f"Синтаксическая ошибка: {rec.metadata['syntax_error']}"
            rec.loaded = False
            return

        self._reload_counter += 1
        mod_name = f"extera_loaded_plugin_{rec.id}_{self._reload_counter}".replace("-", "_")
        rec.module_name = mod_name
        try:
            lifecycle.begin(rec.id)
            loader = importlib.machinery.SourceFileLoader(mod_name, str(rec.path))
            spec = importlib.util.spec_from_loader(mod_name, loader)
            if spec is None or spec.loader is None:
                raise RuntimeError(f"Не удалось создать spec для {rec.path.name}")
            module = importlib.util.module_from_spec(spec)
            sys.modules[mod_name] = module
            spec.loader.exec_module(module)

            allowed_modules = {mod_name, getattr(module, "__name__", None)}
            plugin_cls: type[BasePlugin] | None = None
            for _, obj in inspect.getmembers(module, inspect.isclass):
                if (
                    obj is not BasePlugin
                    and issubclass(obj, BasePlugin)
                    and obj.__module__ in allowed_modules
                ):
                    plugin_cls = obj
                    break
            if plugin_cls is None:
                raise RuntimeError("В файле не найден класс-наследник BasePlugin")

            inst = plugin_cls()
            inst.id = rec.id
            inst.name = str(rec.metadata.get("name") or rec.id)
            inst.description = str(rec.metadata.get("description") or "")
            inst.author = str(rec.metadata.get("author") or "Unknown")
            inst.version = str(rec.metadata.get("version") or "1.0.0")
            inst.icon = rec.metadata.get("icon") or None
            inst.min_version = str(rec.metadata.get("min_version") or "")
            inst.requirements = list(rec.metadata.get("requirements") or [])
            inst.enabled = True
            inst.initialized = True
            inst.error_message = None

            rec.instance = inst
            rec.error_message = None
            rec.traceback = None
            rec.consecutive_failures = 0

            inst.on_plugin_load()
            rec.loaded = True
            self.append_log(
                {
                    "level": "INFO",
                    "tag": "PluginsManager",
                    "message": f"Плагин загружен: {inst.name} v{inst.version} ({rec.id})",
                    "location": None,
                    "traceback": None,
                    "created": asyncio.get_event_loop().time() if _has_running_loop() else 0.0,
                    "text": f"[INFO] [PluginsManager]: Плагин загружен: {inst.name} v{inst.version}",
                }
            )
        except Exception as exc:
            tb = traceback.format_exc()
            rec.loaded = False
            rec.instance = None
            rec.error_message = f"{exc.__class__.__name__}: {exc}"
            rec.traceback = tb
            sys.modules.pop(mod_name, None)
            lifecycle.stop(rec.id)
            self.append_log(
                {
                    "level": "ERROR",
                    "tag": rec.id,
                    "message": rec.error_message,
                    "location": None,
                    "traceback": tb,
                    "created": 0.0,
                    "text": f"[ERROR] [{rec.id}]: {rec.error_message}\n{tb}",
                }
            )

    def _unload_record(self, rec: PluginRecord) -> None:
        inst = rec.instance
        if inst is not None:
            try:
                inst.on_plugin_unload()
            except Exception:
                pass
            try:
                inst._run_cleanups()
            except Exception:
                pass
            inst.enabled = False
            inst.initialized = False
        lifecycle.stop(rec.id)
        if rec.module_name:
            sys.modules.pop(rec.module_name, None)
            rec.module_name = ""
        rec.instance = None
        rec.loaded = False
        rec._sub_fragments.clear()

    def unload_all(self, notify: bool = True) -> None:
        with self._lock:
            for rec in list(self._records.values()):
                self._unload_record(rec)
            self._records.clear()
        if notify:
            self._notify_changed()

    def sync_engine_state(self) -> None:
        """Apply pluginsEngine / pluginsSafeMode config changes cleanly."""
        with self._lock:
            if not self._engine_active():
                for rec in self._records.values():
                    self._unload_record(rec)
            else:
                for rec in self._records.values():
                    if rec.enabled and not rec.loaded:
                        self._load_record(rec)
        self._notify_changed()

    def list_plugins(self) -> list[dict[str, Any]]:
        cfg = self.config_store.get()
        pinned = set(cfg.pinnedPlugins or [])
        with self._lock:
            items = [r.to_public_dict(pinned) for r in self._records.values()]
        items.sort(key=lambda x: (not x["pinned"], not x["enabled"], x["name"].lower()))
        return items

    def get_record(self, plugin_id: str) -> PluginRecord | None:
        with self._lock:
            return self._records.get(plugin_id)

    def _record_failure(self, rec: PluginRecord, exc: Exception, context: str) -> None:
        tb = traceback.format_exc()
        rec.consecutive_failures += 1
        rec.error_message = f"{context}: {exc.__class__.__name__}: {exc}"
        rec.traceback = tb
        self.append_log(
            {
                "level": "ERROR",
                "tag": rec.id,
                "message": rec.error_message,
                "location": None,
                "traceback": tb,
                "created": 0.0,
                "text": f"[ERROR] [{rec.id}]: {rec.error_message}\n{tb}",
            }
        )
        if rec.consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
            rec.enabled = False
            self._state[rec.id] = False
            self._save_state()
            self._unload_record(rec)
            bridge.emit_event(
                {
                    "type": "bulletin",
                    "data": {
                        "id": f"crash_{rec.id}",
                        "kind": "error",
                        "message": f"Watchdog отключил плагин «{rec.metadata.get('name', rec.id)}» после {MAX_CONSECUTIVE_FAILURES} ошибок",
                        "duration": 5000,
                    },
                }
            )
            self._notify_changed()

    def set_enabled(self, plugin_id: str, enabled: bool) -> dict[str, Any]:
        with self._lock:
            rec = self._records.get(plugin_id)
            if rec is None:
                raise KeyError(f"Plugin not found: {plugin_id}")
            rec.enabled = bool(enabled)
            self._state[plugin_id] = rec.enabled
            self._save_state()
            if rec.enabled and self._engine_active():
                self._load_record(rec)
            else:
                self._unload_record(rec)
            cfg = self.config_store.get()
            out = rec.to_public_dict(set(cfg.pinnedPlugins or []))
        self._notify_changed()
        return out

    def reload_plugin(self, plugin_id: str) -> dict[str, Any]:
        with self._lock:
            rec = self._records.get(plugin_id)
            if rec is None:
                raise KeyError(f"Plugin not found: {plugin_id}")
            code = rec.path.read_text(encoding="utf-8", errors="replace")
            rec.metadata = get_metadata(rec.path)
            rec.analysis = analyze_plugin_source(code, rec.path.name)
            rec.consecutive_failures = 0
            rec.error_message = None
            rec.traceback = None
            if rec.enabled and self._engine_active():
                self._load_record(rec)
            else:
                self._unload_record(rec)
            cfg = self.config_store.get()
            out = rec.to_public_dict(set(cfg.pinnedPlugins or []))
        self._notify_changed()
        return out

    def install_plugin_source(self, filename: str, code: str, enable: bool = True) -> dict[str, Any]:
        safe_name = Path(filename or "plugin.plugin").name
        if not safe_name.lower().endswith((".plugin", ".py")):
            safe_name += ".plugin"
        target = self.plugins_dir / safe_name
        target.write_text(code, encoding="utf-8")
        meta = get_metadata(target)
        pid = str(meta.get("id") or target.stem).strip()
        with self._lock:
            # Remove older record pointing to same id if filename changed
            old = self._records.pop(pid, None)
            if old is not None:
                self._unload_record(old)
            self._state[pid] = bool(enable)
            self._save_state()
            rec = self._register_and_maybe_load(target)
            cfg = self.config_store.get()
            out = rec.to_public_dict(set(cfg.pinnedPlugins or []))
        self._notify_changed()
        return out

    def get_plugin_code(self, plugin_id: str) -> dict[str, Any]:
        rec = self.get_record(plugin_id)
        if rec is None:
            raise KeyError(f"Plugin not found: {plugin_id}")
        return {
            "id": rec.id,
            "filename": rec.path.name,
            "code": rec.path.read_text(encoding="utf-8", errors="replace"),
        }

    def update_plugin_code(self, plugin_id: str, code: str) -> dict[str, Any]:
        rec = self.get_record(plugin_id)
        if rec is None:
            raise KeyError(f"Plugin not found: {plugin_id}")
        rec.path.write_text(code, encoding="utf-8")
        return self.reload_plugin(plugin_id)

    def delete_plugin(self, plugin_id: str) -> bool:
        with self._lock:
            rec = self._records.pop(plugin_id, None)
            if rec is None:
                return False
            self._unload_record(rec)
            self._state.pop(plugin_id, None)
            self._save_state()
            if rec.path.exists():
                try:
                    rec.path.unlink()
                except OSError:
                    pass
        self._notify_changed()
        return True

    def notify_app_event(self, event: AppEvent) -> None:
        with self._lock:
            recs = [r for r in self._records.values() if r.loaded and r.instance is not None]
        for rec in recs:
            try:
                rec.instance.on_app_event(event)  # type: ignore[union-attr]
            except Exception as exc:
                self._record_failure(rec, exc, f"on_app_event({event.value})")

    # --- Hooks dispatchers ---

    def dispatch_send_message(self, account: int, params: SendMessageParams) -> HookResult:
        with self._lock:
            candidates = [
                r
                for r in self._records.values()
                if r.loaded and r.instance is not None and r.instance._send_message_hook_priority is not None
            ]
        candidates.sort(key=lambda r: r.instance._send_message_hook_priority or 0, reverse=True)  # type: ignore[union-attr]
        cur_params = params
        modified = False
        for rec in candidates:
            try:
                res = rec.instance.on_send_message_hook(account, cur_params)  # type: ignore[union-attr]
                rec.consecutive_failures = 0
                if res is None:
                    continue
                if res.strategy == HookStrategy.CANCEL:
                    return res
                if res.strategy in (HookStrategy.MODIFY, HookStrategy.MODIFY_FINAL):
                    if res.params is not None:
                        cur_params = res.params
                    modified = True
                    if res.strategy == HookStrategy.MODIFY_FINAL:
                        return HookResult(strategy=HookStrategy.MODIFY_FINAL, params=cur_params)
            except Exception as exc:
                self._record_failure(rec, exc, "on_send_message_hook")
        return HookResult(strategy=HookStrategy.MODIFY if modified else HookStrategy.DEFAULT, params=cur_params)

    def _matching_hook_records(self, event_name: str) -> list[PluginRecord]:
        with self._lock:
            matched: list[tuple[int, PluginRecord]] = []
            for rec in self._records.values():
                if not rec.loaded or rec.instance is None:
                    continue
                for h in rec.instance._registered_hooks:
                    name = h["name"]
                    if (h["match_substring"] and name in event_name) or (name == event_name):
                        matched.append((int(h["priority"]), rec))
                        break
        matched.sort(key=lambda pair: pair[0], reverse=True)
        return [r for _, r in matched]

    def dispatch_pre_request(self, request_name: str, account: int, request: Any) -> HookResult:
        cur = request
        modified = False
        for rec in self._matching_hook_records(request_name):
            try:
                res = rec.instance.pre_request_hook(request_name, account, cur)  # type: ignore[union-attr]
                rec.consecutive_failures = 0
                if res is None:
                    continue
                if res.strategy == HookStrategy.CANCEL:
                    return res
                if res.strategy in (HookStrategy.MODIFY, HookStrategy.MODIFY_FINAL):
                    if res.request is not None:
                        cur = res.request
                    modified = True
                    if res.strategy == HookStrategy.MODIFY_FINAL:
                        return HookResult(strategy=HookStrategy.MODIFY_FINAL, request=cur)
            except Exception as exc:
                self._record_failure(rec, exc, f"pre_request_hook({request_name})")
        return HookResult(strategy=HookStrategy.MODIFY if modified else HookStrategy.DEFAULT, request=cur)

    def dispatch_post_request(
        self, request_name: str, account: int, response: Any, error: Any = None
    ) -> HookResult:
        cur_resp = response
        cur_err = error
        modified = False
        for rec in self._matching_hook_records(request_name):
            try:
                res = rec.instance.post_request_hook(request_name, account, cur_resp, cur_err)  # type: ignore[union-attr]
                rec.consecutive_failures = 0
                if res is None:
                    continue
                if res.strategy == HookStrategy.CANCEL:
                    return res
                if res.strategy in (HookStrategy.MODIFY, HookStrategy.MODIFY_FINAL):
                    if res.response is not None:
                        cur_resp = res.response
                    if res.error is not None:
                        cur_err = res.error
                    modified = True
            except Exception as exc:
                self._record_failure(rec, exc, f"post_request_hook({request_name})")
        return HookResult(
            strategy=HookStrategy.MODIFY if modified else HookStrategy.DEFAULT,
            response=cur_resp,
            error=cur_err,
        )

    def dispatch_update(self, update_name: str, account: int, update: Any) -> HookResult:
        cur = update
        modified = False
        for rec in self._matching_hook_records(update_name):
            try:
                res = rec.instance.on_update_hook(update_name, account, cur)  # type: ignore[union-attr]
                rec.consecutive_failures = 0
                if res is None:
                    continue
                if res.strategy == HookStrategy.CANCEL:
                    return res
                if res.strategy in (HookStrategy.MODIFY, HookStrategy.MODIFY_FINAL):
                    if res.update is not None:
                        cur = res.update
                    modified = True
            except Exception as exc:
                self._record_failure(rec, exc, f"on_update_hook({update_name})")
        return HookResult(strategy=HookStrategy.MODIFY if modified else HookStrategy.DEFAULT, update=cur)

    # --- Settings serialization & actions ---

    def _get_settings_list(self, rec: PluginRecord, sub_fragment_index: int | None = None) -> list[Any]:
        if rec.instance is None:
            return []
        if sub_fragment_index is not None:
            return rec._sub_fragments.get(sub_fragment_index, [])
        items = rec.instance.create_settings() or []
        return list(items)

    def serialize_settings(self, plugin_id: str, sub_fragment_index: int | None = None) -> list[dict[str, Any]]:
        rec = self.get_record(plugin_id)
        if rec is None or rec.instance is None:
            return []
        try:
            raw_items = self._get_settings_list(rec, sub_fragment_index)
        except Exception as exc:
            self._record_failure(rec, exc, "create_settings")
            return []

        serialized: list[dict[str, Any]] = []
        for idx, item in enumerate(raw_items):
            t = getattr(item, "type", "text")
            entry: dict[str, Any] = {
                "index": idx,
                "type": t,
                "text": getattr(item, "text", ""),
                "subtext": getattr(item, "subtext", ""),
                "icon": getattr(item, "icon", ""),
                "key": getattr(item, "key", None),
                "default": getattr(item, "default", None),
                "accent": bool(getattr(item, "accent", False)),
                "red": bool(getattr(item, "red", False)),
                "items": list(getattr(item, "items", []) or []),
                "hint": getattr(item, "hint", ""),
                "multiline": bool(getattr(item, "multiline", False)),
                "max_length": int(getattr(item, "max_length", 0) or 0),
                "mask": getattr(item, "mask", ""),
                "has_on_click": callable(getattr(item, "on_click", None)),
                "has_sub_fragment": callable(getattr(item, "create_sub_fragment", None)),
            }
            if entry["key"]:
                entry["value"] = rec.instance.get_setting(entry["key"], entry["default"])
            if callable(getattr(item, "create_sub_fragment", None)):
                try:
                    rec._sub_fragments[idx] = list(item.create_sub_fragment() or [])
                except Exception:
                    rec._sub_fragments[idx] = []
            serialized.append(entry)
        return serialized

    def handle_setting_change(self, plugin_id: str, key: str, value: Any) -> dict[str, Any]:
        rec = self.get_record(plugin_id)
        if rec is None or rec.instance is None:
            raise KeyError(f"Plugin not active: {plugin_id}")
        rec.instance.set_setting(key, value)
        # Invoke on_change callback if declared on matching item
        for item in self._get_settings_list(rec):
            if getattr(item, "key", None) == key:
                cb = getattr(item, "on_change", None)
                if callable(cb):
                    try:
                        cb(value)
                    except Exception as exc:
                        self._record_failure(rec, exc, f"on_change({key})")
                break
        return {"ok": True, "key": key, "value": rec.instance.get_setting(key, value)}

    def handle_setting_click(
        self, plugin_id: str, item_index: int, sub_fragment_index: int | None = None
    ) -> dict[str, Any]:
        rec = self.get_record(plugin_id)
        if rec is None or rec.instance is None:
            raise KeyError(f"Plugin not active: {plugin_id}")
        items = self._get_settings_list(rec, sub_fragment_index)
        if 0 <= item_index < len(items):
            item = items[item_index]
            cb = getattr(item, "on_click", None)
            if callable(cb):
                try:
                    cb(None)
                except Exception as exc:
                    self._record_failure(rec, exc, "setting.on_click")
                    raise
        return {"ok": True}

    def export_all_settings(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        with self._lock:
            for pid in self._records:
                out[pid] = plugin_settings.get_all_settings(pid)
        return out

    def import_all_settings(self, settings_map: dict[str, dict[str, Any]]) -> None:
        for pid, data in settings_map.items():
            if isinstance(data, dict):
                plugin_settings.set_all_settings(pid, data)

    # --- Menu items ---

    def get_menu_items(self, menu_type: str | None = None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        with self._lock:
            for rec in self._records.values():
                if not rec.loaded or rec.instance is None:
                    continue
                for item_id, item in rec.instance._menu_items.items():
                    if menu_type and item.menu_type.value != menu_type:
                        continue
                    out.append(
                        {
                            "item_id": item_id,
                            "plugin_id": rec.id,
                            "plugin_name": rec.metadata.get("name", rec.id),
                            "menu_type": item.menu_type.value,
                            "text": item.text,
                            "subtext": item.subtext or "",
                            "icon": item.icon or "",
                            "priority": item.priority,
                        }
                    )
        out.sort(key=lambda x: x["priority"], reverse=True)
        return out

    def invoke_menu_item(self, item_id: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
        ctx = dict(context or {})
        with self._lock:
            for rec in self._records.values():
                if rec.loaded and rec.instance is not None and item_id in rec.instance._menu_items:
                    item: MenuItemData = rec.instance._menu_items[item_id]
                    try:
                        item.on_click(ctx)
                        rec.consecutive_failures = 0
                        return {"ok": True, "plugin_id": rec.id, "item_id": item_id}
                    except Exception as exc:
                        self._record_failure(rec, exc, f"menu_item({item_id})")
                        return {"ok": False, "error": str(exc)}
        raise KeyError(f"Menu item not found: {item_id}")

    def get_hooks_overview(self) -> dict[str, Any]:
        hooks: list[dict[str, Any]] = []
        with self._lock:
            for rec in self._records.values():
                if not rec.loaded or rec.instance is None:
                    continue
                if rec.instance._send_message_hook_priority is not None:
                    hooks.append(
                        {
                            "plugin_id": rec.id,
                            "plugin_name": rec.metadata.get("name", rec.id),
                            "hook_name": "send_message_hook",
                            "match_substring": False,
                            "priority": rec.instance._send_message_hook_priority,
                        }
                    )
                for h in rec.instance._registered_hooks:
                    hooks.append(
                        {
                            "plugin_id": rec.id,
                            "plugin_name": rec.metadata.get("name", rec.id),
                            "hook_name": h["name"],
                            "match_substring": h["match_substring"],
                            "priority": h["priority"],
                        }
                    )
        return {"hooks": hooks, "menu_items": self.get_menu_items()}

    # --- Hot Reload Watcher ---

    async def start_watcher(self) -> None:
        if self._watcher_task is not None:
            return
        self._watcher_task = asyncio.create_task(self._watch_loop())

    async def stop_watcher(self) -> None:
        if self._watcher_task is not None:
            self._watcher_task.cancel()
            try:
                await self._watcher_task
            except asyncio.CancelledError:
                pass
            self._watcher_task = None

    async def _watch_loop(self) -> None:
        try:
            from watchfiles import awatch

            async for changes in awatch(self.plugins_dir):
                if not self.config_store.get().pluginsDevMode:
                    continue
                changed_files = {
                    Path(path)
                    for _, path in changes
                    if Path(path).suffix.lower() in (".plugin", ".py")
                }
                if not changed_files:
                    continue
                for fp in changed_files:
                    if not fp.exists():
                        continue
                    try:
                        meta = get_metadata(fp)
                        pid = str(meta.get("id") or fp.stem)
                        if self.get_record(pid) is not None:
                            self.reload_plugin(pid)
                        else:
                            with self._lock:
                                self._register_and_maybe_load(fp)
                            self._notify_changed()
                        bridge.emit_event(
                            {
                                "type": "bulletin",
                                "data": {
                                    "id": f"reload_{pid}",
                                    "kind": "info",
                                    "message": f"Hot-reload: {fp.name}",
                                    "duration": 1800,
                                },
                            }
                        )
                    except Exception:
                        pass
        except asyncio.CancelledError:
            return
        except Exception:
            return


def _has_running_loop() -> bool:
    try:
        asyncio.get_running_loop()
        return True
    except RuntimeError:
        return False
