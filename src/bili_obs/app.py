from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from .logging_setup import setup_logging
from .paths import asset_path
from .session.controller import AppController
from .ui.main_window import MainWindow
from .ui.styles import APP_QSS


def _make_icon() -> QIcon:
    icon_path = asset_path("app.ico")
    if icon_path.is_file():
        icon = QIcon(str(icon_path))
        if not icon.isNull():
            return icon
    return _make_fallback_icon()


def _make_fallback_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#00aeec"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(2, 2, 60, 60, 16, 16)
    painter.setPen(QColor("#ffffff"))
    font = QFont("Segoe UI", 30, QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "B")
    painter.end()
    return QIcon(pixmap)


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("BiliOBSLive")
    app.setOrganizationName("BiliOBSLive")
    app.setStyle("Fusion")
    app.setStyleSheet(APP_QSS)
    app.setWindowIcon(_make_icon())
    app.setQuitOnLastWindowClosed(False)

    setup_logging()
    controller = AppController()
    window = MainWindow(controller)
    window.show()
    controller.initialize()
    return app.exec()
