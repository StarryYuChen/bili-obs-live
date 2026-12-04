from __future__ import annotations

import ctypes
import sys
from collections import deque

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from ...achievements.definitions import TIER_COLOR, TIER_LABEL, AchievementDef
from ...paths import asset_path

if sys.platform == "win32":
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.GetWindowLongW.restype = wintypes.LONG
    _user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
    _user32.SetWindowLongW.restype = wintypes.LONG
else:
    _user32 = None


class AchievementPopup(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._queue: deque[tuple[AchievementDef, int]] = deque()
        self._showing = False
        self.setWindowTitle("成就解锁")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.card = QFrame(self)
        self.card.setObjectName("AchievementCard")
        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(18, 14, 20, 14)
        layout.setSpacing(4)
        self.tier_label = QLabel("成就解锁")
        self.tier_label.setObjectName("AchievementTier")
        self.name_label = QLabel("")
        self.name_label.setObjectName("AchievementName")
        self.desc_label = QLabel("")
        self.desc_label.setObjectName("AchievementDesc")
        self.desc_label.setWordWrap(True)
        layout.addWidget(self.tier_label)
        layout.addWidget(self.name_label)
        layout.addWidget(self.desc_label)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.card)
        self.setFixedWidth(390)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(4000)
        self._timer.timeout.connect(self._next)

    def show_achievement(
        self, definition: AchievementDef, count: int, *, sound_enabled: bool = True
    ) -> None:
        if self._showing:
            self._queue.append((definition, count))
            return
        self._display(definition, count, sound_enabled)

    def _display(self, definition: AchievementDef, count: int, sound_enabled: bool) -> None:
        self._showing = True
        color = TIER_COLOR.get(definition.tier, "#fbbf24")
        self.tier_label.setText(f"成就解锁 · {TIER_LABEL.get(definition.tier, definition.tier)}")
        self.tier_label.setStyleSheet(f"color:{color};font-size:12px;")
        suffix = f"  × {count}" if count > 1 else ""
        self.name_label.setText(f"🏆 {definition.name}{suffix}")
        self.desc_label.setText(definition.description)
        self.card.setStyleSheet(
            "QFrame#AchievementCard{"
            "background:rgba(15,23,42,235);"
            f"border:2px solid {color};border-radius:14px;"
            "}"
            "QLabel#AchievementTier{font-size:12px;letter-spacing:1px;}"
            "QLabel#AchievementName{color:#f8fafc;font-size:19px;font-weight:700;}"
            "QLabel#AchievementDesc{color:#cbd5e1;font-size:12px;}"
        )
        self.adjustSize()
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(QPoint(area.right() - self.width() - 24, area.bottom() - self.height() - 24))
        self.show()
        self.raise_()
        self._apply_click_through()
        if sound_enabled:
            self._play_sound()
        self._timer.start()

    def _next(self) -> None:
        self.hide()
        self._showing = False
        if self._queue:
            definition, count = self._queue.popleft()
            self._display(definition, count, True)

    def _apply_click_through(self) -> None:
        if sys.platform != "win32" or _user32 is None:
            return
        hwnd = int(self.winId())
        ex_style = int(_user32.GetWindowLongW(wintypes.HWND(hwnd), -20)) & 0xFFFFFFFF
        ex_style |= 0x00000020 | 0x00080000 | 0x08000000
        _user32.SetWindowLongW(wintypes.HWND(hwnd), -20, wintypes.LONG(ex_style))

    @staticmethod
    def _play_sound() -> None:
        if sys.platform != "win32":
            return
        try:
            import winsound

            path = asset_path("achievement_unlock.wav")
            if path.is_file():
                winsound.PlaySound(
                    str(path),
                    winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
                )
        except Exception:
            pass

    def shutdown(self) -> None:
        self._timer.stop()
        self._queue.clear()
        self.hide()
