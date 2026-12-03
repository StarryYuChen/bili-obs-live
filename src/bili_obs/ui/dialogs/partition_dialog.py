from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...models import AreaGroup, AreaOption
from ..widgets.common import make_button


class PartitionDialog(QDialog):
    def __init__(
        self,
        areas: list[AreaGroup],
        current_id: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("选择直播分区")
        self.setWindowIcon(QApplication.windowIcon())
        self.setModal(True)
        self.resize(520, 560)
        self._areas = areas

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        title = QLabel("选择分区")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索主分区或子分区，例如：虚拟、游戏、聊天")
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)

        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _item: self.accept())
        layout.addWidget(self.list, 1)

        self.empty_label = QLabel("暂无分区数据，请先同步分区。")
        self.empty_label.setObjectName("Muted")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.empty_label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = make_button("取消")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.ok_btn = make_button("确定", "Primary")
        self.ok_btn.clicked.connect(self.accept)
        buttons.addWidget(self.ok_btn)
        layout.addLayout(buttons)

        self._populate(current_id)
        self._filter("")

    def _populate(self, current_id: int | None) -> None:
        for group in self._areas:
            for option in group.options:
                item = QListWidgetItem(option.display_name)
                item.setData(Qt.ItemDataRole.UserRole, option)
                self.list.addItem(item)
                if current_id is not None and option.area_id == current_id:
                    self.list.setCurrentItem(item)
        self.empty_label.setVisible(self.list.count() == 0)
        self.list.setVisible(self.list.count() > 0)

    def _filter(self, text: str) -> None:
        query = text.strip().lower()
        visible = 0
        for index in range(self.list.count()):
            item = self.list.item(index)
            option = item.data(Qt.ItemDataRole.UserRole)
            haystack = (
                f"{option.parent} {option.name}".lower() if isinstance(option, AreaOption) else ""
            )
            match = not query or query in haystack
            item.setHidden(not match)
            if match:
                visible += 1
        self.empty_label.setVisible(visible == 0)
        self.list.setVisible(visible > 0)

    def selected(self) -> AreaOption | None:
        item = self.list.currentItem()
        if item is None or item.isHidden():
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return value if isinstance(value, AreaOption) else None
