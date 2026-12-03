from __future__ import annotations


class DanmakuError(Exception):
    """Base class for user-safe danmaku errors."""


class DanmakuAuthError(DanmakuError):
    pass


class DanmakuPacketError(DanmakuError):
    pass
