"""android_utils compatibility module for exteraGram PC."""

from __future__ import annotations

import threading
from typing import Any, Callable

from _bridge import bridge
from log_utils import get_logger

_logger = get_logger("android_utils")


class OnClickListener:
    def __init__(self, fn: Callable[..., Any]) -> None:
        self._fn = fn

    def onClick(self, _view: Any = None) -> None:
        self._fn(_view)


class OnLongClickListener:
    def __init__(self, fn: Callable[..., Any]) -> None:
        self._fn = fn

    def onLongClick(self, _view: Any = None) -> Any:
        return self._fn(_view)


def run_on_ui_thread(func: Callable[..., Any], delay: int = 0) -> None:
    if delay and delay > 0:
        timer = threading.Timer(delay / 1000.0, func)
        timer.daemon = True
        timer.start()
        return
    bridge.executor.submit(func)


def log(data: Any) -> None:
    _logger.info(str(data))


def copy_to_clipboard(text: str) -> None:
    try:
        import pyperclip

        pyperclip.copy(str(text))
    except Exception:
        pass
    bridge.emit_event({"type": "clipboard_copy", "data": {"text": str(text)}})


def R(fn: Callable[..., Any]) -> Callable[..., Any]:
    return fn
