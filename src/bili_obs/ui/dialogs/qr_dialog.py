from __future__ import annotations

from io import BytesIO

import qrcode
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from ...models import Account, QRLogin
from ...session.controller import AppController
from ..widgets.common import make_button


def make_qr_pixmap(payload: str, size: int = 220) -> QPixmap:
    image = qrcode.make(payload)
    image = image.convert("RGB")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    pixmap = QPixmap()
    pixmap.loadFromData(buffer.getvalue(), "PNG")
    return pixmap.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


class QRLoginDialog(QDialog):
    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle("扫码登录 B 站")
        self.setWindowIcon(QApplication.windowIcon())
        self.setModal(True)
        self.setFixedWidth(380)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(12)

        title = QLabel("使用哔哩哔哩 App 扫码")
        title.setObjectName("SectionTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        self.qr_label = QLabel("正在获取二维码…")
        self.qr_label.setObjectName("QRCode")
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_label.setFixedSize(252, 252)
        layout.addWidget(self.qr_label, 0, Qt.AlignmentFlag.AlignCenter)

        self.status_label = QLabel("请稍候")
        self.status_label.setObjectName("Muted")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        buttons = QHBoxLayout()
        self.refresh_btn = make_button("刷新二维码")
        self.refresh_btn.clicked.connect(self._refresh)
        self.refresh_btn.setEnabled(False)
        buttons.addWidget(self.refresh_btn)
        self.close_btn = make_button("关闭")
        self.close_btn.clicked.connect(self.reject)
        buttons.addWidget(self.close_btn)
        layout.addLayout(buttons)

        self.timer = QTimer(self)
        self.timer.setInterval(1500)
        self.timer.timeout.connect(self.controller.poll_qr)
        self.controller.qr_ready.connect(self._on_qr_ready)
        self.controller.login_status.connect(self._on_login_status)
        self.controller.account_changed.connect(self._on_account_changed)

        QTimer.singleShot(0, self.controller.request_qr)

    def _on_qr_ready(self, qr: object) -> None:
        if not isinstance(qr, QRLogin):
            return
        self.qr_label.setPixmap(make_qr_pixmap(qr.url, 220))
        self.status_label.setText("请使用哔哩哔哩 App 扫码")
        self.refresh_btn.setEnabled(False)
        self.timer.start()

    def _on_login_status(self, code: int, message: str) -> None:
        if code == 0:
            self.timer.stop()
            self.accept()
            return
        if code == 86090:
            self.status_label.setText("已扫码，请在手机上确认登录")
        elif code == 86038:
            self.timer.stop()
            self.refresh_btn.setEnabled(True)
            self.status_label.setText("二维码已过期，请刷新")
        elif code < 0:
            self.timer.stop()
            self.refresh_btn.setEnabled(True)
            self.status_label.setText(message or "登录状态查询失败")
        else:
            self.status_label.setText(message or "等待扫码…")

    def _on_account_changed(self, account: object) -> None:
        if isinstance(account, Account):
            self.timer.stop()
            self.accept()

    def _refresh(self) -> None:
        self.timer.stop()
        self.qr_label.setText("正在获取二维码…")
        self.status_label.setText("请稍候")
        self.refresh_btn.setEnabled(False)
        self.controller.request_qr()

    def done(self, result: int) -> None:
        self.timer.stop()
        super().done(result)
