from __future__ import annotations

from contextlib import suppress

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ...models import FaceChallenge
from ...session.controller import AppController
from ..dialogs.qr_dialog import make_qr_pixmap
from ..widgets.common import make_button


class FaceDialog(QDialog):
    retry_requested = Signal()

    def __init__(
        self,
        controller: AppController,
        challenge: FaceChallenge,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.challenge = challenge
        self.setWindowTitle("B 站核验")
        self.setWindowIcon(QApplication.windowIcon())
        self.setModal(True)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setFixedWidth(400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(12)

        title = QLabel("需要完成 B 站核验")
        title.setObjectName("SectionTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        message = QLabel(challenge.message or "请使用哔哩哔哩 App 完成人脸/实名核验。")
        message.setObjectName("Muted")
        message.setWordWrap(True)
        message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(message)

        self.qr_label = QLabel()
        self.qr_label.setObjectName("QRCode")
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_label.setFixedSize(252, 252)
        if challenge.payload:
            self.qr_label.setPixmap(make_qr_pixmap(challenge.payload, 220))
        else:
            self.qr_label.setText("B站未返回二维码\n请在 B 站 App 内完成核验")
        layout.addWidget(self.qr_label, 0, Qt.AlignmentFlag.AlignCenter)

        self.status_label = QLabel(
            "扫码完成后点击“我已完成，重试”"
            if challenge.code == 60043
            else "扫码完成后请稍候，系统会自动检测结果"
        )
        self.status_label.setObjectName("Muted")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        buttons = QHBoxLayout()
        close = make_button("关闭")
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        self.retry_btn = make_button("我已完成，重试", "Primary")
        self.retry_btn.clicked.connect(self._retry)
        buttons.addWidget(self.retry_btn)
        layout.addLayout(buttons)

        self.timer = QTimer(self)
        self.timer.setInterval(2000)
        self.timer.timeout.connect(self.controller.check_face_status)
        self.controller.face_verified.connect(self._on_verified)
        if challenge.poll_supported:
            self.timer.start()

        self.finished.connect(self._cleanup)

    def _on_verified(self, verified: bool) -> None:
        if not verified:
            return
        self.timer.stop()
        self.status_label.setText("核验已完成，请点击“我已完成，重试”")
        self.retry_btn.setEnabled(True)

    def _retry(self) -> None:
        self.timer.stop()
        self.retry_requested.emit()
        self.accept()

    def _cleanup(self) -> None:
        self.timer.stop()
        with suppress(RuntimeError, TypeError):
            self.controller.face_verified.disconnect(self._on_verified)
