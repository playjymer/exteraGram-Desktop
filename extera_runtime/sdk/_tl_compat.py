"""Telegram TLObject / TLRPC and SendMessageParams compatibility layer for PC plugins."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class TLObject:
    """Minimal compatible base class mirroring org.telegram.tgnet.TLObject."""

    def __init__(self, **kwargs: Any) -> None:
        for k, v in kwargs.items():
            setattr(self, k, v)

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if not k.startswith("_")}

    def __repr__(self) -> str:
        attrs = ", ".join(f"{k}={v!r}" for k, v in self.__dict__.items())
        return f"{self.__class__.__name__}({attrs})"


@dataclass
class SendMessageParams:
    """Outgoing message parameters mirroring exteraGram's SendMessagesHelper.SendMessageParams."""

    message: str = ""
    peer: int | str = 0
    entities: list[Any] = field(default_factory=list)
    replyToMsg: Any = None
    replyToTopMsg: Any = None
    noWebPage: bool = False
    scheduleDate: int = 0
    silent: bool = False
    path: str | None = None
    caption: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def get(self, key: str, default: Any = None) -> Any:
        if hasattr(self, key):
            return getattr(self, key)
        return self.extra.get(key, default)


class TLRPC:
    """Compatible namespace mirroring org.telegram.tgnet.TLRPC."""

    class TL_error(TLObject):
        def __init__(self, code: int = 0, text: str = "") -> None:
            super().__init__(code=code, text=text)

    class TL_messages_setTyping(TLObject):
        pass

    class TL_messages_readHistory(TLObject):
        pass

    class TL_messages_readMessageContents(TLObject):
        pass

    class TL_account_updateStatus(TLObject):
        pass

    class TL_messages_sendMessage(TLObject):
        pass

    class TL_messages_editMessage(TLObject):
        pass

    class TL_messages_deleteMessages(TLObject):
        pass

    class TL_updateNewMessage(TLObject):
        pass

    class TL_updateEditMessage(TLObject):
        pass

    class TL_updateDeleteMessages(TLObject):
        pass

    class TL_updateDeleteChannelMessages(TLObject):
        pass

    class TL_messageEntityBold(TLObject):
        pass

    class TL_messageEntityItalic(TLObject):
        pass

    class TL_messageEntityCode(TLObject):
        pass

    class TL_messageEntityPre(TLObject):
        pass

    class TL_messageEntityStrike(TLObject):
        pass

    class TL_messageEntityUnderline(TLObject):
        pass

    class TL_messageEntitySpoiler(TLObject):
        pass

    class TL_messageEntityTextUrl(TLObject):
        pass

    class TL_messageEntityBlockquote(TLObject):
        pass

    class TL_messageEntityCustomEmoji(TLObject):
        pass
