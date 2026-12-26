"""Persistent ExteraConfig store mirroring upstream exteraGram ExteraConfig.kt (pure stdlib)."""

from __future__ import annotations

import copy
import json
import threading
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

_VALID_LANGS = {"ru", "en"}
_VALID_PROXY_TYPES = {"socks5", "socks4", "http"}
_VALID_THEMES = {"graphite", "amoled", "telegram", "dark", "light", "system"}
_VALID_ICON_PACKS = {"DEFAULT", "SOLAR", "REMIX"}
_VALID_DIVIDERS = {"LINE", "HIDDEN", "SEGMENTS"}
_VALID_TAB_ICONS = {"ICONS_AND_TITLES", "TITLES_ONLY", "ICONS_ONLY"}
_VALID_TAB_COUNTERS = {"ALL", "UNMUTED", "HIDDEN"}
_VALID_GLASS_OUTLINE = {"GLARE", "SOLID", "HIDDEN"}
_VALID_HEADER_BLUR = {"PROGRESSIVE", "DEFAULT", "FADE"}
_VALID_MOTION = {"SPRING", "AOSP", "DEFAULT"}
_VALID_STICKER_TIME = {"DEFAULT", "SIDE", "HIDDEN"}
_VALID_DOUBLE_TAP = {"reply", "reaction", "copy", "forward", "edit", "translate", "none"}
_VALID_BOTTOM_BTN = {"mute", "hide", "discuss"}
_VALID_ANGLE_UNIT = {"DEGREES", "RADIANS"}
_VALID_EXPORT_FMT = {"html", "json"}


def _clamp_int(val: Any, lo: int, hi: int, default: int) -> int:
    try:
        iv = int(val)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, iv))


def _clamp_float(val: Any, lo: float, hi: float, default: float) -> float:
    try:
        fv = float(val)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, fv))


def _choice(val: Any, allowed: set[str], default: str) -> str:
    s = str(val) if val is not None else default
    return s if s in allowed else default


@dataclass
class ExteraConfigModel:
    # General
    language: str = "ru"
    translationProvider: int = 0  # 0=Google, 1=MyMemory, 2=Off
    targetLang: str = "ru"
    disableNumberRounding: bool = False
    formatTimeWithSeconds: bool = False
    relativeLastSeen: bool = False
    filterZalgo: bool = True
    downloadSpeedBoost: int = 0  # 0=Off, 1=Fast, 2=Extreme
    uploadSpeedBoost: bool = False
    hidePhoneNumber: bool = False
    showIdAndDc: int = 1  # 0=Off, 1=Telegram API, 2=Bot API
    hideArchiveFolder: bool = False
    customSavePath: str = "downloads"
    proxyEnabled: bool = False
    proxyType: str = "socks5"
    proxyHost: str = ""
    proxyPort: int = 1080
    proxyUsername: str = ""
    proxyPassword: str = ""

    # Privacy / Ghost Mode (native tdesktop hooks)
    ghostMode: bool = False
    dontReadMessages: bool = True
    dontReadStories: bool = True
    dontSendTyping: bool = True
    keepOffline: bool = True
    readOnSend: bool = False
    antiRecall: bool = True

    # Appearance (unslop Graphite + #E83030 default)
    themeMode: str = "graphite"
    accentColor: str = "#E83030"
    accentPreset: str = "exteraRed"
    iconPack: str = "DEFAULT"
    avatarCorners: float = 28.0
    singleCornerRadius: bool = False
    sectionRadius: float = 12.0
    dividerStyle: str = "LINE"
    forceSnow: bool = False
    hideActionBarStatus: bool = False
    centerTitle: bool = False
    hideStories: bool = False
    hideFloatingButton: bool = False
    hideDialogsSearchBar: bool = False
    senderMiniAvatars: bool = True
    tabIcons: str = "ICONS_AND_TITLES"
    tabCounterMode: str = "ALL"
    hideAllChats: bool = False
    showFeedTab: bool = True
    showFeedUnreadCounter: bool = True
    squareFab: bool = True
    newSwitchStyle: bool = True
    newSliderStyle: bool = True
    glassMessageMenu: bool = False
    glassOutlineStyle: str = "SOLID"
    headerBlurStyle: str = "DEFAULT"
    transitionAnimation: str = "DEFAULT"
    useSystemFonts: bool = True
    chatWallpaper: str = "solid"

    # Chats
    stickerSize: float = 12.0
    stickerTimeMode: str = "DEFAULT"
    replyColors: bool = True
    replyEmoji: bool = True
    replyBackground: bool = True
    hideReactionsInPrivateChats: bool = False
    hideReactionsInChannels: bool = False
    hideReactionsInGroups: bool = False
    doubleTapAction: str = "reply"
    bottomButton: str = "mute"
    widePostsInFeed: bool = True
    widePostsInChannels: bool = False
    addCommaAfterMention: bool = True
    disableMarkdown: bool = False
    removeMessageTail: bool = True
    replaceEditedWithIcon: bool = True
    showOnlineStatus: bool = True
    showForwardsCount: bool = True
    hideShareButton: bool = False
    showCopyPhotoButton: bool = True
    showSaveMessageButton: bool = True
    showRepeatMessageButton: bool = True
    showDetailsButton: bool = True
    showTranslateButton: bool = True
    alwaysSendInHD: bool = True
    inlineResults: bool = True
    inlineMathResult: bool = True
    inlineCurrencyRates: bool = True
    inlineUnitConversion: bool = True
    inlineTimeZones: bool = True
    inlineTargetCurrency: str = "RUB"
    inlineAngleUnit: str = "DEGREES"
    inlineDigitGrouping: bool = True
    messageExportWatermark: bool = True
    messageExportSource: bool = True
    messageExportAuthors: bool = True
    messageExportTime: bool = True

    # Plugins
    pluginsEngine: bool = True
    pluginsDevMode: bool = True
    pluginsSafeMode: bool = False
    pluginsCompactView: bool = True
    pluginsStaticAnalysis: bool = True
    pinnedPlugins: list[str] = field(default_factory=list)

    # Other
    enableAdBlock: bool = True
    exportFormat: str = "html"
    exportFolder: str = "exports"

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "ExteraConfigModel":
        defaults = cls()
        valid = {f.name for f in fields(cls)}
        kw: dict[str, Any] = {}
        for k, v in raw.items():
            if k not in valid:
                continue
            cur = getattr(defaults, k)
            if isinstance(cur, bool):
                kw[k] = bool(v)
            elif k == "pinnedPlugins":
                kw[k] = [str(x) for x in v] if isinstance(v, list) else []
            elif isinstance(cur, int):
                kw[k] = int(v) if isinstance(v, (int, float, str)) and str(v).lstrip("-").isdigit() else cur
            elif isinstance(cur, float):
                try:
                    kw[k] = float(v)
                except (TypeError, ValueError):
                    kw[k] = cur
            else:
                kw[k] = str(v) if v is not None else cur

        cfg = cls(**kw)
        cfg.language = _choice(cfg.language, _VALID_LANGS, "ru")
        cfg.translationProvider = _clamp_int(cfg.translationProvider, 0, 2, 0)
        cfg.downloadSpeedBoost = _clamp_int(cfg.downloadSpeedBoost, 0, 2, 0)
        cfg.showIdAndDc = _clamp_int(cfg.showIdAndDc, 0, 2, 1)
        cfg.proxyType = _choice(cfg.proxyType, _VALID_PROXY_TYPES, "socks5")
        cfg.proxyPort = _clamp_int(cfg.proxyPort, 1, 65535, 1080)
        cfg.themeMode = _choice(cfg.themeMode, _VALID_THEMES, "graphite")
        cfg.iconPack = _choice(cfg.iconPack, _VALID_ICON_PACKS, "DEFAULT")
        cfg.avatarCorners = _clamp_float(cfg.avatarCorners, 0.0, 28.0, 28.0)
        cfg.sectionRadius = _clamp_float(cfg.sectionRadius, 0.0, 28.0, 12.0)
        cfg.dividerStyle = _choice(cfg.dividerStyle, _VALID_DIVIDERS, "LINE")
        cfg.tabIcons = _choice(cfg.tabIcons, _VALID_TAB_ICONS, "ICONS_AND_TITLES")
        cfg.tabCounterMode = _choice(cfg.tabCounterMode, _VALID_TAB_COUNTERS, "ALL")
        cfg.glassOutlineStyle = _choice(cfg.glassOutlineStyle, _VALID_GLASS_OUTLINE, "SOLID")
        cfg.headerBlurStyle = _choice(cfg.headerBlurStyle, _VALID_HEADER_BLUR, "DEFAULT")
        cfg.transitionAnimation = _choice(cfg.transitionAnimation, _VALID_MOTION, "DEFAULT")
        cfg.stickerSize = _clamp_float(cfg.stickerSize, 8.0, 20.0, 12.0)
        cfg.stickerTimeMode = _choice(cfg.stickerTimeMode, _VALID_STICKER_TIME, "DEFAULT")
        cfg.doubleTapAction = _choice(cfg.doubleTapAction, _VALID_DOUBLE_TAP, "reply")
        cfg.bottomButton = _choice(cfg.bottomButton, _VALID_BOTTOM_BTN, "mute")
        cfg.inlineAngleUnit = _choice(cfg.inlineAngleUnit, _VALID_ANGLE_UNIT, "DEGREES")
        cfg.exportFormat = _choice(cfg.exportFormat, _VALID_EXPORT_FMT, "html")
        return cfg

    def model_dump(self) -> dict[str, Any]:
        return asdict(self)

    def model_copy(self, deep: bool = True) -> "ExteraConfigModel":
        return copy.deepcopy(self) if deep else copy.copy(self)


class ConfigStore:
    """Thread-safe JSON-backed configuration store for exteraGram PC."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        self._config = ExteraConfigModel()
        self._load()

    def _load(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists():
                try:
                    raw = json.loads(self.path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        self._config = ExteraConfigModel.from_dict(raw)
                except Exception:
                    self._config = ExteraConfigModel()
                    self._save_locked()
            else:
                self._save_locked()

    def _save_locked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(self._config.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(self.path)

    def get(self) -> ExteraConfigModel:
        with self._lock:
            return self._config.model_copy(deep=True)

    def get_dict(self) -> dict[str, Any]:
        with self._lock:
            return self._config.model_dump()

    def update(self, patch: dict[str, Any]) -> ExteraConfigModel:
        with self._lock:
            merged = self._config.model_dump()
            valid_keys = {f.name for f in fields(ExteraConfigModel)}
            for k, v in patch.items():
                if k in valid_keys:
                    merged[k] = v
            self._config = ExteraConfigModel.from_dict(merged)
            self._save_locked()
            return self._config.model_copy(deep=True)

    def reset(self) -> ExteraConfigModel:
        with self._lock:
            self._config = ExteraConfigModel()
            self._save_locked()
            return self._config.model_copy(deep=True)

    def export_backup(self, plugin_settings_map: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
        with self._lock:
            return {
                "format": "exteragram-pc-backup",
                "version": 1,
                "config": self._config.model_dump(),
                "plugin_settings": plugin_settings_map or {},
            }

    def import_backup(self, payload: dict[str, Any]) -> tuple[ExteraConfigModel, dict[str, dict[str, Any]]]:
        with self._lock:
            cfg_data = payload.get("config", payload) if isinstance(payload, dict) else {}
            if not isinstance(cfg_data, dict):
                raise ValueError("Invalid backup format: expected config object")
            self._config = ExteraConfigModel.from_dict(cfg_data)
            self._save_locked()
            plugin_settings_map = payload.get("plugin_settings", {}) if isinstance(payload, dict) else {}
            if not isinstance(plugin_settings_map, dict):
                plugin_settings_map = {}
            return self._config.model_copy(deep=True), plugin_settings_map
