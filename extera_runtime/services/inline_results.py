"""Inline composer evaluator matching exteraGram InlineResults (math, currency, units, timezones)."""

from __future__ import annotations

import ast
import datetime as dt
import math
import operator
import re
import time
from typing import Any
import asyncio
import json
import urllib.request
from zoneinfo import ZoneInfo

from extera_runtime.config_store import ExteraConfigModel

# Offline fallback rates relative to 1 USD
_FALLBACK_RATES: dict[str, float] = {
    "USD": 1.0,
    "EUR": 0.92,
    "RUB": 89.5,
    "GBP": 0.79,
    "UAH": 41.2,
    "KZT": 495.0,
    "BYN": 3.28,
    "CNY": 7.24,
    "JPY": 152.0,
    "TRY": 35.8,
    "TON": 0.21,
    "BTC": 0.000011,
    "ETH": 0.00032,
    "USDT": 1.0,
    "AED": 3.67,
    "PLN": 4.02,
    "CHF": 0.88,
}

_CURRENCY_SYMBOLS: dict[str, str] = {
    "$": "USD",
    "€": "EUR",
    "₽": "RUB",
    "£": "GBP",
    "₴": "UAH",
    "₸": "KZT",
    "¥": "JPY",
    "₺": "TRY",
}

_CURRENCY_ALIASES: dict[str, str] = {
    "долл": "USD",
    "доллар": "USD",
    "долларов": "USD",
    "usd": "USD",
    "евро": "EUR",
    "eur": "EUR",
    "руб": "RUB",
    "рубль": "RUB",
    "рублей": "RUB",
    "rub": "RUB",
    "р": "RUB",
    "грн": "UAH",
    "uah": "UAH",
    "тенге": "KZT",
    "kzt": "KZT",
    "gbp": "GBP",
    "фунт": "GBP",
    "byn": "BYN",
    "cny": "CNY",
    "юань": "CNY",
    "юаней": "CNY",
    "jpy": "JPY",
    "иен": "JPY",
    "try": "TRY",
    "лир": "TRY",
    "ton": "TON",
    "btc": "BTC",
    "eth": "ETH",
    "usdt": "USDT",
    "aed": "AED",
    "pln": "PLN",
    "chf": "CHF",
}

_RATES_CACHE: dict[str, float] = dict(_FALLBACK_RATES)
_RATES_TS: float = 0.0


def _fetch_rates_sync() -> dict[str, Any] | None:
    req = urllib.request.Request(
        "https://open.er-api.com/v6/latest/USD",
        headers={"User-Agent": "exteraGram-PC/13.2.2"},
    )
    with urllib.request.urlopen(req, timeout=4) as resp:
        if resp.status == 200:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    return None


async def refresh_rates_if_needed() -> None:
    """Refresh live USD exchange rates once every 6 hours with silent offline fallback."""
    global _RATES_TS, _RATES_CACHE
    if time.time() - _RATES_TS < 21600 and _RATES_TS > 0:
        return
    try:
        data = await asyncio.to_thread(_fetch_rates_sync)
        if isinstance(data, dict):
            rates = data.get("rates")
            if isinstance(rates, dict) and "EUR" in rates:
                merged = dict(_FALLBACK_RATES)
                for k, v in rates.items():
                    if isinstance(v, (int, float)) and v > 0:
                        merged[k.upper()] = float(v)
                _RATES_CACHE = merged
                _RATES_TS = time.time()
    except Exception:
        _RATES_TS = time.time() - 20000  # retry later


# Safe AST math evaluator
_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _eval_math_node(node: ast.AST, funcs: dict[str, Any], consts: dict[str, float]) -> float:
    if isinstance(node, ast.Expression):
        return _eval_math_node(node.body, funcs, consts)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id.lower() in consts:
        return consts[node.id.lower()]
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left = _eval_math_node(node.left, funcs, consts)
        right = _eval_math_node(node.right, funcs, consts)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Exponent too large")
        return float(_BIN_OPS[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return float(_UNARY_OPS[type(node.op)](_eval_math_node(node.operand, funcs, consts)))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fn_name = node.func.id.lower()
        if fn_name in funcs and not node.keywords:
            args = [_eval_math_node(a, funcs, consts) for a in node.args]
            return float(funcs[fn_name](*args))
    raise ValueError("Unsupported math expression")


def _format_number(value: float, grouping: bool = True) -> str:
    if not math.isfinite(value):
        raise ValueError("Non-finite result")
    if abs(value - round(value)) < 1e-10:
        iv = int(round(value))
        return f"{iv:,}".replace(",", " ") if grouping else str(iv)
    text = f"{value:,.6f}".rstrip("0").rstrip(".") if grouping else f"{value:.6f}".rstrip("0").rstrip(".")
    return text.replace(",", " ") if grouping else text


def safe_eval_math(expr: str, angle_unit: str = "DEGREES", grouping: bool = True) -> str | None:
    """Safely evaluate arithmetic / scientific expression without eval()."""
    s = expr.strip()
    if not s or len(s) > 160:
        return None
    # Strip leading "=" if present
    if s.startswith("="):
        s = s[1:].strip()
    if not s:
        return None

    # Handle "15% of 400" / "15% от 400"
    m_pct_of = re.fullmatch(
        r"([0-9]+(?:[.,][0-9]+)?)\s*%\s*(?:of|от)\s*([0-9]+(?:[.,][0-9]+)?)",
        s,
        flags=re.IGNORECASE,
    )
    if m_pct_of:
        p = float(m_pct_of.group(1).replace(",", "."))
        base = float(m_pct_of.group(2).replace(",", "."))
        return _format_number(base * (p / 100.0), grouping)

    # Handle "200 + 15%" / "200 - 15%"
    m_pct_op = re.fullmatch(
        r"([0-9]+(?:[.,][0-9]+)?)\s*([+\-])\s*([0-9]+(?:[.,][0-9]+)?)\s*%",
        s,
    )
    if m_pct_op:
        base = float(m_pct_op.group(1).replace(",", "."))
        op = m_pct_op.group(2)
        p = float(m_pct_op.group(3).replace(",", "."))
        res = base * (1.0 + p / 100.0) if op == "+" else base * (1.0 - p / 100.0)
        return _format_number(res, grouping)

    # Reject plain single numbers with no operator or function call
    if re.fullmatch(r"[+-]?[0-9]+(?:[.,][0-9]+)?", s):
        return None

    normalized = s.replace(",", ".").replace("^", "**").replace("×", "*").replace("÷", "/").replace("−", "-")
    if not re.search(r"[+\-*/()]|sqrt|sin|cos|tan|asin|acos|atan|log|ln|abs|round|floor|ceil|\bpi\b|\be\b", normalized, re.I):
        return None

    use_deg = angle_unit.upper() == "DEGREES"
    funcs = {
        "sqrt": math.sqrt,
        "sin": (lambda x: math.sin(math.radians(x))) if use_deg else math.sin,
        "cos": (lambda x: math.cos(math.radians(x))) if use_deg else math.cos,
        "tan": (lambda x: math.tan(math.radians(x))) if use_deg else math.tan,
        "asin": (lambda x: math.degrees(math.asin(x))) if use_deg else math.asin,
        "acos": (lambda x: math.degrees(math.acos(x))) if use_deg else math.acos,
        "atan": (lambda x: math.degrees(math.atan(x))) if use_deg else math.atan,
        "log": math.log10,
        "log10": math.log10,
        "ln": math.log,
        "abs": abs,
        "round": round,
        "floor": math.floor,
        "ceil": math.ceil,
    }
    consts = {"pi": math.pi, "e": math.e}

    try:
        tree = ast.parse(normalized, mode="eval")
        val = _eval_math_node(tree, funcs, consts)
        return _format_number(val, grouping)
    except Exception:
        return None


def _resolve_currency(token: str) -> str | None:
    t = token.strip()
    if t in _CURRENCY_SYMBOLS:
        return _CURRENCY_SYMBOLS[t]
    low = t.lower().rstrip(".")
    if low in _CURRENCY_ALIASES:
        return _CURRENCY_ALIASES[low]
    up = t.upper()
    if up in _RATES_CACHE:
        return up
    return None


def _eval_currency(text: str, target_default: str, grouping: bool) -> dict[str, Any] | None:
    s = text.strip()
    # Pattern 1: "100 USD to RUB" / "100$ в ₽"
    m = re.fullmatch(
        r"([0-9]+(?:[.,\s][0-9]+)*)\s*([^\d\s]+|[A-Za-zА-Яа-я]{1,8})\s+(?:to|in|в|->|=>)\s+([^\d\s]+|[A-Za-zА-Яа-я]{1,8})",
        s,
        flags=re.IGNORECASE,
    )
    if m:
        amt = float(m.group(1).replace(" ", "").replace(",", "."))
        src = _resolve_currency(m.group(2))
        dst = _resolve_currency(m.group(3))
        if src and dst and src in _RATES_CACHE and dst in _RATES_CACHE:
            converted = amt / _RATES_CACHE[src] * _RATES_CACHE[dst]
            val = _format_number(converted, grouping) if converted >= 0.01 else f"{converted:.6f}"
            return {
                "kind": "currency",
                "title": f"{_format_number(amt, grouping)} {src} → {dst}",
                "value": f"{val} {dst}",
                "insert_text": f"{val} {dst}",
                "replace_text": f"{_format_number(amt, grouping)} {src} = {val} {dst}",
            }

    # Pattern 2: "50$" / "2500₽" / "100 USD"
    m2 = re.fullmatch(r"([0-9]+(?:[.,][0-9]+)?)\s*([$€₽£₴₸¥₺]|USD|EUR|RUB|GBP|UAH|KZT|CNY|JPY|TRY|TON|BTC|ETH)", s, re.I)
    if m2:
        amt = float(m2.group(1).replace(",", "."))
        src = _resolve_currency(m2.group(2))
        dst = (target_default or "RUB").upper()
        if src and dst != src and src in _RATES_CACHE and dst in _RATES_CACHE:
            converted = amt / _RATES_CACHE[src] * _RATES_CACHE[dst]
            val = _format_number(converted, grouping) if converted >= 0.01 else f"{converted:.6f}"
            return {
                "kind": "currency",
                "title": f"{_format_number(amt, grouping)} {src} → {dst}",
                "value": f"{val} {dst}",
                "insert_text": f"{val} {dst}",
                "replace_text": f"{_format_number(amt, grouping)} {src} ≈ {val} {dst}",
            }
    return None


# Unit conversion groups (factor to base unit)
_UNIT_GROUPS: list[dict[str, float]] = [
    # Length -> meters
    {"mm": 0.001, "мм": 0.001, "cm": 0.01, "см": 0.01, "m": 1.0, "м": 1.0, "km": 1000.0, "км": 1000.0,
     "in": 0.0254, "ft": 0.3048, "yd": 0.9144, "mi": 1609.344},
    # Mass -> grams
    {"mg": 0.001, "мг": 0.001, "g": 1.0, "г": 1.0, "kg": 1000.0, "кг": 1000.0, "t": 1_000_000.0, "т": 1_000_000.0,
     "oz": 28.349523125, "lb": 453.59237},
    # Data -> bytes
    {"b": 1.0, "kb": 1024.0, "кб": 1024.0, "mb": 1024.0**2, "мб": 1024.0**2,
     "gb": 1024.0**3, "гб": 1024.0**3, "tb": 1024.0**4, "тб": 1024.0**4},
    # Speed -> m/s
    {"m/s": 1.0, "м/с": 1.0, "km/h": 1.0 / 3.6, "kmh": 1.0 / 3.6, "км/ч": 1.0 / 3.6, "mph": 0.44704},
    # Volume -> ml
    {"ml": 1.0, "мл": 1.0, "l": 1000.0, "л": 1000.0, "gal": 3785.411784},
]


def _convert_temp(val: float, src: str, dst: str) -> float | None:
    norm = {"c": "c", "°c": "c", "с": "c", "f": "f", "°f": "f", "k": "k", "°k": "k"}
    s, d = norm.get(src), norm.get(dst)
    if not s or not d:
        return None
    if s == d:
        return val
    c = val if s == "c" else ((val - 32.0) * 5.0 / 9.0 if s == "f" else val - 273.15)
    if d == "c":
        return c
    if d == "f":
        return c * 9.0 / 5.0 + 32.0
    return c + 273.15


def _eval_units(text: str, grouping: bool) -> dict[str, Any] | None:
    m = re.fullmatch(
        r"(-?[0-9]+(?:[.,][0-9]+)?)\s*([°A-Za-zА-Яа-я/]+)\s+(?:to|in|в|->)\s+([°A-Za-zА-Яа-я/]+)",
        text.strip(),
        flags=re.IGNORECASE,
    )
    if not m:
        return None
    val = float(m.group(1).replace(",", "."))
    src = m.group(2).lower()
    dst = m.group(3).lower()

    temp = _convert_temp(val, src, dst)
    if temp is not None:
        fmt = _format_number(temp, grouping)
        return {
            "kind": "unit",
            "title": f"{m.group(1)} {m.group(2)} → {m.group(3)}",
            "value": f"{fmt} {m.group(3)}",
            "insert_text": f"{fmt} {m.group(3)}",
            "replace_text": f"{m.group(1)} {m.group(2)} = {fmt} {m.group(3)}",
        }

    for group in _UNIT_GROUPS:
        if src in group and dst in group:
            res = val * group[src] / group[dst]
            fmt = _format_number(res, grouping)
            return {
                "kind": "unit",
                "title": f"{m.group(1)} {m.group(2)} → {m.group(3)}",
                "value": f"{fmt} {m.group(3)}",
                "insert_text": f"{fmt} {m.group(3)}",
                "replace_text": f"{m.group(1)} {m.group(2)} = {fmt} {m.group(3)}",
            }
    return None


_TZ_ALIASES: dict[str, str] = {
    "utc": "UTC",
    "gmt": "UTC",
    "msk": "Europe/Moscow",
    "мск": "Europe/Moscow",
    "moscow": "Europe/Moscow",
    "москва": "Europe/Moscow",
    "москве": "Europe/Moscow",
    "spb": "Europe/Moscow",
    "питер": "Europe/Moscow",
    "kyiv": "Europe/Kyiv",
    "киев": "Europe/Kyiv",
    "kiev": "Europe/Kyiv",
    "almaty": "Asia/Almaty",
    "алматы": "Asia/Almaty",
    "london": "Europe/London",
    "лондон": "Europe/London",
    "лондоне": "Europe/London",
    "berlin": "Europe/Berlin",
    "берлин": "Europe/Berlin",
    "paris": "Europe/Paris",
    "париж": "Europe/Paris",
    "dubai": "Asia/Dubai",
    "дубай": "Asia/Dubai",
    "tokyo": "Asia/Tokyo",
    "токио": "Asia/Tokyo",
    "ny": "America/New_York",
    "nyc": "America/New_York",
    "new york": "America/New_York",
    "нью-йорк": "America/New_York",
    "la": "America/Los_Angeles",
    "pst": "America/Los_Angeles",
    "est": "America/New_York",
    "cet": "Europe/Berlin",
    "ist": "Asia/Kolkata",
    "istanbul": "Europe/Istanbul",
    "стамбул": "Europe/Istanbul",
    "minsk": "Europe/Minsk",
    "минск": "Europe/Minsk",
    "tbilisi": "Asia/Tbilisi",
    "тбилиси": "Asia/Tbilisi",
}


_TZ_OFFSETS_HOURS: dict[str, float] = {
    "UTC": 0.0,
    "Europe/Moscow": 3.0,
    "Europe/Kyiv": 2.0,
    "Asia/Almaty": 5.0,
    "Europe/London": 0.0,
    "Europe/Berlin": 1.0,
    "Europe/Paris": 1.0,
    "Asia/Dubai": 4.0,
    "Asia/Tokyo": 9.0,
    "America/New_York": -5.0,
    "America/Los_Angeles": -8.0,
    "Asia/Kolkata": 5.5,
    "Europe/Istanbul": 3.0,
    "Europe/Minsk": 3.0,
    "Asia/Tbilisi": 4.0,
}


def _get_tz(tz_name: str) -> dt.tzinfo:
    try:
        return ZoneInfo(tz_name)
    except Exception:
        return dt.timezone(dt.timedelta(hours=_TZ_OFFSETS_HOURS.get(tz_name, 0.0)))


def _eval_timezone(text: str) -> dict[str, Any] | None:
    s = text.strip()
    m_now = re.fullmatch(r"(?:time\s+in|время\s+в|now)\s+(.+)", s, flags=re.I)
    if m_now:
        place = m_now.group(1).strip().lower()
        tz_name = _TZ_ALIASES.get(place)
        if tz_name:
            try:
                now = dt.datetime.now(_get_tz(tz_name))
                formatted = now.strftime("%H:%M (%d.%m.%Y)")
                return {
                    "kind": "timezone",
                    "title": f"Время: {tz_name}",
                    "value": formatted,
                    "insert_text": now.strftime("%H:%M"),
                    "replace_text": f"{m_now.group(1).strip()}: {formatted}",
                }
            except Exception:
                return None

    m_conv = re.fullmatch(r"(\d{1,2}):(\d{2})\s+([A-Za-zА-Яа-я\- ]+)\s+(?:to|in|в|->)\s+([A-Za-zА-Яа-я\- ]+)", s, flags=re.I)
    if m_conv:
        hh, mm = int(m_conv.group(1)), int(m_conv.group(2))
        src_tz = _TZ_ALIASES.get(m_conv.group(3).strip().lower())
        dst_tz = _TZ_ALIASES.get(m_conv.group(4).strip().lower())
        if src_tz and dst_tz and 0 <= hh < 24 and 0 <= mm < 60:
            try:
                src_info = _get_tz(src_tz)
                dst_info = _get_tz(dst_tz)
                today = dt.datetime.now(src_info).date()
                src_dt = dt.datetime(today.year, today.month, today.day, hh, mm, tzinfo=src_info)
                dst_dt = src_dt.astimezone(dst_info)
                out = dst_dt.strftime("%H:%M")
                return {
                    "kind": "timezone",
                    "title": f"{hh:02d}:{mm:02d} {m_conv.group(3).strip()} → {m_conv.group(4).strip()}",
                    "value": f"{out} ({dst_tz})",
                    "insert_text": out,
                    "replace_text": f"{hh:02d}:{mm:02d} {m_conv.group(3).strip()} = {out} {m_conv.group(4).strip()}",
                }
            except Exception:
                return None
    return None


async def evaluate_inline(text: str, cfg: ExteraConfigModel) -> list[dict[str, Any]]:
    """Evaluate composer text for exteraGram inline results."""
    if not cfg.inlineResults or not text or not text.strip():
        return []

    results: list[dict[str, Any]] = []
    stripped = text.strip()

    if cfg.inlineCurrencyRates:
        await refresh_rates_if_needed()
        curr = _eval_currency(stripped, cfg.inlineTargetCurrency, cfg.inlineDigitGrouping)
        if curr:
            results.append(curr)

    if cfg.inlineUnitConversion:
        unit = _eval_units(stripped, cfg.inlineDigitGrouping)
        if unit:
            results.append(unit)

    if cfg.inlineTimeZones:
        tz = _eval_timezone(stripped)
        if tz:
            results.append(tz)

    if cfg.inlineMathResult:
        ans = safe_eval_math(stripped, cfg.inlineAngleUnit, cfg.inlineDigitGrouping)
        if ans is not None:
            expr_clean = stripped[1:].strip() if stripped.startswith("=") else stripped
            results.append(
                {
                    "kind": "math",
                    "title": expr_clean,
                    "value": f"= {ans}",
                    "insert_text": ans,
                    "replace_text": f"{expr_clean} = {ans}",
                }
            )

    return results
