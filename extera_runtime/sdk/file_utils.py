"""File & FilesController utilities matching exteraGram SDK file_utils.pyi."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable

from _bridge import bridge


def _base_data_dir() -> Path:
    return Path(bridge.data_dir) if bridge.data_dir else Path("data")


def get_plugins_dir() -> str:
    p = Path(bridge.plugins_dir) if bridge.plugins_dir else (_base_data_dir() / "plugins")
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


def get_cache_dir() -> str:
    p = _base_data_dir() / "cache"
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


def get_files_dir() -> str:
    p = _base_data_dir() / "files"
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


def get_images_dir() -> str:
    p = _base_data_dir() / "downloads" / "images"
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


def get_videos_dir() -> str:
    p = _base_data_dir() / "downloads" / "videos"
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


def get_audios_dir() -> str:
    p = _base_data_dir() / "downloads" / "audios"
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


def get_documents_dir() -> str:
    p = _base_data_dir() / "downloads" / "documents"
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


def read_file(file_path: str) -> str | None:
    try:
        return Path(file_path).read_text(encoding="utf-8")
    except Exception:
        return None


def read_file_bytes(file_path: str) -> bytes | None:
    try:
        return Path(file_path).read_bytes()
    except Exception:
        return None


def write_file(file_path: str, content: str) -> None:
    p = Path(file_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


def write_file_bytes(file_path: str, content: bytes) -> None:
    p = Path(file_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(content)


def delete_file(file_path: str) -> bool:
    try:
        p = Path(file_path)
        if p.exists():
            p.unlink()
            return True
    except Exception:
        pass
    return False


def ensure_dir_exists(dir_path: str) -> None:
    Path(dir_path).mkdir(parents=True, exist_ok=True)


def list_dir(
    path: str,
    recursive: bool = False,
    include_files: bool = True,
    include_dirs: bool = False,
    extensions: list[str] | None = None,
) -> list[str]:
    root = Path(path)
    if not root.exists():
        return []
    exts = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in extensions} if extensions else None
    it = root.rglob("*") if recursive else root.iterdir()
    out: list[str] = []
    for entry in it:
        if entry.is_file() and include_files:
            if exts is None or entry.suffix.lower() in exts:
                out.append(str(entry))
        elif entry.is_dir() and include_dirs:
            out.append(str(entry))
    return out


class staticproperty:
    def __init__(self, fget: Callable[[], Any]) -> None:
        self.fget = fget

    def __get__(self, obj: Any, owner: Any) -> Any:
        return self.fget()


class FilesController:
    _handlers: dict[str, tuple[FileInfo, str]] = {}

    @staticproperty
    @staticmethod
    def DIRECT_FILE_ICONS() -> bool:
        return False

    @staticproperty
    @staticmethod
    def SUPPORT_ICONS() -> bool:
        return False

    class Place(Enum):
        UNKNOWN = 1
        ChatActivity = 2
        FilteredSearchView = 3
        SharedMediaLayout = 4
        SearchDownloadsContainer = 5
        ChannelAdminLogActivity = 6

    @dataclass
    class FileInfo:
        ext: str
        on_click: Callable[[FilesController.OnClickArgs], None] = field(compare=False, repr=False)
        whitelist_places: list[FilesController.Place] = field(default_factory=list, kw_only=True)
        blacklist_places: list[FilesController.Place] = field(default_factory=list, kw_only=True)
        get_icon: Callable[[], Any] | None = field(default=None, compare=False, repr=False, kw_only=True)

        def __post_init__(self) -> None:
            self.ext = self.ext.lstrip(".").lower()

    @dataclass
    class OnClickArgs:
        place: FilesController.Place
        file: Any = field(compare=False, repr=False)
        file_name: str = ""
        message: Any = field(default=None, compare=False, repr=False)
        activity: Any = field(default=None, compare=False, repr=False)
        parent_fragment: Any = field(default=None, compare=False, repr=False)

    class ExtensionAlreadyRegistered(Exception):
        def __init__(self, ext: str) -> None:
            super().__init__(f"Extension already registered: {ext}")

    class ExtensionNotRegistered(Exception):
        def __init__(self, ext: str) -> None:
            super().__init__(f"Extension not registered: {ext}")

    class SecretInvalid(Exception):
        def __init__(self, ext: str, secret: str) -> None:
            super().__init__(f"Invalid secret for extension: {ext}")

    @classmethod
    def register(cls, file_info: FileInfo) -> str:
        ext = file_info.ext.lstrip(".").lower()
        if ext in cls._handlers:
            raise cls.ExtensionAlreadyRegistered(ext)
        secret = uuid.uuid4().hex
        cls._handlers[ext] = (file_info, secret)
        return secret

    @classmethod
    def unregister(cls, ext: str, secret: str) -> None:
        key = ext.lstrip(".").lower()
        if key not in cls._handlers:
            raise cls.ExtensionNotRegistered(key)
        _, stored_secret = cls._handlers[key]
        if stored_secret != secret:
            raise cls.SecretInvalid(key, secret)
        cls._handlers.pop(key, None)
