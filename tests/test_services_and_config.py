"""Unit tests for exteraGram PC services (inline evaluator, zalgo, regdate, exporter) and ExteraConfig."""

from __future__ import annotations

import asyncio
from pathlib import Path

from extera_runtime.config_store import ConfigStore
from extera_runtime.services.exporter import export_chat
from extera_runtime.services.inline_results import evaluate_inline, safe_eval_math
from extera_runtime.services.regdate import estimate_regdate
from extera_runtime.services.zalgo import strip_zalgo


def test_zalgo_filter_strips_excessive_marks() -> None:
    dirty = "Z\u0338\u0327\u0328\u031b\u0316\u0326\u031f\u0318a\u0335\u0322\u031b\u032b\u031e\u0348lgo"
    cleaned = strip_zalgo(dirty)
    assert len(cleaned) < len(dirty)
    assert cleaned.startswith("Z")
    assert cleaned.endswith("lgo")
    assert strip_zalgo("Привет, мир!") == "Привет, мир!"


def test_regdate_estimation() -> None:
    old = estimate_regdate(1_000_000)
    assert "2013" in old["date_label"]
    recent = estimate_regdate(7_000_000_000)
    assert "2024" in recent["date_label"]
    channel = estimate_regdate(-1001592837465)
    assert "Канал" in channel["date_label"]


def test_safe_eval_math_and_inline_results(tmp_path: Path) -> None:
    assert safe_eval_math("2^10 + 48") == "1 072"
    assert safe_eval_math("15% of 400") == "60"
    assert safe_eval_math("200 + 15%") == "230"
    assert safe_eval_math("sqrt(144)") == "12"
    assert safe_eval_math("__import__('os').system('echo hi')") is None

    store = ConfigStore(tmp_path / "cfg.json")
    cfg = store.get()

    res_math = asyncio.run(evaluate_inline("=12 * 12", cfg))
    assert any(r["kind"] == "math" and "144" in r["value"] for r in res_math)

    res_curr = asyncio.run(evaluate_inline("100 USD to EUR", cfg))
    assert any(r["kind"] == "currency" and "EUR" in r["value"] for r in res_curr)

    res_unit = asyncio.run(evaluate_inline("5 km to m", cfg))
    assert any(r["kind"] == "unit" and "5 000" in r["value"] for r in res_unit)

    res_tz = asyncio.run(evaluate_inline("time in Tokyo", cfg))
    assert any(r["kind"] == "timezone" and "Tokyo" in r["title"] for r in res_tz)


def test_config_backup_and_restore(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path / "cfg.json")
    updated = store.update({"accentColor": "#8B5CF6", "forceSnow": True, "avatarCorners": 8.0})
    assert updated.accentColor == "#8B5CF6"
    assert updated.forceSnow is True

    backup = store.export_backup({"ghost_mode": {"master_enabled": True}})
    store.reset()
    assert store.get().forceSnow is False

    restored, p_settings = store.import_backup(backup)
    assert restored.accentColor == "#8B5CF6"
    assert restored.forceSnow is True
    assert p_settings["ghost_mode"]["master_enabled"] is True


def test_chat_export_html_and_json(tmp_path: Path) -> None:
    store = ConfigStore(tmp_path / "cfg.json")
    cfg = store.update({"exportFolder": str(tmp_path / "exports")})
    chat_meta = {"id": "alex", "title": "Алексей"}
    msgs = [{"id": 1, "sender_name": "Алексей", "date": "2026-12-26T12:00:00Z", "text": "Привет!", "out": False}]

    html_path, html_content = export_chat(chat_meta, msgs, "html", cfg)
    assert Path(html_path).exists()
    assert "exteraGram PC" in html_content
    assert "Привет!" in html_content

    json_path, json_content = export_chat(chat_meta, msgs, "json", cfg)
    assert Path(json_path).exists()
    assert "Алексей" in json_content
