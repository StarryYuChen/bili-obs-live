from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...danmaku.models import DanmakuKind, DanmakuMessage, OnlineRankEntry, OnlineRankSnapshot
from ...session.controller import AppController
from ..widgets.common import Card, make_button


class ViewerPage(QWidget):
    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self._entries: list[OnlineRankEntry] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(14)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("观众 / 高能榜")
        title.setObjectName("PageTitle")
        subtitle = QLabel("实时高能人数、高能榜与最近进房；仅保留轻量文本数据。")
        subtitle.setObjectName("PageSub")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch(1)
        self.refresh_btn = make_button("刷新高能榜", "Primary")
        self.refresh_btn.clicked.connect(self._refresh)
        header.addWidget(self.refresh_btn)
        root.addLayout(header)

        count_card = Card()
        count_layout = QHBoxLayout(count_card)
        count_layout.setContentsMargins(18, 12, 18, 12)
        count_layout.addWidget(self._muted("实时高能人数"))
        self.count_label = QLabel("0")
        self.count_label.setObjectName("AccountName")
        count_layout.addWidget(self.count_label)
        count_layout.addStretch(1)
        self.refresh_status = QLabel("自动刷新：直播/弹幕连接期间每 50 秒")
        self.refresh_status.setObjectName("Muted")
        count_layout.addWidget(self.refresh_status)
        root.addWidget(count_card)

        content = QHBoxLayout()
        content.setSpacing(14)

        rank_card = Card()
        rank_layout = QVBoxLayout(rank_card)
        rank_layout.setContentsMargins(16, 14, 16, 14)
        rank_title = QLabel("高能榜")
        rank_title.setObjectName("SectionTitle")
        rank_layout.addWidget(rank_title)
        self.rank_status = QLabel("暂无数据，开播或连接弹幕后自动刷新")
        self.rank_status.setObjectName("TinyMuted")
        rank_layout.addWidget(self.rank_status)
        self.rank_table = QTableWidget(0, 3)
        self.rank_table.setHorizontalHeaderLabels(["排名", "昵称", "贡献值"])
        self.rank_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.rank_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.rank_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.rank_table.verticalHeader().setVisible(False)
        self.rank_table.horizontalHeader().setStretchLastSection(True)
        self.rank_table.setColumnWidth(0, 58)
        self.rank_table.setColumnWidth(1, 170)
        rank_layout.addWidget(self.rank_table)
        content.addWidget(rank_card, 3)

        enter_card = Card()
        enter_layout = QVBoxLayout(enter_card)
        enter_layout.setContentsMargins(16, 14, 16, 14)
        enter_title = QLabel("最近进房")
        enter_title.setObjectName("SectionTitle")
        enter_layout.addWidget(enter_title)
        self.enter_list = QListWidget()
        self.enter_list.setMaximumHeight(400)
        enter_layout.addWidget(self.enter_list)
        content.addWidget(enter_card, 2)
        root.addLayout(content, 1)

        controller.viewer_count_changed.connect(self._set_count)
        controller.online_rank_changed.connect(self._set_rank)
        controller.viewer_enter.connect(self._on_enter)
        controller.viewer_refresh_state.connect(self._on_refresh_state)
        self._set_count(0)

    @staticmethod
    def _muted(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("Muted")
        return label

    def _refresh(self) -> None:
        if self.controller.account is None:
            self.refresh_status.setText("请先扫码登录")
            return
        self.refresh_btn.setEnabled(False)
        self.controller.refresh_online_rank()

    def _set_count(self, count: int) -> None:
        self.count_label.setText(str(max(0, int(count))))

    def _set_rank(self, value: object) -> None:
        if not isinstance(value, OnlineRankSnapshot):
            return
        self._entries = list(value.entries[:50])
        self._set_count(value.online_num)
        self.rank_status.setText(
            f"高能榜 {len(self._entries)} 人 · 在线 {value.online_num}"
            if self._entries
            else "暂无高能榜条目（直播间未开播或当前无贡献用户）"
        )
        self.rank_table.setRowCount(len(self._entries))
        for row, entry in enumerate(self._entries):
            self.rank_table.setItem(row, 0, QTableWidgetItem(str(entry.rank)))
            self.rank_table.setItem(row, 1, QTableWidgetItem(entry.uname))
            self.rank_table.setItem(row, 2, QTableWidgetItem(f"{entry.score:,}"))

    def _on_enter(self, value: object) -> None:
        if not isinstance(value, DanmakuMessage) or value.kind is not DanmakuKind.INTERACT:
            return
        badge = f"[{value.badge_name}{value.badge_level}] " if value.badge_name else ""
        self.enter_list.insertItem(0, f"{badge}{value.uname} {value.text}")
        while self.enter_list.count() > 50:
            self.enter_list.takeItem(self.enter_list.count() - 1)

    def _on_refresh_state(self, busy: bool, message: str) -> None:
        self.refresh_btn.setEnabled(not busy)
        self.refresh_status.setText(message or ("自动刷新：每 50 秒" if not busy else "正在刷新…"))
        if busy:
            self.rank_status.setText("正在读取高能榜…")
        elif message and "失败" in message:
            self.rank_status.setText(message)
