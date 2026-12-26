"""Zalgo / excessive combining marks filter matching exteraGram's filterZalgo."""

from __future__ import annotations

import unicodedata

MAX_COMBINING_PER_CHAR = 2


def strip_zalgo(text: str, max_marks: int = MAX_COMBINING_PER_CHAR) -> str:
    """Remove excessive stacked Unicode combining marks (categories Mn, Me)."""
    if not text:
        return text
    out: list[str] = []
    combining_count = 0
    for ch in text:
        cat = unicodedata.category(ch)
        if cat in ("Mn", "Me"):
            if combining_count < max_marks:
                out.append(ch)
            combining_count += 1
        else:
            combining_count = 0
            out.append(ch)
    return "".join(out)
