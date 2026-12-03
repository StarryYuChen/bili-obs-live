from __future__ import annotations

import ctypes
import logging
import sys
import time
from collections.abc import Callable
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Qt, Signal
from PySide6.QtWidgets import QApplication, QWidget

logger = logging.getLogger(__name__)

WM_HOTKEY = 0x0312
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
VK_T = 0x54
HOTKEY_ID = 0xB100

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.RegisterHotKey.restype = wintypes.BOOL
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.UnregisterHotKey.restype = wintypes.BOOL


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, callback: Callable[[], None], hotkey_id: int = HOTKEY_ID) -> None:
        super().__init__()
        self._callback = callback
        self._hotkey_id = hotkey_id

    def nativeEventFilter(self, event_type, message):  # noqa: ANN001, ANN201
        if event_type != b"windows_generic_MSG":
            return False
        try:
            msg = wintypes.MSG.from_address(int(message))
        except (TypeError, ValueError):
            return False
        if msg.message == WM_HOTKEY and int(msg.wParam) == self._hotkey_id:
            self._callback()
            return True
        return False


class GlobalHotkey(QObject):
    """Ctrl+Shift+T via RegisterHotKey, with no low-level keyboard hook."""

    triggered = Signal()
    registration_failed = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._holder: QWidget | None = None
        self._filter: _HotkeyFilter | None = None
        self._hwnd = 0
        self._registered = False
        self._last_trigger = 0.0

    @property
    def registered(self) -> bool:
        return self._registered

    def start(self) -> bool:
        if self._registered:
            return True
        if sys.platform != "win32" or QApplication.platformName().lower() != "windows":
            self.registration_failed.emit("全局快捷键仅支持 Windows 原生桌面。")
            return False

        holder = QWidget()
        holder.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        holder.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        holder.resize(1, 1)
        holder.winId()
        holder.hide()
        self._holder = holder
        self._hwnd = int(holder.winId())

        ok = _user32.RegisterHotKey(
            wintypes.HWND(self._hwnd),
            HOTKEY_ID,
            MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT,
            VK_T,
        )
        if not ok:
            error = ctypes.get_last_error()
            self._cleanup_holder()
            message = "全局快捷键注册失败，可能已被其他程序占用。"
            if error == 1409:
                message = "全局快捷键 Ctrl+Shift+T 已被其他程序占用。"
            self.registration_failed.emit(message)
            logger.info("全局快捷键注册失败，Win32 错误码 %s", error)
            return False

        self._filter = _HotkeyFilter(self._on_triggered)
        app = QApplication.instance()
        if app is None:
            self._unregister()
            return False
        app.installNativeEventFilter(self._filter)
        self._registered = True
        logger.info("全局快捷键 Ctrl+Shift+T 已注册")
        return True

    def stop(self) -> None:
        if self._registered:
            self._unregister()
        self._cleanup_holder()

    def _on_triggered(self) -> None:
        now = time.monotonic()
        if now - self._last_trigger < 0.25:
            return
        self._last_trigger = now
        self.triggered.emit()

    def _unregister(self) -> None:
        if self._hwnd:
            _user32.UnregisterHotKey(wintypes.HWND(self._hwnd), HOTKEY_ID)
        app = QApplication.instance()
        if app is not None and self._filter is not None:
            app.removeNativeEventFilter(self._filter)
        self._filter = None
        self._registered = False

    def _cleanup_holder(self) -> None:
        if self._holder is not None:
            self._holder.close()
            self._holder.deleteLater()
            self._holder = None
        self._hwnd = 0
