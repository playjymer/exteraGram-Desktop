"""ui.settings dataclasses matching exteraGram SDK ui/settings.pyi."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


class _SettingsTypes:
    TYPE_SWITCH = "switch"
    TYPE_INPUT = "input"
    TYPE_SELECTOR = "selector"
    TYPE_HEADER = "header"
    TYPE_DIVIDER = "divider"
    TYPE_TEXT = "text"
    TYPE_EDIT_TEXT = "edit_text"
    TYPE_CUSTOM = "custom"


@dataclass
class Switch:
    key: str
    text: str
    default: bool
    subtext: str = ""
    icon: str = ""
    on_change: Callable[[bool], None] | None = field(default=None, compare=False, repr=False)
    type: str = field(default=_SettingsTypes.TYPE_SWITCH, init=False)
    on_long_click: Callable[[Any], None] | None = field(default=None, compare=False, repr=False)
    link_alias: str = ""


@dataclass
class Selector:
    key: str
    text: str
    default: int
    items: list[str]
    icon: str = ""
    on_change: Callable[[int], None] | None = field(default=None, compare=False, repr=False)
    type: str = field(default=_SettingsTypes.TYPE_SELECTOR, init=False)
    on_long_click: Callable[[Any], None] | None = field(default=None, compare=False, repr=False)
    link_alias: str = ""


@dataclass
class Input:
    key: str
    text: str
    default: str = ""
    subtext: str = ""
    icon: str = ""
    on_change: Callable[[str], None] | None = field(default=None, compare=False, repr=False)
    type: str = field(default=_SettingsTypes.TYPE_INPUT, init=False)
    on_long_click: Callable[[Any], None] | None = field(default=None, compare=False, repr=False)
    link_alias: str = ""


@dataclass
class Text:
    text: str
    subtext: str = ""
    icon: str = ""
    accent: bool = False
    red: bool = False
    on_click: Callable[[Any], None] | None = field(default=None, compare=False, repr=False)
    create_sub_fragment: Callable[[], list[Any]] | None = field(default=None, compare=False, repr=False)
    type: str = field(default=_SettingsTypes.TYPE_TEXT, init=False)
    on_long_click: Callable[[Any], None] | None = field(default=None, compare=False, repr=False)
    link_alias: str = ""


@dataclass
class Header:
    text: str
    type: str = field(default=_SettingsTypes.TYPE_HEADER, init=False)


@dataclass
class Divider:
    text: str = ""
    type: str = field(default=_SettingsTypes.TYPE_DIVIDER, init=False)


@dataclass
class EditText:
    key: str
    hint: str
    default: str = ""
    multiline: bool = False
    max_length: int = 0
    mask: str = ""
    on_change: Callable[[str], None] | None = field(default=None, compare=False, repr=False)
    type: str = field(default=_SettingsTypes.TYPE_EDIT_TEXT, init=False)


@dataclass
class Custom:
    type: str = field(default=_SettingsTypes.TYPE_CUSTOM, init=False)
    item: Any = field(default=None, compare=False, repr=False)
    view: Any = field(default=None, compare=False, repr=False)
    factory: Any = field(default=None, compare=False, repr=False)
    factory_args: Any = field(default=None, compare=False, repr=False)
    on_click: Callable[[Any], None] | None = field(default=None, compare=False, repr=False)
    on_long_click: Callable[[Any], None] | None = field(default=None, compare=False, repr=False)
    create_sub_fragment: Callable[[], list[Any]] | None = field(default=None, compare=False, repr=False)
    link_alias: str = ""


class SimpleSettingFactory:
    def __init__(
        self,
        create_view: Callable[..., Any],
        bind_view: Callable[..., Any],
        *,
        is_clickable: bool = False,
        is_shadow: bool = False,
        create_item: Callable[..., Any] | None = None,
        on_click: Callable[..., Any] | None = None,
        on_long_click: Callable[..., Any] | None = None,
        attached_view: Callable[..., Any] | None = None,
        equals: Callable[..., Any] | None = None,
        content_equals: Callable[..., Any] | None = None,
    ) -> None:
        self.create_view = create_view
        self.bind_view = bind_view
        self.is_clickable = is_clickable
        self.is_shadow = is_shadow
        self.create_item = create_item
        self.on_click = on_click
        self.on_long_click = on_long_click
        self.attached_view = attached_view
        self.equals = equals
        self.content_equals = content_equals
        self.instance = self

    def release(self) -> None:
        pass

    def __call__(self, *args: Any, create_sub_fragment: Any = None, link_alias: str = "") -> Custom:
        return Custom(
            factory=self,
            factory_args=args,
            on_click=self.on_click,
            on_long_click=self.on_long_click,
            create_sub_fragment=create_sub_fragment,
            link_alias=link_alias,
        )
