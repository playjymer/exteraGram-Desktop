"""AlertDialogBuilder matching exteraGram SDK ui/alert.pyi — renders native <dialog> modals on PC."""

from __future__ import annotations

import uuid
from typing import Any, Callable

from _bridge import bridge


class AlertDialogBuilder:
    ALERT_TYPE_MESSAGE = 0
    ALERT_TYPE_LOADING = 2
    ALERT_TYPE_SPINNER = 3
    BUTTON_POSITIVE = -1
    BUTTON_NEGATIVE = -2
    BUTTON_NEUTRAL = -3

    def __init__(self, context: Any = None, progress_style: int = 0, resources_provider: Any = None) -> None:
        self.dialog_id = f"dlg_{uuid.uuid4().hex[:10]}"
        self.context = context
        self.progress_style = progress_style
        self.title = ""
        self.message = ""
        self.items: list[str] = []
        self.items_listener: Callable[[AlertDialogBuilder, int], None] | None = None
        self.buttons: dict[str, tuple[str, Callable[[AlertDialogBuilder, int], None] | None]] = {}
        self.red_buttons: set[int] = set()
        self.on_dismiss: Callable[[AlertDialogBuilder], None] | None = None
        self.on_cancel: Callable[[AlertDialogBuilder], None] | None = None
        self.cancelable = True
        self.progress = 0
        self._shown = False

    def get_context(self) -> Any:
        return self.context

    def set_title(self, title: str) -> AlertDialogBuilder:
        self.title = str(title)
        return self

    def set_message(self, message: str) -> AlertDialogBuilder:
        self.message = str(message)
        return self

    def set_message_text_view_clickable(self, clickable: bool) -> AlertDialogBuilder:
        return self

    def set_positive_button(
        self, text: str, listener: Callable[[AlertDialogBuilder, int], None] | None = None
    ) -> AlertDialogBuilder:
        self.buttons[str(self.BUTTON_POSITIVE)] = (str(text), listener)
        return self

    def set_negative_button(
        self, text: str, listener: Callable[[AlertDialogBuilder, int], None] | None = None
    ) -> AlertDialogBuilder:
        self.buttons[str(self.BUTTON_NEGATIVE)] = (str(text), listener)
        return self

    def set_neutral_button(
        self, text: str, listener: Callable[[AlertDialogBuilder, int], None] | None = None
    ) -> AlertDialogBuilder:
        self.buttons[str(self.BUTTON_NEUTRAL)] = (str(text), listener)
        return self

    def make_button_red(self, button_type: int) -> AlertDialogBuilder:
        self.red_buttons.add(int(button_type))
        return self

    def set_on_back_button_listener(self, listener: Any) -> AlertDialogBuilder:
        return self

    def set_view(self, view: Any, height: int = -2) -> AlertDialogBuilder:
        if isinstance(view, str) and not self.message:
            self.message = view
        return self

    def set_items(
        self,
        items: list[str],
        listener: Callable[[AlertDialogBuilder, int], None] | None = None,
        icons: list[Any] | None = None,
    ) -> AlertDialogBuilder:
        self.items = [str(i) for i in items]
        self.items_listener = listener
        return self

    def set_on_dismiss_listener(
        self, listener: Callable[[AlertDialogBuilder], None] | None = None
    ) -> AlertDialogBuilder:
        self.on_dismiss = listener
        return self

    def set_on_cancel_listener(
        self, listener: Callable[[AlertDialogBuilder], None] | None = None
    ) -> AlertDialogBuilder:
        self.on_cancel = listener
        return self

    def set_top_image(self, res_id: Any, background_color: int = 0) -> AlertDialogBuilder:
        return self

    def set_top_drawable(self, drawable: Any, background_color: int = 0) -> AlertDialogBuilder:
        return self

    def set_top_animation(self, *args: Any, **kwargs: Any) -> AlertDialogBuilder:
        return self

    def set_top_animation_is_new(self, is_new: bool) -> AlertDialogBuilder:
        return self

    def set_dim_enabled(self, enabled: bool) -> AlertDialogBuilder:
        return self

    def set_dialog_button_color_key(self, theme_key: Any) -> AlertDialogBuilder:
        return self

    def set_blurred_background(self, blur: bool, blur_behind_if_possible: bool = True) -> AlertDialogBuilder:
        return self

    def set_progress(self, progress: int) -> None:
        self.progress = int(progress)

    def set_cancelable(self, cancelable: bool) -> None:
        self.cancelable = bool(cancelable)

    def set_canceled_on_touch_outside(self, cancel: bool) -> None:
        self.cancelable = bool(cancel)

    def get_dialog(self) -> AlertDialogBuilder:
        return self

    def get_button(self, button_type: int) -> Any:
        return None

    def to_payload(self) -> dict[str, Any]:
        return {
            "id": self.dialog_id,
            "title": self.title,
            "message": self.message,
            "items": self.items,
            "cancelable": self.cancelable,
            "buttons": [
                {
                    "type": int(btn_type),
                    "text": label,
                    "red": int(btn_type) in self.red_buttons,
                }
                for btn_type, (label, _) in self.buttons.items()
            ],
        }

    def create(self) -> AlertDialogBuilder:
        bridge.register_dialog(self.dialog_id, self)
        return self

    def show(self) -> AlertDialogBuilder:
        self.create()
        self._shown = True
        bridge.emit_event({"type": "plugin_dialog", "data": self.to_payload()})
        return self

    def dismiss(self) -> None:
        bridge.pop_dialog(self.dialog_id)
        bridge.emit_event({"type": "plugin_dialog_dismiss", "data": {"id": self.dialog_id}})
        if self.on_dismiss:
            try:
                self.on_dismiss(self)
            except Exception:
                pass

    def handle_action(self, action: str, value: Any = None) -> None:
        if action == "button":
            btn_key = str(value)
            entry = self.buttons.get(btn_key)
            if entry and entry[1]:
                entry[1](self, int(value))
            self.dismiss()
        elif action == "item":
            idx = int(value)
            if self.items_listener:
                self.items_listener(self, idx)
            self.dismiss()
        elif action == "cancel":
            if self.on_cancel:
                try:
                    self.on_cancel(self)
                except Exception:
                    pass
            self.dismiss()
        else:
            self.dismiss()
