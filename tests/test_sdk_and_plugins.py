"""Tests for exteraGram Python Plugin SDK v1.4.6.5, analyzer, watchdog, and all 5 shipped plugins."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SDK_DIR = str(ROOT / "extera_runtime" / "sdk")
if SDK_DIR not in sys.path:
    sys.path.insert(0, SDK_DIR)

from _bridge import bridge
from _tl_compat import SendMessageParams, TLRPC
from base_plugin import HookStrategy
from extera_runtime.config_store import ConfigStore
from extera_runtime.plugins.analyzer import analyze_plugin_source
from extera_runtime.plugins.manager import PluginsManager


def _make_manager(tmp_path: Path) -> PluginsManager:
    plugins_dir = tmp_path / "plugins"
    plugins_dir.mkdir(parents=True, exist_ok=True)
    for fp in (ROOT / "extera_runtime" / "default_plugins").glob("*.plugin"):
        shutil.copy2(fp, plugins_dir / fp.name)
    cfg = ConfigStore(tmp_path / "exteraconfig.json")
    pm = PluginsManager(plugins_dir, tmp_path, cfg)
    pm.discover_and_load_all()
    return pm


def test_all_shipped_plugins_load_cleanly(tmp_path: Path) -> None:
    pm = _make_manager(tmp_path)
    plugins = pm.list_plugins()
    ids = {p["id"] for p in plugins}
    assert {"ghost_mode", "text_tools", "quick_translator", "anti_recall", "calc_assistant"} <= ids
    for p in plugins:
        assert p["loaded"] is True, f"Plugin {p['id']} failed to load: {p['error_message']}"
        assert p["has_settings"] is True
        settings = pm.serialize_settings(p["id"])
        assert len(settings) > 0


def test_ghost_mode_cancels_requests(tmp_path: Path) -> None:
    pm = _make_manager(tmp_path)
    # Disabled by default
    r0 = pm.dispatch_pre_request("TL_messages_setTyping", 0, TLRPC.TL_messages_setTyping())
    assert r0.strategy == HookStrategy.DEFAULT

    # Enable master switch
    pm.handle_setting_change("ghost_mode", "master_enabled", True)
    r1 = pm.dispatch_pre_request("TL_messages_setTyping", 0, TLRPC.TL_messages_setTyping())
    assert r1.strategy == HookStrategy.CANCEL
    r2 = pm.dispatch_pre_request("TL_messages_readHistory", 0, TLRPC.TL_messages_readHistory())
    assert r2.strategy == HookStrategy.CANCEL
    r3 = pm.dispatch_pre_request("TL_account_updateStatus", 0, TLRPC.TL_account_updateStatus())
    assert r3.strategy == HookStrategy.CANCEL


def test_text_tools_and_calc_assistant_hooks(tmp_path: Path) -> None:
    pm = _make_manager(tmp_path)

    res_shrug = pm.dispatch_send_message(0, SendMessageParams(message=".shrug работает"))
    assert res_shrug.strategy == HookStrategy.MODIFY
    assert "¯\\_(ツ)_/¯" in res_shrug.params.message

    res_rev = pm.dispatch_send_message(0, SendMessageParams(message=".reverse abc"))
    assert res_rev.params.message == "cba"

    res_calc = pm.dispatch_send_message(0, SendMessageParams(message="=2^10 + 48"))
    assert res_calc.strategy == HookStrategy.MODIFY
    assert "1 072" in res_calc.params.message

    # Menu item triggers AlertDialogBuilder
    events: list[dict] = []
    bridge.bind(event_emitter=lambda e: events.append(e))
    menu = pm.get_menu_items("message_context_menu")
    stats_item = next(m for m in menu if m["plugin_id"] == "text_tools")
    pm.invoke_menu_item(stats_item["item_id"], {"message": {"text": "Привет мир\nвторая строка"}})
    assert any(e["type"] == "plugin_dialog" and "Статистика" in e["data"]["title"] for e in events)
    bridge.bind(event_emitter=lambda _e: None)


def test_anti_recall_preserves_deleted_messages(tmp_path: Path) -> None:
    pm = _make_manager(tmp_path)
    upd = {"chat_id": "bot", "messages": [42], "preserve": False}
    res = pm.dispatch_update("TL_updateDeleteMessages", 0, upd)
    assert res.strategy == HookStrategy.MODIFY
    assert res.update["preserve"] is True


def test_analyzer_detects_risky_calls() -> None:
    code = """
__id__ = "danger_test"
__name__ = "Danger"
import subprocess
from base_plugin import BasePlugin
class D(BasePlugin):
    def on_plugin_load(self):
        subprocess.run(["whoami"])
        eval("1+1")
"""
    report = analyze_plugin_source(code, "danger_test.plugin")
    assert report["risk_level"] == "high"
    symbols = {f["symbol"] for f in report["findings"]}
    assert "eval" in symbols
    assert "subprocess.run" in symbols


def test_watchdog_disables_crashing_plugin_and_safe_mode(tmp_path: Path) -> None:
    pm = _make_manager(tmp_path)
    bad_code = """
__id__ = "crasher"
__name__ = "Crasher"
from base_plugin import BasePlugin
class Crasher(BasePlugin):
    def on_plugin_load(self):
        self.add_on_send_message_hook()
    def on_send_message_hook(self, account, params):
        raise RuntimeError("boom!")
"""
    pm.install_plugin_source("crasher.plugin", bad_code, enable=True)
    for _ in range(3):
        pm.dispatch_send_message(0, SendMessageParams(message="hi"))
    rec = pm.get_record("crasher")
    assert rec is not None
    assert rec.enabled is False
    assert rec.loaded is False

    # Safe mode unloads all active plugins
    pm.config_store.update({"pluginsSafeMode": True})
    pm.sync_engine_state()
    assert all(not p["loaded"] for p in pm.list_plugins())
