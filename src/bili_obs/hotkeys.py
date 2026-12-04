from __future__ import annotations

import ctypes
import logging
import sys
import time
from collections.abc import Callable
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QWidget

logger = logging.getLogger(__name__)

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
DEFAULT_OVERLAY_HOTKEY = "Ctrl+Shift+T"
DEFAULT_MIC_HOTKEY = "Ctrl+Shift+M"
OVERLAY_HOTKEY_ID = 0xB100
MIC_HOTKEY_ID = 0xB101

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.RegisterHotKey.restype = wintypes.BOOL
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.UnregisterHotKey.restype = wintypes.BOOL

_NAMED_KEYS = {
    Qt.Key.Key_Space: 0x20,
    Qt.Key.Key_Tab: 0x09,
    Qt.Key.Key_Backspace: 0x08,
    Qt.Key.Key_Return: 0x0D,
    Qt.Key.Key_Enter: 0x0D,
    Qt.Key.Key_Escape: 0x1B,
    Qt.Key.Key_Insert: 0x2D,
    Qt.Key.Key_Delete: 0x2E,
    Qt.Key.Key_Home: 0x24,
    Qt.Key.Key_End: 0x23,
    Qt.Key.Key_PageUp: 0x21,
    Qt.Key.Key_PageDown: 0x22,
    Qt.Key.Key_Left: 0x25,
    Qt.Key.Key_Up: 0x26,
    Qt.Key.Key_Right: 0x27,
    Qt.Key.Key_Down: 0x28,
    Qt.Key.Key_Print: 0x2C,
    Qt.Key.Key_Pause: 0x13,
}


def validate_sequence(sequence: str) -> None:
    _parse_sequence(sequence)


def _parse_sequence(sequence: str) -> tuple[int, int, str]:
    seq = QKeySequence.fromString(
        str(sequence or "").strip(), QKeySequence.SequenceFormat.PortableText
    )
    if seq.count() != 1:
        raise ValueError("请只设置一个组合键")
    combination = seq[0]
    key = combination.key()
    modifiers = combination.keyboardModifiers()
    mod_value = 0
    if modifiers & Qt.KeyboardModifier.ControlModifier:
        mod_value |= MOD_CONTROL
    if modifiers & Qt.KeyboardModifier.ShiftModifier:
        mod_value |= MOD_SHIFT
    if modifiers & Qt.KeyboardModifier.AltModifier:
        mod_value |= MOD_ALT
    if modifiers & Qt.KeyboardModifier.MetaModifier:
        mod_value |= MOD_WIN
    if mod_value == 0:
        raise ValueError("快捷键至少需要一个 Ctrl/Shift/Alt/Win 修饰键")
    if Qt.Key.Key_A <= key <= Qt.Key.Key_Z or Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
        vk = int(key)
    elif Qt.Key.Key_F1 <= key <= Qt.Key.Key_F12:
        vk = 0x70 + int(key - Qt.Key.Key_F1)
    else:
        vk = _NAMED_KEYS.get(Qt.Key(key), 0)
    if not vk:
        raise ValueError("不支持这个按键作为全局快捷键")
    display = QKeySequence(combination).toString(QKeySequence.SequenceFormat.NativeText)
    return mod_value | MOD_NOREPEAT, vk, display


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, callback: Callable[[], None], hotkey_id: int) -> None:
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
    """Configurable RegisterHotKey wrapper; no low-level keyboard hook."""

    triggered = Signal()
    registration_failed = Signal(str)

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        sequence: str = DEFAULT_OVERLAY_HOTKEY,
        hotkey_id: int = OVERLAY_HOTKEY_ID,
    ) -> None:
        super().__init__(parent)
        self._sequence = str(sequence or DEFAULT_OVERLAY_HOTKEY).strip()
        self._hotkey_id = hotkey_id
        self._holder: QWidget | None = None
        self._filter: _HotkeyFilter | None = None
        self._hwnd = 0
        self._registered = False
        self._last_trigger = 0.0
        self._display = self._sequence

    @property
    def registered(self) -> bool:
        return self._registered

    @property
    def sequence(self) -> str:
        return self._sequence

    @property
    def display(self) -> str:
        return self._display

    def set_sequence(self, sequence: str) -> None:
        self.stop()
        self._sequence = str(sequence or "").strip()

    def start(self) -> bool:
        if self._registered:
            return True
        if sys.platform != "win32" or QApplication.platformName().lower() != "windows":
            self.registration_failed.emit("全局快捷键仅支持 Windows 原生桌面。")
            return False
        try:
            modifiers, vk, display = _parse_sequence(self._sequence)
        except ValueError as exc:
            self.registration_failed.emit(str(exc))
            return False
        holder = QWidget()
        holder.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        holder.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        holder.resize(1, 1)
        holder.winId()
        holder.hide()
        self._holder = holder
        self._hwnd = int(holder.winId())
        ok = _user32.RegisterHotKey(wintypes.HWND(self._hwnd), self._hotkey_id, modifiers, vk)
        if not ok:
            error = ctypes.get_last_error()
            self._cleanup_holder()
            message = f"全局快捷键 {display} 注册失败，可能已被其他程序占用。"
            self.registration_failed.emit(message)
            logger.info("全局快捷键注册失败，Win32 错误码 %s", error)
            return False
        self._filter = _HotkeyFilter(self._on_triggered, self._hotkey_id)
        app = QApplication.instance()
        if app is None:
            self._unregister()
            return False
        app.installNativeEventFilter(self._filter)
        self._registered = True
        self._display = display
        logger.info("全局快捷键 %s 已注册", display)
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
            _user32.UnregisterHotKey(wintypes.HWND(self._hwnd), self._hotkey_id)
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
