"""hook_utils compatibility layer with desktop target mapping and graceful Android stubs."""

from __future__ import annotations

from typing import Any

from log_utils import get_logger

_logger = get_logger("hook_utils")


class DesktopHookClass:
    """Proxy representing a class found via find_class() on exteraGram PC."""

    def __init__(self, class_name: str, native: bool = False) -> None:
        self.class_name = class_name
        self.native = native
        self._fields: dict[str, Any] = {}

    def getName(self) -> str:
        return self.class_name

    def getDeclaredMethod(self, name: str, *param_types: Any) -> DesktopHookMethod:
        return DesktopHookMethod(self, name)

    def getMethod(self, name: str, *param_types: Any) -> DesktopHookMethod:
        return DesktopHookMethod(self, name)

    def getDeclaredMethods(self) -> list[DesktopHookMethod]:
        return []

    def getDeclaredConstructors(self) -> list[DesktopHookMethod]:
        return []

    def __repr__(self) -> str:
        return f"<DesktopHookClass {self.class_name} native={self.native}>"


class DesktopHookMethod:
    def __init__(self, owner: DesktopHookClass, name: str) -> None:
        self.owner = owner
        self.name = name

    def getName(self) -> str:
        return self.name

    def __repr__(self) -> str:
        return f"<DesktopHookMethod {self.owner.class_name}.{self.name}>"


_PC_TARGETS = {
    "com.exteragram.messenger.ExteraConfig": True,
    "org.telegram.messenger.SendMessagesHelper": True,
    "org.telegram.messenger.MessagesController": True,
    "org.telegram.tgnet.ConnectionsManager": True,
    "org.telegram.ui.ActionBar.ActionBar": True,
    "org.telegram.ui.ActionBar.Theme": True,
    "org.telegram.ui.ChatActivity": True,
    "org.telegram.messenger.MessageObject": True,
}

JavaClass = DesktopHookClass
JavaObject = Any


def find_class(class_name: str) -> DesktopHookClass | None:
    if class_name in _PC_TARGETS:
        return DesktopHookClass(class_name, native=True)
    _logger.debug(f"PC compat shim created for Android class: {class_name}")
    return DesktopHookClass(class_name, native=False)


def get_private_field(obj: Any, field_name: str) -> Any | None:
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(field_name)
    return getattr(obj, field_name, None)


def set_private_field(obj: Any, field_name: str, new_value: Any) -> bool:
    if obj is None:
        return False
    try:
        if isinstance(obj, dict):
            obj[field_name] = new_value
        else:
            setattr(obj, field_name, new_value)
        return True
    except Exception:
        return False


def get_static_private_field(clazz: Any, field_name: str) -> Any | None:
    if isinstance(clazz, DesktopHookClass):
        return clazz._fields.get(field_name)
    return getattr(clazz, field_name, None)


def set_static_private_field(clazz: Any, field_name: str, new_value: Any) -> bool:
    try:
        if isinstance(clazz, DesktopHookClass):
            clazz._fields[field_name] = new_value
        else:
            setattr(clazz, field_name, new_value)
        return True
    except Exception:
        return False
