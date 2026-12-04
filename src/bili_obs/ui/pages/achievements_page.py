from __future__ import annotations

from datetime import datetime

from PySide6.QtGui import QClipboard
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...achievements.definitions import ACHIEVEMENTS, CATEGORIES, TIER_COLOR, TIER_LABEL
from ...session.controller import AppController
from ..widgets.common import Card, make_button


class AchievementPage(QWidget):
    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self._cards: dict[str, tuple[QLabel, QLabel, QFrame]] = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)
        content = QWidget()
        content.setObjectName("SettingsContent")
        root = QVBoxLayout(content)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(14)
        title = QLabel("成就陈列墙")
        title.setObjectName("PageTitle")
        subtitle = QLabel("事件驱动成就；隐藏成就在解锁前显示 ???。")
        subtitle.setObjectName("PageSub")
        root.addWidget(title)
        root.addWidget(subtitle)
        root.addWidget(self._build_status_card())
        root.addWidget(self._build_overlay_card())
        for category in CATEGORIES:
            root.addWidget(self._build_category(category))
        root.addStretch(1)
        scroll.setWidget(content)
        controller.achievement_unlocked.connect(lambda *_: self.refresh())
        controller.achievement_overlay_status.connect(self._on_overlay_status)
        controller.achievements.progress_changed.connect(self.refresh)
        self.refresh()
        self._on_overlay_status(
            bool(controller._achievement_server and controller._achievement_server.running),
            controller.achievement_overlay_url,
        )

    def _build_status_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 12)
        row = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress.setRange(0, len(ACHIEVEMENTS))
        self.progress.setFormat("%v / %m")
        row.addWidget(self.progress, 1)
        self.count_label = QLabel("0 / 0")
        self.count_label.setObjectName("Muted")
        row.addWidget(self.count_label)
        layout.addLayout(row)
        self.sound_check = QCheckBox("解锁音效（本地 WAV，可静音）")
        self.sound_check.setChecked(self.controller.settings.achievement_sound_enabled)
        self.sound_check.toggled.connect(self.controller.set_achievement_sound)
        layout.addWidget(self.sound_check)
        return card

    def _build_overlay_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 12)
        title = QLabel("OBS 观众同步挂件")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)
        row = QHBoxLayout()
        self.overlay_check = QCheckBox("启用本地透明挂件服务")
        self.overlay_check.setChecked(self.controller.settings.achievement_overlay_enabled)
        self.overlay_check.toggled.connect(self.controller.set_achievement_overlay_enabled)
        row.addWidget(self.overlay_check)
        row.addWidget(QLabel("端口"))
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1024, 65535)
        self.port_spin.setValue(self.controller.settings.achievement_overlay_port)
        self.port_spin.editingFinished.connect(
            lambda: self.controller.set_achievement_overlay_port(self.port_spin.value())
        )
        row.addWidget(self.port_spin)
        layout.addLayout(row)
        row2 = QHBoxLayout()
        self.url_edit = QLineEdit(self.controller.achievement_overlay_url)
        self.url_edit.setReadOnly(True)
        row2.addWidget(self.url_edit, 1)
        self.copy_btn = make_button("复制 OBS 挂件地址")
        self.copy_btn.clicked.connect(self._copy_url)
        row2.addWidget(self.copy_btn)
        self.test_btn = make_button("发送测试成就弹窗")
        self.test_btn.clicked.connect(self.controller.send_test_achievement)
        row2.addWidget(self.test_btn)
        layout.addLayout(row2)
        self.overlay_status = QLabel("")
        self.overlay_status.setObjectName("TinyMuted")
        layout.addWidget(self.overlay_status)
        hint = QLabel(
            "把地址添加到 OBS 浏览器源（建议 420×160、透明背景）。服务只绑定 127.0.0.1，不对外网开放。"
        )
        hint.setObjectName("TinyMuted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    def _build_category(self, category: str) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 14)
        title = QLabel(category)
        title.setObjectName("SectionTitle")
        layout.addWidget(title)
        grid = QGridLayout()
        grid.setSpacing(8)
        items = [item for item in ACHIEVEMENTS if item.category == category]
        for index, definition in enumerate(items):
            frame = QFrame()
            frame.setObjectName("AchievementWallCard")
            frame.setStyleSheet(
                f"QFrame#AchievementWallCard{{border:1px solid {TIER_COLOR[definition.tier]};"
                "border-radius:9px;background:#1e293b;}}"
            )
            inner = QVBoxLayout(frame)
            inner.setContentsMargins(12, 9, 12, 9)
            name = QLabel("")
            name.setObjectName("AccountName")
            meta = QLabel("")
            meta.setObjectName("TinyMuted")
            meta.setWordWrap(True)
            inner.addWidget(name)
            inner.addWidget(meta)
            grid.addWidget(frame, index // 2, index % 2)
            self._cards[definition.key] = (name, meta, frame)
        layout.addLayout(grid)
        return card

    def refresh(self) -> None:
        records = self.controller.achievements.records
        for definition in ACHIEVEMENTS:
            name, meta, _frame = self._cards[definition.key]
            record = records.get(definition.key)
            if record is None:
                if definition.hidden:
                    name.setText("???")
                    meta.setText(f"{TIER_LABEL[definition.tier]} · 隐藏成就")
                else:
                    name.setText(definition.name)
                    meta.setText(f"{TIER_LABEL[definition.tier]} · {definition.description}")
            else:
                when = datetime.fromtimestamp(record[0]).strftime("%Y-%m-%d %H:%M")
                suffix = f" · × {record[1]}" if record[1] > 1 else ""
                name.setText(definition.name)
                meta.setText(
                    f"{TIER_LABEL[definition.tier]} · {when}{suffix}\n{definition.description}"
                )
        completed = self.controller.achievements.completed
        self.progress.setValue(completed)
        self.count_label.setText(f"{completed} / {len(ACHIEVEMENTS)}")

    def _copy_url(self) -> None:
        clipboard: QClipboard = QApplication.clipboard()
        clipboard.setText(self.controller.achievement_overlay_url)
        self.overlay_status.setText("挂件地址已复制")

    def _on_overlay_status(self, running: bool, message: str) -> None:
        self.overlay_status.setText(
            f"服务运行中：{message}" if running else f"服务未运行：{message}"
        )
        self.overlay_check.blockSignals(True)
        self.overlay_check.setChecked(running)
        self.overlay_check.blockSignals(False)
        self.url_edit.setText(self.controller.achievement_overlay_url)
