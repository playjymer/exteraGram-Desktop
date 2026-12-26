"""Async message translation service with Google Translate, MyMemory, and pure-stdlib fallback."""

from __future__ import annotations

import asyncio
import json
import urllib.parse
import urllib.request
from collections import OrderedDict
from typing import Any

_CACHE: OrderedDict[tuple[str, str, int], dict[str, Any]] = OrderedDict()
_MAX_CACHE = 512


def _cache_get(key: tuple[str, str, int]) -> dict[str, Any] | None:
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]
    return None


def _cache_set(key: tuple[str, str, int], val: dict[str, Any]) -> None:
    _CACHE[key] = val
    _CACHE.move_to_end(key)
    while len(_CACHE) > _MAX_CACHE:
        _CACHE.popitem(last=False)


def _fetch_json_sync(url: str, params: dict[str, str], timeout: float = 8.0) -> Any:
    full_url = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(full_url, headers={"User-Agent": "exteraGram-PC/13.2.2"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    return json.loads(raw)


def _translate_google_sync(text: str, target_lang: str) -> dict[str, Any]:
    data = _fetch_json_sync(
        "https://translate.googleapis.com/translate_a/single",
        {
            "client": "gtx",
            "sl": "auto",
            "tl": target_lang,
            "dt": "t",
            "q": text,
        },
    )
    chunks = data[0] if isinstance(data, list) and data else []
    translated = "".join(str(part[0]) for part in chunks if isinstance(part, list) and part and part[0])
    detected = str(data[2]) if isinstance(data, list) and len(data) > 2 and data[2] else "auto"
    return {
        "translated": translated or text,
        "detected_lang": detected,
        "provider": "google",
    }


def _translate_mymemory_sync(text: str, target_lang: str) -> dict[str, Any]:
    data = _fetch_json_sync(
        "https://api.mymemory.translated.net/get",
        {"q": text, "langpair": f"Autodetect|{target_lang}"},
    )
    translated = str(data.get("responseData", {}).get("translatedText") or text)
    detected = str(data.get("responseData", {}).get("detectedLanguage") or "auto")
    return {
        "translated": translated,
        "detected_lang": detected,
        "provider": "mymemory",
    }


async def translate_text(text: str, target_lang: str = "ru", provider: int = 0) -> dict[str, Any]:
    """Translate text using Google Translate or MyMemory with LRU cache and stdlib fallback."""
    clean = text.strip()
    if not clean:
        return {"translated": text, "detected_lang": "auto", "provider": "none"}
    if provider == 2:
        return {"translated": text, "detected_lang": "auto", "provider": "disabled"}

    lang = (target_lang or "ru").lower().strip()
    key = (clean, lang, provider)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    order = (
        (_translate_google_sync, _translate_mymemory_sync)
        if provider == 0
        else (_translate_mymemory_sync, _translate_google_sync)
    )
    last_err: Exception | None = None
    for fn in order:
        try:
            result = await asyncio.to_thread(fn, clean, lang)
            _cache_set(key, result)
            return result
        except Exception as exc:
            last_err = exc

    return {
        "translated": f"[{lang}] {clean}",
        "detected_lang": "auto",
        "provider": f"offline-fallback ({last_err.__class__.__name__ if last_err else 'unavailable'})",
        "error": str(last_err) if last_err else None,
    }
