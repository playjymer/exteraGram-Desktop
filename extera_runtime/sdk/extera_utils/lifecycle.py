"""Plugin lifecycle helpers matching extera_utils.lifecycle.pyi."""

from __future__ import annotations

import contextlib
import functools
import threading
from collections.abc import Generator
from typing import Any, Callable

_lock = threading.RLock()
_scopes: dict[str, PluginScope] = {}


class PluginScope:
    def __init__(self, plugin_id: str) -> None:
        self.plugin_id = plugin_id
        self.stop_event = threading.Event()
        self._cleanups: list[Callable[[], Any]] = []

    def close(self) -> None:
        self.stop_event.set()
        for fn in reversed(self._cleanups):
            try:
                fn()
            except Exception:
                pass
        self._cleanups.clear()

    def register_cleanup(self, cleanup: Callable[[], Any]) -> None:
        if self.stop_event.is_set():
            try:
                cleanup()
            except Exception:
                pass
            return
        self._cleanups.append(cleanup)


class ManagedCallback:
    def __init__(
        self,
        fn: Callable[..., Any],
        scope: PluginScope | None = None,
        once: bool = False,
        allow_stopped: bool = False,
        cleanup_task: bool = False,
    ) -> None:
        self._fn = fn
        self.scope = scope
        self._once = once
        self._allow_stopped = allow_stopped
        self._cleanup_task = cleanup_task
        self._cancelled = False
        self._cancel_fn: Callable[[], Any] | None = None

    @property
    def cancelled(self) -> bool:
        return self._cancelled or (
            not self._allow_stopped and self.scope is not None and self.scope.stop_event.is_set()
        )

    def set_cancel(self, cancel: Callable[[], Any]) -> None:
        self._cancel_fn = cancel

    def cancel(self) -> None:
        self._cancelled = True
        if self._cancel_fn:
            try:
                self._cancel_fn()
            except Exception:
                pass

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        if self.cancelled:
            return None
        if self._once:
            self._cancelled = True
        return self._fn(*args, **kwargs)


def begin(plugin_id: str) -> PluginScope:
    with _lock:
        old = _scopes.pop(plugin_id, None)
        if old is not None:
            old.close()
        scope = PluginScope(plugin_id)
        _scopes[plugin_id] = scope
        return scope


def stop(plugin_id: str) -> None:
    with _lock:
        scope = _scopes.pop(plugin_id, None)
    if scope is not None:
        scope.close()


def stop_all() -> None:
    with _lock:
        scopes = list(_scopes.values())
        _scopes.clear()
    for scope in scopes:
        scope.close()


def capture_scope(fn: Callable[..., Any] | None = None) -> Any:
    if fn is None:
        return None
    return fn


def bind(fn: Callable[..., Any], *, once: bool = False) -> ManagedCallback:
    return ManagedCallback(fn, once=once)


@contextlib.contextmanager
def cleanup_context(scope: PluginScope | None) -> Generator[None]:
    try:
        yield
    finally:
        if scope is not None:
            scope.close()


def bind_task(fn: Callable[..., Any], *, once: bool = False, scope: PluginScope | None = None) -> ManagedCallback:
    return ManagedCallback(fn, scope=scope, once=once)


def bind_request(fn: Callable[..., Any]) -> ManagedCallback:
    return ManagedCallback(fn, once=True)
