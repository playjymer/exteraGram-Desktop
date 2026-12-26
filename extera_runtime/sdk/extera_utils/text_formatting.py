"""Text formatting (HTML & Markdown entity parsing) matching extera_utils.text_formatting.pyi."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from enum import Enum
from html.parser import HTMLParser
from typing import Any

from _tl_compat import TLRPC


def add_surrogates(text: str) -> str:
    return text


def remove_surrogates(text: str) -> str:
    return text


class TLEntityType(Enum):
    CODE = "code"
    PRE = "pre"
    STRIKETHROUGH = "strikethrough"
    TEXT_LINK = "text_link"
    BOLD = "bold"
    ITALIC = "italic"
    UNDERLINE = "underline"
    SPOILER = "spoiler"
    CUSTOM_EMOJI = "custom_emoji"
    BLOCKQUOTE = "blockquote"

    @classmethod
    def from_(cls, entity: Any) -> TLEntityType | None:
        name = type(entity).__name__.lower()
        for member in cls:
            if member.value in name:
                return member
        return None


@dataclass
class RawEntity:
    type: TLEntityType
    offset: int
    length: int
    language: str | None = None
    url: str | None = None
    document_id: int | None = None
    collapsed: bool | None = None

    @property
    def TLRPC_ENTITIES_MAP(self) -> dict[TLEntityType, type]:
        return {
            TLEntityType.CODE: TLRPC.TL_messageEntityCode,
            TLEntityType.PRE: TLRPC.TL_messageEntityPre,
            TLEntityType.STRIKETHROUGH: TLRPC.TL_messageEntityStrike,
            TLEntityType.TEXT_LINK: TLRPC.TL_messageEntityTextUrl,
            TLEntityType.BOLD: TLRPC.TL_messageEntityBold,
            TLEntityType.ITALIC: TLRPC.TL_messageEntityItalic,
            TLEntityType.UNDERLINE: TLRPC.TL_messageEntityUnderline,
            TLEntityType.SPOILER: TLRPC.TL_messageEntitySpoiler,
            TLEntityType.CUSTOM_EMOJI: TLRPC.TL_messageEntityCustomEmoji,
            TLEntityType.BLOCKQUOTE: TLRPC.TL_messageEntityBlockquote,
        }

    def to_tlrpc_object(self) -> Any:
        cls = self.TLRPC_ENTITIES_MAP.get(self.type, TLRPC.TL_messageEntityBold)
        return cls(
            offset=self.offset,
            length=self.length,
            language=self.language,
            url=self.url,
            document_id=self.document_id,
            collapsed=self.collapsed,
        )


_TAG_MAP = {
    "b": TLEntityType.BOLD,
    "strong": TLEntityType.BOLD,
    "i": TLEntityType.ITALIC,
    "em": TLEntityType.ITALIC,
    "u": TLEntityType.UNDERLINE,
    "ins": TLEntityType.UNDERLINE,
    "s": TLEntityType.STRIKETHROUGH,
    "del": TLEntityType.STRIKETHROUGH,
    "strike": TLEntityType.STRIKETHROUGH,
    "code": TLEntityType.CODE,
    "pre": TLEntityType.PRE,
    "tg-spoiler": TLEntityType.SPOILER,
    "spoiler": TLEntityType.SPOILER,
    "blockquote": TLEntityType.BLOCKQUOTE,
    "a": TLEntityType.TEXT_LINK,
}


class Parser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.text = ""
        self.entities: list[RawEntity] = []
        self.tag_entities: list[tuple[str, RawEntity]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        etype = _TAG_MAP.get(t)
        if etype is None:
            return
        attr_dict = dict(attrs)
        ent = RawEntity(
            type=etype,
            offset=len(self.text.encode("utf-16-le")) // 2,
            length=0,
            url=attr_dict.get("href") if t == "a" else None,
            language=attr_dict.get("class", "").replace("language-", "") if t in ("code", "pre") and attr_dict.get("class") else None,
        )
        self.tag_entities.append((t, ent))

    def handle_data(self, data: str) -> None:
        self.text += data

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        for idx in range(len(self.tag_entities) - 1, -1, -1):
            open_tag, ent = self.tag_entities[idx]
            if open_tag == t:
                cur_offset = len(self.text.encode("utf-16-le")) // 2
                ent.length = cur_offset - ent.offset
                if ent.length > 0:
                    self.entities.append(ent)
                self.tag_entities.pop(idx)
                break


class HTML:
    @staticmethod
    def parse(text: str) -> dict[str, Any]:
        parser = Parser()
        parser.feed(text)
        parser.close()
        return {"text": parser.text, "entities": parser.entities}

    @staticmethod
    def unparse(text: str, entities: list[Any]) -> str:
        return html.escape(text)


_MD_PATTERN = re.compile(
    r"```(?:([a-zA-Z0-9_+-]+)\n)?([\s\S]+?)```"
    r"|`([^`\n]+)`"
    r"|\*\*(.+?)\*\*"
    r"|__(.+?)__"
    r"|~~(.+?)~~"
    r"|\|\|(.+?)\|\|"
    r"|\[([^\]]+)\]\(([^)]+)\)"
)


class Markdown:
    @staticmethod
    def protect_escaped_chars(text: str) -> tuple[str, dict[str, str]]:
        return text, {}

    @staticmethod
    def restore_escaped_chars(text: str, escaped_chars: dict[str, str]) -> str:
        return text

    @staticmethod
    def escape_and_create_quotes(text: str, strict: bool = False) -> str:
        return text

    @classmethod
    def parse(cls, text: str, strict: bool = False) -> dict[str, Any]:
        out: list[str] = []
        entities: list[RawEntity] = []
        pos = 0
        utf16_len = 0

        def append_plain(chunk: str) -> None:
            nonlocal utf16_len
            out.append(chunk)
            utf16_len += len(chunk.encode("utf-16-le")) // 2

        for m in _MD_PATTERN.finditer(text):
            if m.start() > pos:
                append_plain(text[pos : m.start()])
            start_u16 = utf16_len
            if m.group(2) is not None:  # pre
                append_plain(m.group(2))
                entities.append(
                    RawEntity(TLEntityType.PRE, start_u16, utf16_len - start_u16, language=m.group(1))
                )
            elif m.group(3) is not None:  # code
                append_plain(m.group(3))
                entities.append(RawEntity(TLEntityType.CODE, start_u16, utf16_len - start_u16))
            elif m.group(4) is not None:  # bold
                append_plain(m.group(4))
                entities.append(RawEntity(TLEntityType.BOLD, start_u16, utf16_len - start_u16))
            elif m.group(5) is not None:  # italic
                append_plain(m.group(5))
                entities.append(RawEntity(TLEntityType.ITALIC, start_u16, utf16_len - start_u16))
            elif m.group(6) is not None:  # strike
                append_plain(m.group(6))
                entities.append(RawEntity(TLEntityType.STRIKETHROUGH, start_u16, utf16_len - start_u16))
            elif m.group(7) is not None:  # spoiler
                append_plain(m.group(7))
                entities.append(RawEntity(TLEntityType.SPOILER, start_u16, utf16_len - start_u16))
            elif m.group(8) is not None:  # link
                append_plain(m.group(8))
                entities.append(
                    RawEntity(TLEntityType.TEXT_LINK, start_u16, utf16_len - start_u16, url=m.group(9))
                )
            pos = m.end()

        if pos < len(text):
            append_plain(text[pos:])
        return {"text": "".join(out), "entities": entities}

    @staticmethod
    def unparse(text: str, entities: list[Any]) -> str:
        return text


def parse_text(text: str, parse_mode: str | None = "HTML", is_caption: bool = False) -> dict[str, Any]:
    if not parse_mode:
        return {"text": text, "entities": []}
    mode = parse_mode.lower()
    if mode == "html":
        return HTML.parse(text)
    if mode in ("md", "markdown"):
        return Markdown.parse(text)
    return {"text": text, "entities": []}
