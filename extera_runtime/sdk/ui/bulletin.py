"""BulletinHelper matching exteraGram SDK ui/bulletin.pyi — emits live UI snackbars."""

from __future__ import annotations

import uuid
from typing import Any, Callable

from _bridge import bridge


class BulletinHelper:
    DURATION_SHORT = 1500
    DURATION_LONG = 2750
    DURATION_PROLONG = 5000

    @classmethod
    def _emit(
        cls,
        kind: str,
        message: str,
        *,
        subtitle: str | None = None,
        duration: int = 2750,
        button_text: str | None = None,
        on_click: Callable[[], None] | None = None,
        on_undo: Callable[[], None] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": f"blt_{uuid.uuid4().hex[:10]}",
            "kind": kind,
            "message": str(message),
            "subtitle": str(subtitle) if subtitle else None,
            "duration": duration,
            "button_text": button_text,
            "callback_id": bridge.register_callback(on_click) if on_click else None,
            "undo_callback_id": bridge.register_callback(on_undo) if on_undo else None,
        }
        bridge.emit_event({"type": "bulletin", "data": payload})
        return payload

    @classmethod
    def show_info(cls, message: str, fragment: Any = None) -> dict[str, Any]:
        return cls._emit("info", message, duration=cls.DURATION_LONG)

    @classmethod
    def show_error(cls, message: str, fragment: Any = None) -> dict[str, Any]:
        return cls._emit("error", message, duration=cls.DURATION_LONG)

    @classmethod
    def show_success(cls, message: str, fragment: Any = None) -> dict[str, Any]:
        return cls._emit("success", message, duration=cls.DURATION_LONG)

    @classmethod
    def show_simple(cls, text: str, icon_res_id: Any = None, fragment: Any = None) -> dict[str, Any]:
        return cls._emit("info", text, duration=cls.DURATION_SHORT)

    @classmethod
    def show_two_line(
        cls, title: str, subtitle: str, icon_res_id: Any = None, fragment: Any = None
    ) -> dict[str, Any]:
        return cls._emit("info", title, subtitle=subtitle, duration=cls.DURATION_LONG)

    @classmethod
    def show_with_button(
        cls,
        text: str,
        icon_res_id: Any,
        button_text: str,
        on_click: Callable[[], None] | None,
        fragment: Any = None,
        duration: int = DURATION_LONG,
    ) -> dict[str, Any]:
        return cls._emit("info", text, button_text=button_text, on_click=on_click, duration=duration)

    @classmethod
    def show_undo(
        cls,
        text: str,
        on_undo: Callable[[], None],
        on_action: Callable[[], None] | None = None,
        subtitle: str | None = None,
        fragment: Any = None,
    ) -> dict[str, Any]:
        return cls._emit(
            "undo",
            text,
            subtitle=subtitle,
            button_text="Отменить",
            on_click=on_action,
            on_undo=on_undo,
            duration=cls.DURATION_PROLONG,
        )

    @classmethod
    def show_copied_to_clipboard(cls, message: str | None = None, fragment: Any = None) -> dict[str, Any]:
        return cls._emit("success", message or "Скопировано в буфер обмена", duration=cls.DURATION_SHORT)

    @classmethod
    def show_link_copied(cls, is_private_link_info: bool = False, fragment: Any = None) -> dict[str, Any]:
        msg = "Приватная ссылка скопирована" if is_private_link_info else "Ссылка скопирована"
        return cls._emit("success", msg, duration=cls.DURATION_SHORT)

    @classmethod
    def show_file_saved_to_gallery(
        cls, is_video: bool = False, amount: int = 1, fragment: Any = None
    ) -> dict[str, Any]:
        label = "Видео сохранено" if is_video else "Фото сохранено"
        return cls._emit("success", f"{label} ({amount})" if amount > 1 else label)

    @classmethod
    def show_file_saved_to_downloads(
        cls, file_type_enum_name: str = "UNKNOWN", amount: int = 1, fragment: Any = None
    ) -> dict[str, Any]:
        return cls._emit("success", f"Сохранено в загрузки ({amount})")
