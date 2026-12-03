from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)


class StatusPill(QLabel):
    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("StatusPill")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_state("logged_out", text)

    def set_state(self, state: str, text: str) -> None:
        self.setProperty("state", state)
        self.setText(text)
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        self.update()


class MaskedField(QWidget):
    """Read-only field with reveal/copy controls.

    The raw value is held in memory because it must be copied to the clipboard
    or handed to OBS. It is never written to logs or settings.
    """

    def __init__(self, secret: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._value = ""
        self._secret = secret
        self._revealed = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.line = QLineEdit()
        self.line.setReadOnly(True)
        self.line.setPlaceholderText("开播后显示")
        layout.addWidget(self.line, 1)

        self.toggle_btn = QToolButton()
        self.toggle_btn.setText("显示")
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.clicked.connect(self._toggle)
        layout.addWidget(self.toggle_btn)

        self.copy_btn = QToolButton()
        self.copy_btn.setText("复制")
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.clicked.connect(self._copy)
        layout.addWidget(self.copy_btn)

        if not secret:
            self.toggle_btn.hide()
        self.set_value("")

    def set_value(self, value: str) -> None:
        self._value = value or ""
        self._revealed = False
        self._refresh()

    def clear(self) -> None:
        self._value = ""
        self._revealed = False
        self.line.clear()

    def _masked_text(self) -> str:
        if not self._value:
            return ""
        return "•" * max(8, min(24, len(self._value)))

    def _refresh(self) -> None:
        if not self._value:
            self.line.clear()
            self.toggle_btn.setText("显示")
            return
        if self._secret and not self._revealed:
            self.line.setText(self._masked_text())
            self.toggle_btn.setText("显示")
        else:
            self.line.setText(self._value)
            self.toggle_btn.setText("隐藏" if self._secret else "显示")

    def _toggle(self) -> None:
        if not self._secret:
            return
        self._revealed = not self._revealed
        self._refresh()

    def _copy(self) -> None:
        if self._value:
            QGuiApplication.clipboard().setText(self._value)


class TwoColumn(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(14)


def add_labeled(layout: QVBoxLayout, label: str, widget: QWidget, hint: str = "") -> None:
    row = QVBoxLayout()
    row.setSpacing(5)
    title = QLabel(label)
    title.setObjectName("Muted")
    row.addWidget(title)
    row.addWidget(widget)
    if hint:
        note = QLabel(hint)
        note.setObjectName("TinyMuted")
        note.setWordWrap(True)
        row.addWidget(note)
    layout.addLayout(row)


def make_button(text: str, kind: str = "") -> QPushButton:
    button = QPushButton(text)
    if kind:
        button.setObjectName(kind)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button
