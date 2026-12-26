"""IntentsManager compatibility matching exteraGram SDK intents.pyi."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import parse_qs, urlparse


class IntentsManager:
    _handlers: dict[str, tuple[str, HandlerInfo]] = {}

    @dataclass
    class HandlerInfo:
        callback: Callable
        scheme: str | None = field(default=None)
        host: str | None = field(default=None)
        path: str | None = field(default=None)
        required_path_args_names: list[str] | None = field(default=None)
        priority: int | None = field(default=0)
        action: str | None = field(default=None)
        whitelist_flags: list[int] | None = field(default=None)
        blacklist_flags: list[int] | None = field(default=None)
        type: str | None = field(default=None)
        categories: list[str] | None = field(default=None)

    @dataclass
    class HandlerHandle:
        handler_id: str

        def unhandle(self) -> None:
            IntentsManager.unhandle(self.handler_id)

    class HandlerNotRegistered(Exception):
        def __init__(self, handler_id: str) -> None:
            super().__init__(f"Intent handler not registered: {handler_id}")

    @staticmethod
    def parse(url: str) -> dict[str, str]:
        parsed = urlparse(url)
        out: dict[str, str] = {
            "scheme": parsed.scheme,
            "host": parsed.netloc,
            "path": parsed.path,
        }
        for k, v in parse_qs(parsed.query).items():
            if v:
                out[k] = v[0]
        return out

    @classmethod
    def new_global_before_handler(cls, info: HandlerInfo) -> IntentsManager.HandlerHandle:
        hid = f"intent_{uuid.uuid4().hex[:10]}"
        cls._handlers[hid] = ("before", info)
        return cls.HandlerHandle(hid)

    @classmethod
    def new_global_after_handler(cls, info: HandlerInfo) -> IntentsManager.HandlerHandle:
        hid = f"intent_{uuid.uuid4().hex[:10]}"
        cls._handlers[hid] = ("after", info)
        return cls.HandlerHandle(hid)

    @classmethod
    def unhandle(cls, handler_id: str) -> None:
        cls._handlers.pop(handler_id, None)
