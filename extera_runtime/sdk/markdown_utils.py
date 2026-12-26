"""Markdown parsing utilities matching exteraGram SDK markdown_utils.pyi."""

from __future__ import annotations

from dataclasses import dataclass

from extera_utils.text_formatting import Markdown, RawEntity, TLEntityType

__all__ = ["parse_markdown", "TLEntityType", "RawEntity", "ParsedMessage"]


@dataclass
class ParsedMessage:
    text: str
    entities: tuple[RawEntity, ...]


def parse_markdown(markdown: str) -> ParsedMessage:
    parsed = Markdown.parse(markdown)
    return ParsedMessage(text=parsed["text"], entities=tuple(parsed["entities"]))
