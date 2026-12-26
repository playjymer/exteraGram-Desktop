"""SDK version metadata matching exteraGram plugins-pysdk v1.4.6.5."""

__version__ = "1.4.6.5"
version = (1, 4, 6, 5)
version_str = __version__
__beta__ = False
beta = __beta__


def check_safemode() -> bool:
    from _bridge import bridge

    if bridge.config_getter:
        try:
            return bool(bridge.config_getter().pluginsSafeMode)
        except Exception:
            pass
    return False
