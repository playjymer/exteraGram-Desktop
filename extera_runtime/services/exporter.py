"""Chat export service producing styled HTML or JSON archives (respects ExteraConfig)."""

from __future__ import annotations

import datetime as dt
import html
import json
import re
from pathlib import Path
from typing import Any

from extera_runtime.config_store import ExteraConfigModel


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-zА-Яа-я0-9_\-]+", "_", name).strip("_")
    return cleaned[:48] or "chat"


def export_chat(
    chat_meta: dict[str, Any],
    messages: list[dict[str, Any]],
    fmt: str,
    cfg: ExteraConfigModel,
    base_dir: Path | None = None,
) -> tuple[str, str]:
    """Export chat messages to HTML or JSON and return (file_path, content)."""
    export_dir = Path(cfg.exportFolder)
    if base_dir and not export_dir.is_absolute():
        export_dir = base_dir / export_dir
    export_dir.mkdir(parents=True, exist_ok=True)

    title = str(chat_meta.get("title") or chat_meta.get("id") or "chat")
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    norm_fmt = "json" if fmt.lower() == "json" else "html"
    file_path = export_dir / f"{_safe_filename(title)}_{stamp}.{norm_fmt}"

    if norm_fmt == "json":
        payload: dict[str, Any] = {
            "chat": chat_meta if cfg.messageExportSource else {"id": chat_meta.get("id")},
            "exported_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "messages": [
                {
                    "id": m.get("id"),
                    **({"sender": m.get("sender_name")} if cfg.messageExportAuthors else {}),
                    **({"date": m.get("date")} if cfg.messageExportTime else {}),
                    "text": m.get("text", ""),
                    "deleted": m.get("deleted", False),
                    "edited": m.get("edited", False),
                }
                for m in messages
            ],
        }
        if cfg.messageExportWatermark:
            payload["generator"] = "exteraGram PC v1.0.0"
        content = json.dumps(payload, ensure_ascii=False, indent=2)
    else:
        rows: list[str] = []
        for m in messages:
            author = html.escape(str(m.get("sender_name") or "")) if cfg.messageExportAuthors else ""
            ts = html.escape(str(m.get("date") or "")) if cfg.messageExportTime else ""
            text = html.escape(str(m.get("text") or "")).replace("\n", "<br>")
            deleted_badge = '<span class="badge del">Удалено (Anti-Recall)</span>' if m.get("deleted") else ""
            edited_badge = '<span class="badge ed">ред.</span>' if m.get("edited") else ""
            cls = "msg out" if m.get("out") else "msg in"
            header = f'<div class="meta"><strong>{author}</strong><span>{ts}</span>{edited_badge}{deleted_badge}</div>'
            rows.append(f'<article class="{cls}">{header}<div class="body">{text}</div></article>')

        source_html = (
            f'<p class="sub">Источник: {html.escape(title)} (ID: {html.escape(str(chat_meta.get("id", "")))})</p>'
            if cfg.messageExportSource
            else ""
        )
        watermark_html = (
            '<footer>Экспортировано в <strong>exteraGram PC</strong></footer>'
            if cfg.messageExportWatermark
            else ""
        )
        accent = html.escape(cfg.accentColor or "#E83030")
        content = f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>{html.escape(title)} — exteraGram PC Export</title>
<style>
  body {{ font-family: "Segoe UI", system-ui, sans-serif; background: #141415; color: #ededed; max-width: 780px; margin: 0 auto; padding: 32px 24px; }}
  h1 {{ margin: 0 0 8px; font-size: 24px; font-weight: 500; }}
  .sub {{ color: #a1a1a6; margin: 0 0 24px; font-size: 13px; }}
  .msg {{ background: #19191b; border-radius: 12px; padding: 12px 16px; margin-bottom: 8px; border: 1px solid rgba(237,237,237,0.08); }}
  .msg.out {{ background: #232325; border-color: rgba(237,237,237,0.12); margin-left: 48px; }}
  .msg.in {{ margin-right: 48px; }}
  .meta {{ display: flex; gap: 8px; align-items: center; font-size: 12px; color: #a1a1a6; margin-bottom: 4px; font-variant-numeric: tabular-nums; }}
  .meta strong {{ color: {accent}; font-weight: 500; }}
  .body {{ font-size: 14px; line-height: 1.5; }}
  .badge {{ font-size: 11px; padding: 2px 6px; border-radius: 4px; background: #232325; color: #a1a1a6; }}
  .badge.del {{ background: rgba(229,72,77,0.16); color: #e5484d; }}
  footer {{ margin-top: 24px; text-align: center; font-size: 12px; color: #85858b; }}
</style>
</head>
<body>
  <h1>{html.escape(title)}</h1>
  {source_html}
  {"".join(rows)}
  {watermark_html}
</body>
</html>"""

    file_path.write_text(content, encoding="utf-8")
    return str(file_path), content
