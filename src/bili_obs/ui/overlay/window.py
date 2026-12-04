from __future__ import annotations

import ctypes
import html
import logging
import sys

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizeGrip,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ...danmaku.models import DanmakuKind, DanmakuMessage
from ...session.controller import AppController
from .hotkey import GlobalHotkey

logger = logging.getLogger(__name__)

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020

if sys.platform == "win32":
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.GetWindowLongW.restype = wintypes.LONG
    _user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
    _user32.SetWindowLongW.restype = wintypes.LONG
    _user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    _user32.SetWindowPos.restype = wintypes.BOOL
else:
    _user32 = None


class _DragBar(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._dragging = False
        self._offset = QPoint()

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.button() != Qt.MouseButton.LeftButton:
            return
        window = self.window()
        handle = window.windowHandle()
        if handle is not None and handle.startSystemMove():
            return
        self._dragging = True
        self._offset = event.globalPosition().toPoint() - window.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if not self._dragging:
            return
        self.window().move(event.globalPosition().toPoint() - self._offset)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        self._dragging = False


class OverlayWindow(QWidget):
    visibility_changed = Signal(bool)
    locked_changed = Signal(bool)
    connection_changed = Signal(bool)
    hotkey_failed = Signal(str)
    closed = Signal()

    def __init__(
        self,
        controller: AppController,
        parent: QWidget | None = None,
        *,
        mock_mode: bool = False,
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.mock_mode = mock_mode
        self._locked = False
        self._restoring = False
        self._shutting_down = False
        self._connected = False

        self.setWindowTitle("BiliOBSLive 弹幕悬浮窗")
        self.setWindowIcon(QApplication.windowIcon())
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMinimumSize(280, 160)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.panel = QFrame()
        self.panel.setObjectName("OverlayPanel")
        self.panel_layout = QVBoxLayout(self.panel)
        self.panel_layout.setContentsMargins(0, 0, 0, 0)
        self.panel_layout.setSpacing(0)
        root.addWidget(self.panel)

        self.header = _DragBar()
        self.header.setObjectName("OverlayHeader")
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(10, 4, 6, 4)
        header_layout.setSpacing(8)

        title = QLabel("弹幕")
        title.setObjectName("OverlayTitle")
        header_layout.addWidget(title)

        self.status_dot = QLabel("●")
        self.status_dot.setObjectName("OverlayDot")
        header_layout.addWidget(self.status_dot)
        self.status_label = QLabel("未连接")
        self.status_label.setObjectName("OverlayStatus")
        self.status_label.setMinimumWidth(60)
        header_layout.addWidget(self.status_label)
        header_layout.addStretch(1)

        self.connect_btn = QToolButton()
        self.connect_btn.setText("连接")
        self.connect_btn.setToolTip("连接/断开当前直播间的弹幕")
        self.connect_btn.clicked.connect(self._toggle_connection)
        header_layout.addWidget(self.connect_btn)

        self.lock_btn = QToolButton()
        self.lock_btn.setText("锁定")
        self.lock_btn.setToolTip("锁定后鼠标点击穿透，使用 Ctrl+Shift+T 解锁")
        self.lock_btn.clicked.connect(lambda: self.set_locked(True))
        header_layout.addWidget(self.lock_btn)

        self.close_btn = QToolButton()
        self.close_btn.setText("×")
        self.close_btn.setToolTip("隐藏悬浮窗")
        self.close_btn.clicked.connect(self.hide_overlay)
        header_layout.addWidget(self.close_btn)
        self.panel_layout.addWidget(self.header)

        self.text = QTextBrowser()
        self.text.setObjectName("OverlayText")
        self.text.setOpenExternalLinks(False)
        self.text.setReadOnly(True)
        self.text.setFrameShape(QFrame.Shape.NoFrame)
        self.text.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.text.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.text.setPlaceholderText("等待弹幕连接…")
        self.text.document().setMaximumBlockCount(200)
        self.text.document().setDocumentMargin(6)
        self.panel_layout.addWidget(self.text, 1)

        self.composer = QFrame()
        self.composer.setObjectName("OverlayComposer")
        composer_layout = QHBoxLayout(self.composer)
        composer_layout.setContentsMargins(8, 5, 8, 7)
        composer_layout.setSpacing(6)
        self.send_edit = QLineEdit()
        self.send_edit.setMaxLength(20)
        self.send_edit.setPlaceholderText("快捷弹幕…")
        self.send_edit.returnPressed.connect(self._send_danmaku)
        composer_layout.addWidget(self.send_edit, 1)
        self.send_btn = QToolButton()
        self.send_btn.setText("发送")
        self.send_btn.clicked.connect(self._send_danmaku)
        composer_layout.addWidget(self.send_btn)
        self.send_status = QLabel("")
        self.send_status.setObjectName("TinyMuted")
        self.send_status.setMaximumWidth(90)
        composer_layout.addWidget(self.send_status)
        self.panel_layout.addWidget(self.composer)

        self.grip = QSizeGrip(self.panel)
        self.grip.setFixedSize(16, 16)
        self.grip.setToolTip("拖动调整大小")
        self.grip.hide()

        self.hotkey = GlobalHotkey(self)
        self.hotkey.triggered.connect(self._on_hotkey)
        self.hotkey.registration_failed.connect(self._on_hotkey_failed)
        self.controller.danmaku_send_result.connect(self._on_send_result)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(450)
        self._save_timer.timeout.connect(self._save_geometry)

        self._restore_geometry()
        self._apply_text_style()
        self._apply_panel_style()
        self._sync_connection_button()

        if controller.settings.overlay_hotkey_enabled:
            self._start_hotkey()
        self.set_locked(controller.settings.overlay_locked, save=False)

    @property
    def is_locked(self) -> bool:
        return self._locked

    @property
    def is_connected(self) -> bool:
        return self._connected

    # ------------------------------------------------------------- geometry
    def _screen_available(self) -> QRect:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return QRect(0, 0, 1280, 720)
        return screen.availableGeometry()

    def _default_geometry(self) -> QRect:
        available = self._screen_available()
        width = min(max(320, self.controller.settings.overlay_w), max(320, available.width() - 40))
        height = min(
            max(200, self.controller.settings.overlay_h), max(200, available.height() - 40)
        )
        x = available.right() - width - 24
        y = available.bottom() - height - 24
        return QRect(x, y, width, height)

    def _restore_geometry(self) -> None:
        self._restoring = True
        try:
            settings = self.controller.settings
            rect = QRect(
                settings.overlay_x if settings.overlay_x is not None else -1,
                settings.overlay_y if settings.overlay_y is not None else -1,
                max(280, settings.overlay_w),
                max(160, settings.overlay_h),
            )
            valid = False
            if settings.overlay_x is not None and settings.overlay_y is not None:
                for screen in QGuiApplication.screens():
                    intersection = screen.availableGeometry().intersected(rect)
                    if intersection.width() >= 60 and intersection.height() >= 40:
                        valid = True
                        break
            if not valid:
                rect = self._default_geometry()
            self.setGeometry(rect)
        finally:
            self._restoring = False

    def reset_position(self) -> None:
        self.setGeometry(self._default_geometry())
        self._save_geometry()
        if not self.isVisible():
            self.show_overlay()

    def _schedule_save_geometry(self) -> None:
        if not self._restoring and not self._shutting_down:
            self._save_timer.start()

    def _save_geometry(self) -> None:
        if self._restoring:
            return
        geometry = self.geometry()
        self.controller.update_overlay_settings(
            overlay_x=geometry.x(),
            overlay_y=geometry.y(),
            overlay_w=geometry.width(),
            overlay_h=geometry.height(),
        )

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().resizeEvent(event)
        self.grip.move(
            self.panel.width() - self.grip.width() - 2, self.panel.height() - self.grip.height() - 2
        )
        self.grip.raise_()
        self._schedule_save_geometry()

    def moveEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().moveEvent(event)
        self._schedule_save_geometry()

    # --------------------------------------------------------------- visuals
    def _apply_text_style(self) -> None:
        size = self.controller.settings.overlay_font_size
        self.text.setStyleSheet(
            "QTextBrowser#OverlayText {"
            "background: transparent;"
            "border: none;"
            "color: #e2e8f0;"
            f"font-size: {size}px;"
            "padding: 7px 10px;"
            "}"
        )

    def _apply_panel_style(self) -> None:
        opacity = max(30, min(100, self.controller.settings.overlay_opacity))
        alpha = round(255 * opacity / 100)
        border = "none" if self._locked else "1px solid rgba(148, 163, 184, 90)"
        radius = 8 if self._locked else 12
        self.panel.setStyleSheet(
            "QFrame#OverlayPanel {"
            f"background-color: rgba(15, 23, 42, {alpha});"
            f"border: {border};"
            f"border-radius: {radius}px;"
            "}"
            "QFrame#OverlayHeader {"
            "background-color: rgba(30, 41, 59, 220);"
            "border-top-left-radius: 10px;"
            "border-top-right-radius: 10px;"
            "}"
            "QLabel#OverlayTitle { color: #f8fafc; font-weight: 700; font-size: 12px; }"
            "QLabel#OverlayStatus { color: #cbd5e1; font-size: 11px; }"
            "QLabel#OverlayDot { color: #64748b; font-size: 12px; }"
            "QToolButton { color: #e2e8f0; padding: 3px 6px; border-radius: 5px; }"
            "QToolButton:hover { background: rgba(148, 163, 184, 60); }"
        )

    def set_opacity(self, value: int) -> None:
        value = max(30, min(100, int(value)))
        self.controller.update_overlay_settings(overlay_opacity=value)
        self._apply_panel_style()

    def set_font_size(self, value: int) -> None:
        value = max(10, min(28, int(value)))
        self.controller.update_overlay_settings(overlay_font_size=value)
        self._apply_text_style()

    # ---------------------------------------------------------------- locking
    def set_locked(self, locked: bool, *, save: bool = True) -> None:
        locked = bool(locked)
        was_visible = self.isVisible()
        changed = self._locked != locked
        self._locked = locked
        self.header.setVisible(not locked)
        self.composer.setVisible(not locked)
        self.grip.setVisible(not locked)
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, locked)
        self._apply_panel_style()
        if was_visible:
            self.show()
            self.raise_()
            if not locked:
                self.activateWindow()
        self._apply_win32_click_through()
        if save:
            self.controller.update_overlay_settings(overlay_locked=locked)
        if changed:
            self.locked_changed.emit(locked)

    def toggle_lock(self) -> None:
        self.set_locked(not self._locked)

    def _apply_win32_click_through(self) -> None:
        if (
            sys.platform != "win32"
            or QApplication.platformName().lower() != "windows"
            or _user32 is None
        ):
            return
        hwnd = int(self.winId())
        if not hwnd:
            return
        style = int(_user32.GetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE)) & 0xFFFFFFFF
        if self._locked:
            style |= WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_NOACTIVATE
        else:
            style &= ~WS_EX_TRANSPARENT
            style &= ~WS_EX_NOACTIVATE
            style |= WS_EX_LAYERED
        _user32.SetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE, wintypes.LONG(style))
        _user32.SetWindowPos(
            wintypes.HWND(hwnd),
            wintypes.HWND(HWND_TOPMOST),
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED,
        )

    # -------------------------------------------------------------- messages
    def append_message(self, message: object) -> None:
        if not isinstance(message, DanmakuMessage):
            return
        if message.kind is DanmakuKind.DANMU:
            line = self._danmu_html(message)
        elif message.kind is DanmakuKind.GIFT:
            line = self._gift_html(message)
        elif message.kind is DanmakuKind.SUPER_CHAT:
            line = self._super_chat_html(message)
        elif message.kind is DanmakuKind.GUARD:
            line = self._guard_html(message)
        elif message.kind is DanmakuKind.INTERACT:
            line = self._interact_html(message)
        else:
            return
        self.text.append(line)
        scrollbar = self.text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    @staticmethod
    def _name(name: str) -> str:
        return f"<b style='color:#f8fafc;'>{html.escape(name, quote=False)}</b>"

    @staticmethod
    def _badge(message: DanmakuMessage) -> str:
        if not message.badge_name:
            return ""
        label = html.escape(message.badge_name, quote=False)
        level = f"{message.badge_level}" if message.badge_level else ""
        return f"<span style='color:#7dd3fc;'>[{label}{level}]</span> "

    def _danmu_html(self, message: DanmakuMessage) -> str:
        text = html.escape(message.text, quote=False)
        return (
            f"<span style='color:#94a3b8;'>弹幕</span> "
            f"{self._badge(message)}{self._name(message.uname)}"
            f"<span style='color:#cbd5e1;'>：{text}</span>"
        )

    def _gift_html(self, message: DanmakuMessage) -> str:
        kind = "付费" if message.is_paid else "免费"
        color = "#fbbf24" if message.is_paid else "#94a3b8"
        gift = html.escape(message.gift_name, quote=False)
        return (
            f"<span style='color:{color};'>[礼物·{kind}]</span> "
            f"{self._name(message.uname)} 投喂 {gift} × {message.gift_count}"
        )

    def _super_chat_html(self, message: DanmakuMessage) -> str:
        text = html.escape(message.text, quote=False)
        price = f" ¥{message.price:g}" if message.price else ""
        return (
            f"<span style='color:#fb7185;'>【醒目留言{price}】</span>"
            f"{self._name(message.uname)}<span style='color:#fecdd3;'>：{text}</span>"
        )

    def _guard_html(self, message: DanmakuMessage) -> str:
        guard = html.escape(message.gift_name, quote=False)
        count = f" × {message.gift_count}" if message.gift_count > 1 else ""
        return (
            f"<span style='color:#c084fc;'>【上舰】</span>"
            f"{self._name(message.uname)} 开通了 {guard}{count}"
        )

    def _interact_html(self, message: DanmakuMessage) -> str:
        action = html.escape(message.text, quote=False)
        return (
            f"<span style='color:#38bdf8;'>【进房】</span>"
            f"{self._badge(message)}{self._name(message.uname)} {action}"
        )

    def _send_danmaku(self) -> None:
        text = self.send_edit.text().strip()
        if not text:
            return
        self.send_btn.setEnabled(False)
        self.send_status.setText("发送中…")
        self.controller.send_danmaku(text)

    def _on_send_result(self, ok: bool, message: str) -> None:
        self.send_btn.setEnabled(True)
        self.send_status.setText("已发送" if ok else message)
        if ok:
            self.send_edit.clear()

    # ------------------------------------------------------------ connection
    def _toggle_connection(self) -> None:
        if self.mock_mode:
            return
        if self.controller.danmaku.is_running:
            self.controller.disconnect_danmaku()
        else:
            self.controller.connect_danmaku()

    def set_connected(self, connected: bool) -> None:
        self._connected = bool(connected)
        self._sync_connection_button()
        self.connection_changed.emit(self._connected)

    def set_status(self, status: str) -> None:
        self.status_label.setText(status)
        self.status_label.setToolTip(status)
        self._sync_connection_button()

    def _sync_connection_button(self) -> None:
        if self.mock_mode:
            self.connect_btn.setText("Mock")
            self.connect_btn.setEnabled(False)
            return
        running = self.controller.danmaku.is_running
        self.connect_btn.setText("断开" if running else "连接")
        self.connect_btn.setToolTip("断开弹幕连接" if running else "连接当前直播间弹幕")
        self.status_dot.setStyleSheet("color: #22c55e;" if self._connected else "color: #64748b;")

    # --------------------------------------------------------------- hotkey
    def _start_hotkey(self) -> None:
        if not self.controller.settings.overlay_hotkey_enabled:
            return
        if not self.hotkey.start():
            return

    def set_hotkey_enabled(self, enabled: bool) -> None:
        self.controller.update_overlay_settings(overlay_hotkey_enabled=bool(enabled))
        if enabled:
            self._start_hotkey()
        else:
            self.hotkey.stop()

    def _on_hotkey(self) -> None:
        if not self.isVisible():
            self.show_overlay()
            self.set_locked(False)
            return
        self.toggle_lock()

    def _on_hotkey_failed(self, message: str) -> None:
        logger.info("悬浮窗全局快捷键不可用：%s", message)
        self.hotkey_failed.emit(message)

    # -------------------------------------------------------------- visibility
    def show_overlay(self) -> None:
        self.set_locked(self._locked, save=False)
        self.show()
        self.raise_()
        self._apply_win32_click_through()
        self.controller.update_overlay_settings(overlay_visible=True)
        self.visibility_changed.emit(True)

    def hide_overlay(self) -> None:
        self.hide()
        self.controller.update_overlay_settings(overlay_visible=False)
        self.visibility_changed.emit(False)

    def shutdown(self) -> None:
        self._shutting_down = True
        self.hotkey.stop()
        self._save_geometry()
        self.close()

    def closeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if self._shutting_down:
            event.accept()
            return
        event.ignore()
        self.hide_overlay()
        self.closed.emit()

    def showEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().showEvent(event)
        self._apply_win32_click_through()
        self.controller.update_overlay_settings(overlay_visible=True)

    def hideEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().hideEvent(event)
        self._save_geometry()
        if not self._shutting_down:
            self.controller.update_overlay_settings(overlay_visible=False)
