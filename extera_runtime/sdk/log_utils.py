"""Logging utilities matching exteraGram SDK log_utils.pyi."""

from __future__ import annotations

import inspect
import time
import traceback
import types
from enum import IntEnum
from typing import Any, Callable

from _bridge import bridge

__all__ = ["LogLevel", "LogRecord", "Logger", "get_logger", "dump"]


class LogLevel(IntEnum):
    VERBOSE = 2
    DEBUG = 3
    INFO = 4
    WARNING = 5
    ERROR = 6
    OFF = 100


def _normalize_level(level: LogLevel | int | str) -> LogLevel:
    if isinstance(level, LogLevel):
        return level
    if isinstance(level, str):
        return LogLevel[level.upper()]
    return LogLevel(level)


class LogRecord:
    def __init__(
        self,
        level: LogLevel,
        tag: str,
        message: str,
        location: str | None,
        tb: str | None,
        created: float,
    ) -> None:
        self.level = level
        self.tag = tag
        self.message = message
        self.location = location
        self.traceback = tb
        self.created = created

    @property
    def text(self) -> str:
        loc = f" ({self.location})" if self.location else ""
        base = f"[{self.level.name}] [{self.tag}]{loc}: {self.message}"
        return f"{base}\n{self.traceback}" if self.traceback else base

    def to_dict(self) -> dict[str, Any]:
        return {
            "level": self.level.name,
            "tag": self.tag,
            "message": self.message,
            "location": self.location,
            "traceback": self.traceback,
            "created": self.created,
            "text": self.text,
        }


class _Timer:
    def __init__(self, logger: Logger, label: str, level: LogLevel) -> None:
        self._logger = logger
        self._label = label
        self._level = level
        self._start = 0.0

    def __enter__(self) -> _Timer:
        self._start = time.perf_counter()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: types.TracebackType | None,
    ) -> None:
        ms = (time.perf_counter() - self._start) * 1000.0
        if exc is not None:
            self._logger.log(self._level, f"{self._label} failed in {ms:.2f}ms: {exc}")
        else:
            self._logger.log(self._level, f"{self._label} finished in {ms:.2f}ms")


class _Dumper:
    def __init__(self, depth: int = 2, max_items: int = 20) -> None:
        self.depth = depth
        self.max_items = max_items

    def render(self, obj: Any, _lvl: int = 0) -> str:
        if _lvl >= self.depth:
            return repr(obj)
        if isinstance(obj, dict):
            items = list(obj.items())[: self.max_items]
            body = ", ".join(f"{k!r}: {self.render(v, _lvl + 1)}" for k, v in items)
            more = ", ..." if len(obj) > self.max_items else ""
            return "{" + body + more + "}"
        if isinstance(obj, (list, tuple, set)):
            seq = list(obj)[: self.max_items]
            body = ", ".join(self.render(x, _lvl + 1) for x in seq)
            more = ", ..." if len(obj) > self.max_items else ""
            return f"{type(obj).__name__}([{body}{more}])"
        return repr(obj)


def dump(obj: Any, depth: int = 2, max_items: int = 20) -> str:
    return _Dumper(depth=depth, max_items=max_items).render(obj)


class Logger:
    def __init__(self, tag: str, *, show_location: bool = True) -> None:
        self._tag = tag
        self._show_location = show_location
        self._level: LogLevel | None = LogLevel.DEBUG
        self._handlers: list[Callable[[LogRecord], Any]] = []

    @property
    def tag(self) -> str:
        return self._tag

    @property
    def level(self) -> LogLevel | None:
        return self._level

    @level.setter
    def level(self, value: LogLevel | int | str | None) -> None:
        self._level = _normalize_level(value) if value is not None else None

    @property
    def effective_level(self) -> LogLevel:
        return self._level if self._level is not None else LogLevel.INFO

    def is_enabled_for(self, level: LogLevel | int | str) -> bool:
        return _normalize_level(level) >= self.effective_level

    def child(self, name: str) -> Logger:
        return Logger(f"{self._tag}.{name}", show_location=self._show_location)

    def _emit(
        self,
        level: LogLevel,
        msg: Any,
        args: tuple[Any, ...],
        exc_info: Any = None,
        stacklevel: int = 2,
    ) -> None:
        if not self.is_enabled_for(level):
            return
        text = str(msg)
        if args:
            try:
                text = text % args
            except Exception:
                text = " ".join([text, *(str(a) for a in args)])

        location: str | None = None
        if self._show_location:
            try:
                frame = inspect.currentframe()
                for _ in range(stacklevel + 1):
                    if frame is None:
                        break
                    frame = frame.f_back
                if frame is not None:
                    location = f"{frame.f_code.co_name}:{frame.f_lineno}"
            except Exception:
                location = None

        tb_text: str | None = None
        if exc_info:
            if isinstance(exc_info, BaseException):
                tb_text = "".join(traceback.format_exception(type(exc_info), exc_info, exc_info.__traceback__))
            else:
                tb_text = traceback.format_exc()

        record = LogRecord(level, self._tag, text, location, tb_text, time.time())
        for handler in list(self._handlers):
            try:
                handler(record)
            except Exception:
                pass
        bridge.emit_log(record.to_dict())

    def verbose(self, msg: Any, *args: Any, exc_info: Any = None, stacklevel: int = 1) -> None:
        self._emit(LogLevel.VERBOSE, msg, args, exc_info, stacklevel + 1)

    def debug(self, msg: Any, *args: Any, exc_info: Any = None, stacklevel: int = 1) -> None:
        self._emit(LogLevel.DEBUG, msg, args, exc_info, stacklevel + 1)

    def info(self, msg: Any, *args: Any, exc_info: Any = None, stacklevel: int = 1) -> None:
        self._emit(LogLevel.INFO, msg, args, exc_info, stacklevel + 1)

    def warning(self, msg: Any, *args: Any, exc_info: Any = None, stacklevel: int = 1) -> None:
        self._emit(LogLevel.WARNING, msg, args, exc_info, stacklevel + 1)

    def error(self, msg: Any, *args: Any, exc_info: Any = None, stacklevel: int = 1) -> None:
        self._emit(LogLevel.ERROR, msg, args, exc_info, stacklevel + 1)

    def exception(self, msg: Any, *args: Any, stacklevel: int = 1) -> None:
        self._emit(LogLevel.ERROR, msg, args, True, stacklevel + 1)

    def log(
        self,
        level: LogLevel | int | str,
        msg: Any,
        *args: Any,
        exc_info: Any = None,
        stacklevel: int = 1,
    ) -> None:
        self._emit(_normalize_level(level), msg, args, exc_info, stacklevel + 1)

    def dump(
        self,
        obj: Any,
        label: str | None = None,
        *,
        level: LogLevel | int | str = LogLevel.DEBUG,
        depth: int = 2,
        max_items: int = 20,
        stacklevel: int = 1,
    ) -> None:
        rendered = dump(obj, depth=depth, max_items=max_items)
        msg = f"{label}: {rendered}" if label else rendered
        self._emit(_normalize_level(level), msg, (), None, stacklevel + 1)

    def timed(self, label: str, level: LogLevel | int | str = LogLevel.DEBUG) -> _Timer:
        return _Timer(self, label, _normalize_level(level))

    def add_handler(self, handler: Callable[[LogRecord], Any]) -> None:
        if handler not in self._handlers:
            self._handlers.append(handler)

    def remove_handler(self, handler: Callable[[LogRecord], Any]) -> bool:
        try:
            self._handlers.remove(handler)
            return True
        except ValueError:
            return False


def get_logger(name: str | None = None) -> Logger:
    return Logger(name or "exteraPlugin")
