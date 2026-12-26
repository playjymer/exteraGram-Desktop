"""Core BasePlugin & hook API matching exteraGram SDK base_plugin.pyi."""

from __future__ import annotations

import abc
import functools
import threading
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

import plugin_settings
from _bridge import bridge
from client_utils import AccountClient, get_client
from file_utils import FilesController
from intents import IntentsManager
from log_utils import Logger, get_logger


@dataclass
class PluginMetadata:
    id: str
    name: str
    description: str
    author: str
    version: str
    icon: str
    min_version: str
    requirements: list[str]


class HookStrategy(Enum):
    DEFAULT = "DEFAULT"
    CONTINUE = "DEFAULT"
    NONE = "DEFAULT"
    MODIFY = "MODIFY"
    MODIFY_FINAL = "MODIFY_FINAL"
    CANCEL = "CANCEL"


class IntentHookType(Enum):
    BEFORE = 0
    AFTER = 1


@dataclass
class HookResult:
    strategy: HookStrategy = HookStrategy.DEFAULT
    request: Any = None
    response: Any = None
    update: Any = None
    updates: Any = None
    error: Any = None
    params: Any = None

    # Convenience class attributes used by some community plugins
    CONTINUE: HookResult = None  # type: ignore[assignment]
    CANCEL: HookResult = None  # type: ignore[assignment]


HookResult.CONTINUE = HookResult(strategy=HookStrategy.DEFAULT)
HookResult.CANCEL = HookResult(strategy=HookStrategy.CANCEL)


class PluginError(Exception):
    def __init__(self, message: str, plugin_id: str | None = None) -> None:
        super().__init__(message)
        self.plugin_id = plugin_id


class XposedHook(abc.ABC):
    pass


class MethodReplacement(XposedHook, metaclass=abc.ABCMeta):
    @abc.abstractmethod
    def replace_hooked_method(self, param: Any) -> Any:
        raise NotImplementedError


class MethodHook(XposedHook):
    def before_hooked_method(self, param: Any) -> None:
        pass

    def after_hooked_method(self, param: Any) -> None:
        pass


class _UnhookHandle:
    def __init__(self, target: Any, hook: Any, plugin: BasePlugin) -> None:
        self.target = target
        self.hook = hook
        self.plugin = plugin

    def unhook(self) -> None:
        self.plugin.unhook_method(self)


class BaseHook(MethodHook):
    def __init__(
        self,
        plugin: BasePlugin | None = None,
        *,
        before: Callable[..., Any] | None = None,
        after: Callable[..., Any] | None = None,
        before_filters: list[Any] | None = None,
        after_filters: list[Any] | None = None,
    ) -> None:
        self.plugin = plugin
        self.before = before
        self.after = after
        self.before_filters = before_filters or []
        self.after_filters = after_filters or []

    def before_hooked_method(self, param: Any) -> None:
        if self.before:
            self.before(param)

    def after_hooked_method(self, param: Any) -> None:
        if self.after:
            self.after(param)


class AppEvent(Enum):
    START = "app_start"
    STOP = "app_stop"
    PAUSE = "app_pause"
    RESUME = "app_resume"


class MenuItemType(Enum):
    MESSAGE_CONTEXT_MENU = "message_context_menu"
    DRAWER_MENU = "drawer_menu"
    MAIN_MENU = "main_menu"
    CHAT_ACTION_MENU = "chat_action_menu"
    PROFILE_ACTION_MENU = "profile_action_menu"


@dataclass
class MenuItemData:
    menu_type: MenuItemType
    text: str
    on_click: Callable[[dict[str, Any]], None]
    item_id: str | None = None
    icon: str | None = None
    subtext: str | None = None
    condition: str | None = None
    priority: int = 0


@dataclass
class HookFilterData:
    filter_type: str
    arg_index: int | None = None
    or_filters: Any | None = None
    mvel_expression: str | None = None
    instance_of: Any | None = None
    object: Any = None

    def to_java_filter(self) -> HookFilterData:
        return self


class HookFilter(Enum):
    RESULT_IS_NULL = "result_is_null"
    RESULT_IS_TRUE = "result_is_true"
    RESULT_IS_FALSE = "result_is_false"
    RESULT_NOT_NULL = "result_not_null"

    @property
    def filter_data(self) -> HookFilterData:
        return HookFilterData(filter_type=self.value)

    @staticmethod
    def ResultIsInstanceOf(clazz: Any) -> HookFilterData:
        return HookFilterData("result_is_instance_of", instance_of=clazz)

    @staticmethod
    def ResultEqual(value: Any) -> HookFilterData:
        return HookFilterData("result_equal", object=value)

    @staticmethod
    def ResultNotEqual(value: Any) -> HookFilterData:
        return HookFilterData("result_not_equal", object=value)

    @staticmethod
    def ArgumentIsNull(index: int) -> HookFilterData:
        return HookFilterData("argument_is_null", arg_index=index)

    @staticmethod
    def ArgumentIsTrue(index: int) -> HookFilterData:
        return HookFilterData("argument_is_true", arg_index=index)

    @staticmethod
    def ArgumentIsFalse(index: int) -> HookFilterData:
        return HookFilterData("argument_is_false", arg_index=index)

    @staticmethod
    def ArgumentNotNull(index: int) -> HookFilterData:
        return HookFilterData("argument_not_null", arg_index=index)

    @staticmethod
    def ArgumentIsInstanceOf(index: int, clazz: Any) -> HookFilterData:
        return HookFilterData("argument_is_instance_of", arg_index=index, instance_of=clazz)

    @staticmethod
    def ArgumentEqual(index: int, value: Any) -> HookFilterData:
        return HookFilterData("argument_equal", arg_index=index, object=value)

    @staticmethod
    def ArgumentNotEqual(index: int, value: Any) -> HookFilterData:
        return HookFilterData("argument_not_equal", arg_index=index, object=value)

    @staticmethod
    def Condition(condition: str, object: Any = None) -> HookFilterData:
        return HookFilterData("condition", mvel_expression=condition, object=object)

    @staticmethod
    def Or(*filters: Any) -> HookFilterData:
        return HookFilterData("or", or_filters=list(filters))


def hook_filters(*filters: Any) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        setattr(fn, "__hook_filters__", list(filters))
        return fn

    return decorator


def _while_plugin_active(fn: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(fn)
    def wrapper(self: BasePlugin, *args: Any, **kwargs: Any) -> Any:
        if self._stop_event.is_set():
            return None
        return fn(self, *args, **kwargs)

    return wrapper


class BasePlugin:
    id: str = ""
    name: str = ""
    description: str = ""
    author: str = ""
    min_version: str = ""
    version: str = "1.0.0"
    requirements: list[str] = []
    icon: str | None = None
    error_message: str | None = None
    enabled: bool = False
    initialized: bool = False

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._cleanups: list[Callable[[], Any]] = []
        self._registered_hooks: list[dict[str, Any]] = []
        self._send_message_hook_priority: int | None = None
        self._menu_items: dict[str, MenuItemData] = {}
        self._file_hooks: list[tuple[str, str]] = []
        self._intent_hooks: list[str] = []
        self._xposed_hooks: list[_UnhookHandle] = []
        self._logger: Logger | None = None
        self.requirements = list(self.requirements) if self.requirements else []

    @property
    def stop_event(self) -> threading.Event:
        return self._stop_event

    def register_cleanup(self, cleanup: Callable[[], Any]) -> None:
        if self._stop_event.is_set():
            try:
                cleanup()
            except Exception:
                pass
            return
        self._cleanups.append(cleanup)

    def _run_cleanups(self) -> None:
        self._stop_event.set()
        for fn in reversed(self._cleanups):
            try:
                fn()
            except Exception:
                pass
        self._cleanups.clear()
        for ext, secret in list(self._file_hooks):
            try:
                FilesController.unregister(ext, secret)
            except Exception:
                pass
        self._file_hooks.clear()
        for hid in list(self._intent_hooks):
            IntentsManager.unhandle(hid)
        self._intent_hooks.clear()
        self._menu_items.clear()
        self._registered_hooks.clear()
        self._send_message_hook_priority = None
        self._xposed_hooks.clear()

    def on_plugin_load(self) -> None:
        pass

    def on_plugin_unload(self) -> None:
        pass

    def create_settings(self) -> list[Any]:
        return []

    def on_app_event(self, event_type: AppEvent) -> None:
        pass

    def pre_request_hook(self, request_name: str, account: int, request: Any) -> HookResult:
        return HookResult()

    def post_request_hook(self, request_name: str, account: int, response: Any, error: Any) -> HookResult:
        return HookResult()

    def on_update_hook(self, update_name: str, account: int, update: Any) -> HookResult:
        return HookResult()

    def on_updates_hook(self, container_name: str, account: int, updates: Any) -> HookResult:
        return HookResult()

    def on_send_message_hook(self, account: int, params: Any) -> HookResult:
        return HookResult()

    @_while_plugin_active
    def add_hook(self, name: str, match_substring: bool = False, priority: int = 0) -> None:
        self._registered_hooks = [h for h in self._registered_hooks if h["name"] != name]
        self._registered_hooks.append(
            {"name": name, "match_substring": bool(match_substring), "priority": int(priority)}
        )
        self._registered_hooks.sort(key=lambda x: x["priority"], reverse=True)

    @_while_plugin_active
    def add_on_send_message_hook(self, priority: int = 0) -> None:
        self._send_message_hook_priority = int(priority)

    def remove_hook(self, name: str) -> None:
        if name == "send_message_hook":
            self._send_message_hook_priority = None
            return
        self._registered_hooks = [h for h in self._registered_hooks if h["name"] != name]

    @_while_plugin_active
    def add_file_hook(self, file_info: FilesController.FileInfo) -> str | None:
        secret = FilesController.register(file_info)
        self._file_hooks.append((file_info.ext, secret))
        return secret

    def remove_file_hook(self, ext: str, secret: str) -> None:
        try:
            FilesController.unregister(ext, secret)
        except Exception:
            pass
        self._file_hooks = [(e, s) for e, s in self._file_hooks if not (e == ext.lstrip(".").lower() and s == secret)]

    @_while_plugin_active
    def add_intent_hook(self, info: IntentsManager.HandlerInfo, type: IntentHookType) -> IntentsManager.HandlerHandle | None:
        if type == IntentHookType.BEFORE:
            handle = IntentsManager.new_global_before_handler(info)
        else:
            handle = IntentsManager.new_global_after_handler(info)
        self._intent_hooks.append(handle.handler_id)
        return handle

    def remove_intent_hook(self, handler_id: IntentsManager.HandlerHandle | str) -> None:
        hid = handler_id.handler_id if hasattr(handler_id, "handler_id") else str(handler_id)
        IntentsManager.unhandle(hid)
        self._intent_hooks = [h for h in self._intent_hooks if h != hid]

    def get_setting(self, key: str, default: Any = None) -> Any:
        return plugin_settings.get_setting(self.id or type(self).__name__, key, default)

    def set_setting(self, key: str, value: Any, reload_settings: bool = False) -> None:
        pid = self.id or type(self).__name__
        plugin_settings.set_setting(pid, key, value)
        if reload_settings:
            bridge.emit_event({"type": "plugin_settings_reload", "data": {"plugin_id": pid}})

    def export_settings(self) -> dict[str, Any]:
        return plugin_settings.get_all_settings(self.id or type(self).__name__)

    def import_settings(self, settings: dict[str, Any], reload_settings: bool = True) -> None:
        pid = self.id or type(self).__name__
        plugin_settings.set_all_settings(pid, settings)
        if reload_settings:
            bridge.emit_event({"type": "plugin_settings_reload", "data": {"plugin_id": pid}})

    @_while_plugin_active
    def hook_method(
        self,
        method_or_constructor: Any,
        xposed_hook: Any | None = None,
        priority: int | None = None,
        *,
        before: Callable[..., Any] | None = None,
        after: Callable[..., Any] | None = None,
        before_filters: list[Any] | None = None,
        after_filters: list[Any] | None = None,
    ) -> _UnhookHandle | None:
        hook_obj = xposed_hook or BaseHook(self, before=before, after=after, before_filters=before_filters, after_filters=after_filters)
        handle = _UnhookHandle(method_or_constructor, hook_obj, self)
        self._xposed_hooks.append(handle)
        self.logger.debug(f"Registered PC compat hook on {method_or_constructor}")
        return handle

    @_while_plugin_active
    def hook_all_methods(
        self,
        hook_class: Any,
        method_name: str,
        xposed_hook: Any | None = None,
        priority: int | None = None,
        *,
        before: Callable[..., Any] | None = None,
        after: Callable[..., Any] | None = None,
        before_filters: list[Any] | None = None,
        after_filters: list[Any] | None = None,
    ) -> list[_UnhookHandle]:
        h = self.hook_method(
            f"{hook_class}.{method_name}",
            xposed_hook=xposed_hook,
            priority=priority,
            before=before,
            after=after,
            before_filters=before_filters,
            after_filters=after_filters,
        )
        return [h] if h else []

    @_while_plugin_active
    def hook_all_constructors(
        self,
        hook_class: Any,
        xposed_hook: Any | None = None,
        priority: int | None = None,
        *,
        before: Callable[..., Any] | None = None,
        after: Callable[..., Any] | None = None,
        before_filters: list[Any] | None = None,
        after_filters: list[Any] | None = None,
    ) -> list[_UnhookHandle]:
        h = self.hook_method(
            f"{hook_class}.<init>",
            xposed_hook=xposed_hook,
            priority=priority,
            before=before,
            after=after,
            before_filters=before_filters,
            after_filters=after_filters,
        )
        return [h] if h else []

    def unhook_method(self, unhook: _UnhookHandle) -> None:
        self._xposed_hooks = [h for h in self._xposed_hooks if h is not unhook]

    @property
    def logger(self) -> Logger:
        if self._logger is None:
            self._logger = get_logger(self.id or type(self).__name__)
        return self._logger

    @logger.setter
    def logger(self, value: Logger) -> None:
        self._logger = value

    def log(self, message: str) -> None:
        self.logger.info(str(message))

    def client(self, account: int | None = None) -> AccountClient:
        return get_client(account)

    @_while_plugin_active
    def add_menu_item(self, menu_item_data: MenuItemData) -> str | None:
        item_id = menu_item_data.item_id or f"{self.id}_{uuid.uuid4().hex[:8]}"
        menu_item_data.item_id = item_id
        self._menu_items[item_id] = menu_item_data
        return item_id

    def remove_menu_item(self, item_id: str) -> bool:
        return self._menu_items.pop(item_id, None) is not None
