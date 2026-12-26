"""Pure-stdlib NDJSON stdio IPC bridge hosting the exteraGram Python Plugin SDK 1.4.6.5."""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any

_ROOT_DIR = Path(__file__).resolve().parent.parent
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))

_SDK_DIR = str(_ROOT_DIR / "extera_runtime" / "sdk")
if _SDK_DIR not in sys.path:
    sys.path.insert(0, _SDK_DIR)

from _bridge import bridge
from _tl_compat import SendMessageParams, TLRPC
from base_plugin import HookStrategy
from extera_runtime import APP_VERSION, APP_VERSION_CODE, PC_VERSION, SDK_VERSION, TDESKTOP_VERSION
from extera_runtime.config_store import ConfigStore
from extera_runtime.plugins.analyzer import analyze_plugin_source
from extera_runtime.plugins.manager import PluginsManager
from extera_runtime.services.exporter import export_chat
from extera_runtime.services.inline_results import evaluate_inline
from extera_runtime.services.regdate import estimate_regdate
from extera_runtime.services.translator import translate_text


def _build_tl_obj(name: str, data: dict[str, Any]) -> Any:
    cls = getattr(TLRPC, name, None)
    if cls is not None:
        return cls(**data)
    return data


def _copy_default_plugins(default_dir: Path | None, plugins_dir: Path) -> None:
    if not default_dir or not default_dir.is_dir():
        return
    plugins_dir.mkdir(parents=True, exist_ok=True)
    existing = [p for p in plugins_dir.iterdir() if p.is_file() and p.suffix.lower() in (".plugin", ".py")]
    if existing:
        return
    for src in sorted(default_dir.glob("*.plugin")):
        dst = plugins_dir / src.name
        if not dst.exists():
            try:
                shutil.copy2(src, dst)
            except OSError:
                pass


class StdioRuntime:
    def __init__(
        self,
        data_dir: Path,
        plugins_dir: Path,
        default_plugins_dir: Path | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.plugins_dir = Path(plugins_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.plugins_dir.mkdir(parents=True, exist_ok=True)
        _copy_default_plugins(default_plugins_dir, self.plugins_dir)

        self._write_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._poll_thread: threading.Thread | None = None
        self._file_mtimes: dict[Path, float] = {}

        # Dedicated background asyncio loop for plugin coroutines / translator / inline eval
        self._loop = asyncio.new_event_loop()
        self._loop_thread = threading.Thread(target=self._run_loop, name="extera-async", daemon=True)
        self._loop_thread.start()

        self.config_store = ConfigStore(self.data_dir / "exteraconfig.json")
        self.plugins = PluginsManager(self.plugins_dir, self.data_dir, self.config_store)

        bridge.bind(
            loop=self._loop,
            event_emitter=self.emit_event,
        )
        self.plugins.discover_and_load_all()
        self._snapshot_mtimes()
        self._start_polling_watcher()

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _write_json_line(self, payload: dict[str, Any]) -> None:
        line = json.dumps(payload, ensure_ascii=False, default=str)
        with self._write_lock:
            sys.stdout.write(line + "\n")
            sys.stdout.flush()

    def emit_event(self, event: dict[str, Any]) -> None:
        ev_type = str(event.get("type") or "event")
        data = event.get("data")
        self._write_json_line({"event": ev_type, "data": data})

    def _snapshot_mtimes(self) -> None:
        snap: dict[Path, float] = {}
        try:
            for fp in self.plugins_dir.iterdir():
                if fp.is_file() and fp.suffix.lower() in (".plugin", ".py"):
                    try:
                        snap[fp] = fp.stat().st_mtime
                    except OSError:
                        pass
        except OSError:
            pass
        self._file_mtimes = snap

    def _start_polling_watcher(self) -> None:
        def _loop() -> None:
            while not self._stop_event.wait(1.5):
                try:
                    if not self.config_store.get().pluginsDevMode:
                        continue
                    current: dict[Path, float] = {}
                    for fp in self.plugins_dir.iterdir():
                        if fp.is_file() and fp.suffix.lower() in (".plugin", ".py"):
                            try:
                                current[fp] = fp.stat().st_mtime
                            except OSError:
                                pass
                    for fp, mtime in current.items():
                        prev = self._file_mtimes.get(fp)
                        if prev is not None and mtime != prev:
                            try:
                                meta = self.plugins.get_record(fp.stem)
                                if meta is not None:
                                    self.plugins.reload_plugin(meta.id)
                                else:
                                    self.plugins.discover_and_load_all()
                                self.emit_event(
                                    {
                                        "type": "bulletin",
                                        "data": {
                                            "id": f"reload_{fp.stem}",
                                            "kind": "info",
                                            "message": f"Hot-reload: {fp.name}",
                                            "duration": 1800,
                                        },
                                    }
                                )
                            except Exception:
                                pass
                    self._file_mtimes = current
                except Exception:
                    pass

        self._poll_thread = threading.Thread(target=_loop, name="extera-watch", daemon=True)
        self._poll_thread.start()

    def _run_coro(self, coro: Any, timeout: float = 10.0) -> Any:
        fut = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return fut.result(timeout=timeout)

    def handle(self, method: str, params: dict[str, Any]) -> Any:
        if method == "ping":
            return {
                "ok": True,
                "app": "exteraGram PC",
                "app_version": APP_VERSION,
                "app_version_code": APP_VERSION_CODE,
                "tdesktop_version": TDESKTOP_VERSION,
                "pc_version": PC_VERSION,
                "sdk_version": SDK_VERSION,
                "mode": "tdesktop-qt6-stdio",
                "plugins_loaded": sum(1 for p in self.plugins.list_plugins() if p["loaded"]),
                "plugins_total": len(self.plugins.list_plugins()),
            }

        if method == "get_config":
            return self.config_store.get_dict()

        if method == "patch_config":
            cfg = self.config_store.update(params)
            if any(k in params for k in ("pluginsEngine", "pluginsSafeMode")):
                self.plugins.sync_engine_state()
            return cfg.model_dump()

        if method == "reset_config":
            cfg = self.config_store.reset()
            self.plugins.sync_engine_state()
            return cfg.model_dump()

        if method == "export_backup":
            return self.config_store.export_backup(self.plugins.export_all_settings())

        if method == "restore_backup":
            cfg, p_settings = self.config_store.import_backup(params)
            if p_settings:
                self.plugins.import_all_settings(p_settings)
            self.plugins.sync_engine_state()
            return {"ok": True, "config": cfg.model_dump()}

        if method == "dispatch_send_message":
            msg = str(params.get("message", ""))
            send_params = SendMessageParams(
                message=msg,
                peer=str(params.get("peer", "")),
                replyToMsg=params.get("reply_to"),
                silent=bool(params.get("silent", False)),
            )
            res = self.plugins.dispatch_send_message(int(params.get("account", 0)), send_params)
            if res.strategy == HookStrategy.CANCEL:
                return {"strategy": "CANCEL", "cancelled": True, "modified": False, "message": msg}
            out_params = res.params if res.params is not None else send_params
            out_msg = str(getattr(out_params, "message", msg))
            return {
                "strategy": res.strategy.value,
                "cancelled": False,
                "modified": res.strategy in (HookStrategy.MODIFY, HookStrategy.MODIFY_FINAL) or out_msg != msg,
                "message": out_msg,
            }

        if method == "dispatch_pre_request":
            req_name = str(params.get("request_name", ""))
            aliases = list(params.get("tl_aliases") or [])
            account = int(params.get("account", 0))
            cur_req: Any = dict(params.get("request") or {})
            modified = False
            seen: set[str] = set()
            for name in [req_name, *aliases]:
                if not name or name in seen:
                    continue
                seen.add(name)
                tl_obj = _build_tl_obj(name, cur_req if isinstance(cur_req, dict) else {})
                res = self.plugins.dispatch_pre_request(name, account, tl_obj)
                if res.strategy == HookStrategy.CANCEL:
                    return {"strategy": "CANCEL", "cancelled": True, "matched_hook": name, "request": cur_req}
                if res.strategy in (HookStrategy.MODIFY, HookStrategy.MODIFY_FINAL):
                    modified = True
                    if hasattr(res.request, "to_dict"):
                        cur_req = res.request.to_dict()
                    elif isinstance(res.request, dict):
                        cur_req = res.request
                    if res.strategy == HookStrategy.MODIFY_FINAL:
                        return {"strategy": "MODIFY_FINAL", "cancelled": False, "matched_hook": name, "request": cur_req}
            return {"strategy": "MODIFY" if modified else "DEFAULT", "cancelled": False, "request": cur_req}

        if method == "dispatch_post_request":
            req_name = str(params.get("request_name", ""))
            aliases = list(params.get("tl_aliases") or [])
            account = int(params.get("account", 0))
            cur_resp = params.get("response")
            cur_err = params.get("error")
            modified = False
            seen = set()
            for name in [req_name, *aliases]:
                if not name or name in seen:
                    continue
                seen.add(name)
                res = self.plugins.dispatch_post_request(name, account, cur_resp, cur_err)
                if res.strategy == HookStrategy.CANCEL:
                    return {"strategy": "CANCEL", "response": cur_resp, "error": cur_err}
                if res.strategy in (HookStrategy.MODIFY, HookStrategy.MODIFY_FINAL):
                    modified = True
                    cur_resp = res.response
                    cur_err = res.error
            return {"strategy": "MODIFY" if modified else "DEFAULT", "response": cur_resp, "error": cur_err}

        if method == "dispatch_update":
            upd_name = str(params.get("update_name", ""))
            aliases = list(params.get("tl_aliases") or [])
            account = int(params.get("account", 0))
            cur_upd: Any = dict(params.get("update") or {})
            preserve = False
            cancelled = False
            modified = False
            seen = set()
            for name in [upd_name, *aliases]:
                if not name or name in seen:
                    continue
                seen.add(name)
                res = self.plugins.dispatch_update(name, account, cur_upd)
                if res.strategy == HookStrategy.CANCEL:
                    cancelled = True
                    preserve = True
                    break
                if res.strategy in (HookStrategy.MODIFY, HookStrategy.MODIFY_FINAL):
                    modified = True
                    if isinstance(res.update, dict):
                        cur_upd = res.update
                        if cur_upd.get("preserve"):
                            preserve = True
            return {
                "strategy": "CANCEL" if cancelled else ("MODIFY" if modified else "DEFAULT"),
                "cancelled": cancelled,
                "preserve": preserve,
                "update": cur_upd,
            }

        if method == "get_plugins":
            return {"plugins": self.plugins.list_plugins()}

        if method == "toggle_plugin":
            plugin = self.plugins.set_enabled(str(params["id"]), bool(params["enabled"]))
            return {"ok": True, "plugin": plugin}

        if method == "reload_plugin":
            plugin = self.plugins.reload_plugin(str(params["id"]))
            return {"ok": True, "plugin": plugin}

        if method == "reload_all":
            plugins = self.plugins.discover_and_load_all()
            self._snapshot_mtimes()
            return {"ok": True, "plugins": plugins}

        if method == "analyze_plugin":
            return analyze_plugin_source(str(params.get("code", "")), str(params.get("filename", "custom.plugin")))

        if method == "install_plugin":
            plugin = self.plugins.install_plugin_source(
                str(params.get("filename", "custom.plugin")),
                str(params.get("code", "")),
                enable=bool(params.get("enable", True)),
            )
            self._snapshot_mtimes()
            return {"ok": True, "plugin": plugin}

        if method == "delete_plugin":
            ok = self.plugins.delete_plugin(str(params["id"]))
            self._snapshot_mtimes()
            return {"ok": ok}

        if method == "get_code":
            return self.plugins.get_plugin_code(str(params["id"]))

        if method == "update_code":
            plugin = self.plugins.update_plugin_code(str(params["id"]), str(params.get("code", "")))
            self._snapshot_mtimes()
            return {"ok": True, "plugin": plugin}

        if method == "get_settings":
            sub = params.get("sub")
            sub_idx = int(sub) if sub is not None else None
            return {"items": self.plugins.serialize_settings(str(params["id"]), sub_idx)}

        if method == "change_setting":
            return self.plugins.handle_setting_change(str(params["id"]), str(params["key"]), params.get("value"))

        if method == "click_setting":
            sub = params.get("sub")
            sub_idx = int(sub) if sub is not None else None
            return self.plugins.handle_setting_click(str(params["id"]), int(params["index"]), sub_idx)

        if method == "get_menu_items":
            mt = params.get("menu_type")
            return {"items": self.plugins.get_menu_items(str(mt) if mt else None)}

        if method == "invoke_menu_item":
            return self.plugins.invoke_menu_item(str(params["item_id"]), params.get("context") or {})

        if method == "invoke_callback":
            bridge.invoke_callback(str(params["callback_id"]))
            return {"ok": True}

        if method == "dialog_action":
            dlg = bridge.get_dialog(str(params["dialog_id"]))
            if dlg is None:
                return {"ok": True, "missing": True}
            dlg.handle_action(str(params.get("action", "dismiss")), params.get("value"))
            return {"ok": True}

        if method == "get_logs":
            pid = params.get("plugin_id")
            return {"logs": self.plugins.get_logs(str(pid) if pid else None)}

        if method == "clear_logs":
            self.plugins.clear_logs()
            return {"ok": True}

        if method == "get_hooks":
            return self.plugins.get_hooks_overview()

        if method == "evaluate_inline":
            items = self._run_coro(evaluate_inline(str(params.get("text", "")), self.config_store.get()), timeout=6.0)
            return {"items": items}

        if method == "translate_text":
            cfg = self.config_store.get()
            target = str(params.get("target_lang") or cfg.targetLang or "ru")
            provider = int(params.get("provider", cfg.translationProvider))
            return self._run_coro(translate_text(str(params.get("text", "")), target, provider), timeout=10.0)

        if method == "get_regdate":
            try:
                uid = int(params.get("peer_id", 0))
            except (TypeError, ValueError):
                return {"date_label": "—", "precision": "unknown", "dc_hint": 2}
            return estimate_regdate(uid)

        if method == "export_messages":
            fp, _ = export_chat(
                dict(params.get("chat_meta") or {}),
                list(params.get("messages") or []),
                str(params.get("format", "html")),
                self.config_store.get(),
                base_dir=self.data_dir,
            )
            return {"ok": True, "path": fp}

        if method == "shutdown":
            self._stop_event.set()
            return {"ok": True}

        raise ValueError(f"Unknown RPC method: {method}")

    def serve_forever(self) -> None:
        self._write_json_line(
            {
                "event": "ready",
                "data": {
                    "app_version": APP_VERSION,
                    "sdk_version": SDK_VERSION,
                    "tdesktop_version": TDESKTOP_VERSION,
                    "plugins_loaded": sum(1 for p in self.plugins.list_plugins() if p["loaded"]),
                    "plugins_total": len(self.plugins.list_plugins()),
                },
            }
        )
        try:
            for raw_line in sys.stdin:
                line = raw_line.strip()
                if not line:
                    continue
                req_id: Any = None
                try:
                    req = json.loads(line)
                    req_id = req.get("id")
                    method = str(req.get("method") or "")
                    params = req.get("params") or {}
                    if not isinstance(params, dict):
                        params = {}
                    result = self.handle(method, params)
                    self._write_json_line({"id": req_id, "ok": True, "result": result})
                    if method == "shutdown":
                        break
                except Exception as exc:
                    self._write_json_line(
                        {
                            "id": req_id,
                            "ok": False,
                            "error": f"{exc.__class__.__name__}: {exc}",
                            "traceback": traceback.format_exc(),
                        }
                    )
        finally:
            self.shutdown()

    def shutdown(self) -> None:
        self._stop_event.set()
        try:
            self.plugins.unload_all(notify=False)
        except Exception:
            pass
        try:
            self._loop.call_soon_threadsafe(self._loop.stop)
        except Exception:
            pass


def main() -> None:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

    parser = argparse.ArgumentParser(description="exteraGram PC stdio NDJSON Plugin Runtime")
    parser.add_argument("--data-dir", default="tdata/extera")
    parser.add_argument("--plugins-dir", default="plugins")
    parser.add_argument("--default-plugins-dir", default="")
    args = parser.parse_args()

    default_dir = Path(args.default_plugins_dir) if args.default_plugins_dir else None
    runtime = StdioRuntime(Path(args.data_dir), Path(args.plugins_dir), default_dir)
    runtime.serve_forever()


if __name__ == "__main__":
    main()
