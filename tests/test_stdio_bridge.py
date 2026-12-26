"""Subprocess integration test for extera_runtime/bridge_stdio.py NDJSON IPC."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BRIDGE = ROOT / "extera_runtime" / "bridge_stdio.py"
DEFAULT_PLUGINS = ROOT / "extera_runtime" / "default_plugins"


class _BridgeClient:
    def __init__(self, tmp_path: Path) -> None:
        self.events: list[dict[str, Any]] = []
        self._next_id = 1
        self.proc = subprocess.Popen(
            [
                sys.executable,
                str(BRIDGE),
                "--data-dir",
                str(tmp_path / "tdata_extera"),
                "--plugins-dir",
                str(tmp_path / "plugins"),
                "--default-plugins-dir",
                str(DEFAULT_PLUGINS),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            cwd=str(ROOT),
        )
        # Wait for initial ready event
        ready = self._read_until_event("ready")
        assert ready["data"]["app_version"] == "13.2.2"
        assert ready["data"]["sdk_version"] == "1.4.6.5"
        assert ready["data"]["plugins_loaded"] == 5

    def _read_line_json(self) -> dict[str, Any]:
        assert self.proc.stdout is not None
        line = self.proc.stdout.readline()
        assert line, f"Bridge closed unexpectedly. stderr={self.proc.stderr.read() if self.proc.stderr else ''}"
        return json.loads(line)

    def _read_until_event(self, event_name: str) -> dict[str, Any]:
        for _ in range(50):
            msg = self._read_line_json()
            if msg.get("event") == event_name:
                return msg
            if "event" in msg:
                self.events.append(msg)
        raise AssertionError(f"Did not receive event {event_name}")

    def call(self, method: str, params: dict[str, Any] | None = None) -> Any:
        assert self.proc.stdin is not None
        req_id = self._next_id
        self._next_id += 1
        self.proc.stdin.write(json.dumps({"id": req_id, "method": method, "params": params or {}}, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        while True:
            msg = self._read_line_json()
            if "event" in msg:
                self.events.append(msg)
                continue
            if msg.get("id") == req_id:
                assert msg.get("ok") is True, f"RPC {method} failed: {msg}"
                return msg.get("result")

    def close(self) -> None:
        try:
            self.call("shutdown")
        finally:
            self.proc.wait(timeout=5)


def test_stdio_bridge_full_lifecycle(tmp_path: Path) -> None:
    cli = _BridgeClient(tmp_path)
    try:
        ping = cli.call("ping")
        assert ping["app_version"] == "13.2.2"
        assert ping["sdk_version"] == "1.4.6.5"
        assert ping["plugins_loaded"] == 5
        assert ping["mode"] == "tdesktop-qt6-stdio"

        # Default Graphite theme + #E83030 accent
        cfg = cli.call("get_config")
        assert cfg["themeMode"] == "graphite"
        assert cfg["accentColor"] == "#E83030"

        # send_message_hook via Text Tools (.upper) and Calc Assistant (=...)
        up = cli.call("dispatch_send_message", {"account": 0, "peer": "123", "message": ".upper hello"})
        assert up["modified"] is True
        assert up["message"] == "HELLO"

        calc = cli.call("dispatch_send_message", {"account": 0, "peer": "123", "message": "=2+2*10"})
        assert calc["modified"] is True
        assert "22" in calc["message"]

        # Ghost Mode cancels read/typing requests once enabled
        cli.call("change_setting", {"id": "ghost_mode", "key": "master_enabled", "value": True})
        r_read = cli.call("dispatch_pre_request", {"request_name": "TL_messages_readHistory"})
        assert r_read["strategy"] == "CANCEL"
        r_type = cli.call("dispatch_pre_request", {"request_name": "TL_messages_setTyping"})
        assert r_type["strategy"] == "CANCEL"

        # Anti-Recall preserves deleted messages
        upd = cli.call("dispatch_update", {"update_name": "TL_updateDeleteMessages", "update": {"messages": [7]}})
        assert upd["preserve"] is True

        # Analyze & install custom plugin emitting bulletin + dialog events
        custom_code = '''__id__ = "ipc_probe"
__name__ = "IPC Probe"
__version__ = "1.0.0"
from base_plugin import BasePlugin, MenuItemData, MenuItemType
from ui.bulletin import BulletinHelper
from ui.alert import AlertDialogBuilder
from ui.settings import Header, Switch

class IpcProbe(BasePlugin):
    def on_plugin_load(self):
        self.add_menu_item(MenuItemData(menu_type=MenuItemType.MESSAGE_CONTEXT_MENU, text="Probe", on_click=self._run))
    def _run(self, ctx):
        BulletinHelper.show_info("Probe ok")
        AlertDialogBuilder().set_title("Probe dialog").set_message("ok").show()
    def create_settings(self):
        return [Header(text="Probe"), Switch(key="flag", text="Flag", default=True)]
'''
        rep = cli.call("analyze_plugin", {"filename": "ipc_probe.plugin", "code": custom_code})
        assert rep["risk_level"] == "safe"
        inst = cli.call("install_plugin", {"filename": "ipc_probe.plugin", "code": custom_code, "enable": True})
        assert inst["plugin"]["loaded"] is True

        settings = cli.call("get_settings", {"id": "ipc_probe"})
        assert len(settings["items"]) == 2
        cli.call("change_setting", {"id": "ipc_probe", "key": "flag", "value": False})

        menu = cli.call("get_menu_items", {"menu_type": "message_context_menu"})
        probe_item = next(m for m in menu["items"] if m["plugin_id"] == "ipc_probe")
        cli.events.clear()
        cli.call("invoke_menu_item", {"item_id": probe_item["item_id"], "context": {}})
        ev_types = {e["event"] for e in cli.events}
        assert "bulletin" in ev_types
        assert "plugin_dialog" in ev_types

        # Inline & RegDate helpers
        inl = cli.call("evaluate_inline", {"text": "=5*5"})
        assert any(i["kind"] == "math" and "25" in i["value"] for i in inl["items"])
        reg = cli.call("get_regdate", {"peer_id": "1000000"})
        assert "2013" in reg["date_label"]
    finally:
        cli.close()
