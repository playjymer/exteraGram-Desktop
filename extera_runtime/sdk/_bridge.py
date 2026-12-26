"""RuntimeBridge connecting synchronous exteraGram Python plugins to asyncio FastAPI & WebSocket."""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextvars
import threading
import uuid
from typing import Any, Callable


class RuntimeBridge:
    """Thread-safe bridge between plugin SDK calls and the async server / UI."""

    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.plugin_manager: Any = None
        self.gateway_getter: Callable[[], Any] | None = None
        self.event_emitter: Callable[[dict[str, Any]], Any] | None = None
        self.clipboard_handler: Callable[[str], None] | None = None
        self.config_getter: Callable[[], Any] | None = None
        self.active_account: int = 0
        self.hook_account_ctx: contextvars.ContextVar[int | None] = contextvars.ContextVar(
            "extera_hook_account", default=None
        )
        self.executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=8, thread_name_prefix="extera-plugin"
        )
        self._callbacks: dict[str, Callable[..., Any]] = {}
        self._dialogs: dict[str, Any] = {}
        self._lock = threading.RLock()
        self.plugins_dir: str = ""
        self.data_dir: str = ""
        self._plugin_logs_sink: Callable[[dict[str, Any]], None] | None = None
        self._data_store_mutations: list[tuple[str, Any]] = []

    def bind(
        self,
        *,
        loop: asyncio.AbstractEventLoop | None = None,
        plugin_manager: Any = None,
        gateway_getter: Callable[[], Any] | None = None,
        event_emitter: Callable[[dict[str, Any]], Any] | None = None,
        config_getter: Callable[[], Any] | None = None,
        plugins_dir: str = "",
        data_dir: str = "",
        plugin_logs_sink: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        if loop is not None:
            self.loop = loop
        if plugin_manager is not None:
            self.plugin_manager = plugin_manager
        if gateway_getter is not None:
            self.gateway_getter = gateway_getter
        if event_emitter is not None:
            self.event_emitter = event_emitter
        if config_getter is not None:
            self.config_getter = config_getter
        if plugins_dir:
            self.plugins_dir = plugins_dir
        if data_dir:
            self.data_dir = data_dir
        if plugin_logs_sink is not None:
            self._plugin_logs_sink = plugin_logs_sink

    def emit_event(self, payload: dict[str, Any]) -> None:
        """Broadcast a JSON event to connected frontend WebSocket clients safely from any thread."""
        emitter = self.event_emitter
        if emitter is None:
            return
        try:
            coro_or_none = emitter(payload)
            if asyncio.iscoroutine(coro_or_none):
                self._schedule_coro(coro_or_none)
        except Exception:
            pass

    def emit_log(self, record_dict: dict[str, Any]) -> None:
        sink = self._plugin_logs_sink
        if sink is not None:
            try:
                sink(record_dict)
            except Exception:
                pass
        self.emit_event({"type": "plugin_log", "data": record_dict})

    def _schedule_coro(self, coro: Any) -> Any:
        loop = self.loop
        if loop is None or loop.is_closed():
            coro.close()
            return None
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            return loop.create_task(coro)
        return asyncio.run_coroutine_threadsafe(coro, loop)

    def run_coro(self, coro: Any, timeout: float = 15.0) -> Any:
        """Run a coroutine from a worker thread or schedule it safely if called on the event loop."""
        loop = self.loop
        if loop is None or loop.is_closed():
            return asyncio.run(coro)
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            # Never block the active event loop; schedule fire-and-forget.
            return loop.create_task(coro)
        future = asyncio.run_coroutine_threadsafe(coro, loop)
        return future.result(timeout=timeout)

    def register_callback(self, fn: Callable[..., Any]) -> str:
        cb_id = f"cb_{uuid.uuid4().hex[:12]}"
        with self._lock:
            self._callbacks[cb_id] = fn
        return cb_id

    def invoke_callback(self, cb_id: str, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            fn = self._callbacks.get(cb_id)
        if fn is None:
            return None
        return fn(*args, **kwargs)

    def remove_callback(self, cb_id: str) -> None:
        with self._lock:
            self._callbacks.pop(cb_id, None)

    def register_dialog(self, dialog_id: str, builder: Any) -> None:
        with self._lock:
            self._dialogs[dialog_id] = builder

    def get_dialog(self, dialog_id: str) -> Any | None:
        with self._lock:
            return self._dialogs.get(dialog_id)

    def pop_dialog(self, dialog_id: str) -> Any | None:
        with self._lock:
            return self._dialogs.pop(dialog_id, None)

    def get_gateway(self) -> Any | None:
        getter = self.gateway_getter
        return getter() if getter else None


bridge = RuntimeBridge()
