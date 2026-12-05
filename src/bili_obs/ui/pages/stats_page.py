from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...session.controller import AppController
from ...stats.store import CareerBaseline, SessionRecord
from ..widgets.common import Card, make_button


def _duration(seconds: int) -> str:
    hours, remainder = divmod(max(0, int(seconds)), 3600)
    minutes = remainder // 60
    return f"{hours}h {minutes:02d}m" if hours else f"{minutes}m"


class BaselineDialog(QDialog):
    def __init__(self, baseline: CareerBaseline, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("主播历史基数")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        hint = QLabel("录入使用本程序前的历史数据，仅用于「主播生涯总计」口径。")
        hint.setWordWrap(True)
        hint.setObjectName("Muted")
        layout.addWidget(hint)
        form = QFormLayout()
        self.date_edit = QLineEdit(baseline.first_live_date)
        self.date_edit.setPlaceholderText("YYYY-MM-DD")
        form.addRow("首次开播日期", self.date_edit)
        self.sessions_spin = QSpinBox()
        self.sessions_spin.setRange(0, 1_000_000)
        self.sessions_spin.setValue(baseline.total_sessions)
        form.addRow("历史总场次", self.sessions_spin)
        self.hours_spin = QDoubleSpinBox()
        self.hours_spin.setRange(0, 1_000_000)
        self.hours_spin.setDecimals(1)
        self.hours_spin.setSuffix(" 小时")
        self.hours_spin.setValue(baseline.total_duration_seconds / 3600)
        form.addRow("历史累计时长", self.hours_spin)
        self.max_online_spin = QSpinBox()
        self.max_online_spin.setRange(0, 10_000_000)
        self.max_online_spin.setValue(baseline.max_online)
        form.addRow("历史最高高能", self.max_online_spin)
        self.danmaku_spin = QSpinBox()
        self.danmaku_spin.setRange(0, 2_000_000_000)
        self.danmaku_spin.setValue(baseline.total_danmaku)
        form.addRow("历史累计弹幕", self.danmaku_spin)
        self.gift_spin = QDoubleSpinBox()
        self.gift_spin.setRange(0, 1_000_000_000)
        self.gift_spin.setDecimals(2)
        self.gift_spin.setPrefix("¥ ")
        self.gift_spin.setValue(baseline.total_gift_value)
        form.addRow("历史累计礼物/SC 收入（¥）", self.gift_spin)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _accept(self) -> None:
        text = self.date_edit.text().strip()
        if text:
            try:
                datetime.strptime(text, "%Y-%m-%d")
            except ValueError:
                QMessageBox.warning(self, "日期格式错误", "请使用 YYYY-MM-DD 格式。")
                return
        self.accept()

    def value(self) -> CareerBaseline:
        return CareerBaseline(
            first_live_date=self.date_edit.text().strip(),
            total_sessions=self.sessions_spin.value(),
            total_duration_seconds=int(self.hours_spin.value() * 3600),
            max_online=self.max_online_spin.value(),
            total_danmaku=self.danmaku_spin.value(),
            total_gift_value=self.gift_spin.value(),
        )


class StatsPage(QWidget):
    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self._sessions: list[SessionRecord] = []
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(14)
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("复盘与统计")
        title.setObjectName("PageTitle")
        subtitle = QLabel("本地 SQLite 统计，双口径查看；所有报告只写入本机 reports 目录。")
        subtitle.setObjectName("PageSub")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch(1)
        self.scope_combo = QComboBox()
        self.scope_combo.addItems(["仅本程序记录", "主播生涯总计"])
        self.scope_combo.currentIndexChanged.connect(self.refresh)
        header.addWidget(self.scope_combo)
        self.period_combo = QComboBox()
        self.period_combo.addItems(["本月", "今年", "全部"])
        header.addWidget(self.period_combo)
        self.export_btn = make_button("导出阶段报告")
        self.export_btn.clicked.connect(self._export)
        header.addWidget(self.export_btn)
        self.baseline_btn = make_button("历史基数设置")
        self.baseline_btn.clicked.connect(self._edit_baseline)
        header.addWidget(self.baseline_btn)
        root.addLayout(header)

        cards = QGridLayout()
        cards.setHorizontalSpacing(10)
        cards.setVerticalSpacing(10)
        self.summary_labels: dict[str, QLabel] = {}
        for index, (key, title_text) in enumerate(
            (
                ("sessions", "总场次"),
                ("duration", "总时长"),
                ("max_online", "最高高能"),
                ("danmaku", "累计弹幕"),
                ("gift", "礼物/SC 收入"),
                ("days", "首播至今"),
            )
        ):
            card = Card()
            layout = QVBoxLayout(card)
            layout.setContentsMargins(14, 10, 14, 10)
            caption = QLabel(title_text)
            caption.setObjectName("Muted")
            value = QLabel("—")
            value.setObjectName("AccountName")
            layout.addWidget(caption)
            layout.addWidget(value)
            cards.addWidget(card, index // 3, index % 3)
            self.summary_labels[key] = value
        root.addLayout(cards)

        body = QHBoxLayout()
        body.setSpacing(12)
        table_card = Card()
        table_layout = QVBoxLayout(table_card)
        table_layout.setContentsMargins(12, 10, 12, 10)
        table_layout.addWidget(QLabel("历史场次"))
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["时间", "标题", "时长", "高能", "弹幕", "礼物/SC", "标记"]
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.cellDoubleClicked.connect(lambda _row, _col: self._open_selected())
        table_layout.addWidget(self.table)
        body.addWidget(table_card, 3)

        side = QVBoxLayout()
        side.setSpacing(12)
        area_card = Card()
        area_layout = QVBoxLayout(area_card)
        area_layout.setContentsMargins(14, 10, 14, 10)
        area_layout.addWidget(QLabel("常播分区"))
        self.area_label = QLabel("暂无")
        self.area_label.setObjectName("Muted")
        self.area_label.setWordWrap(True)
        area_layout.addWidget(self.area_label)
        side.addWidget(area_card)
        obs_card = Card()
        obs_layout = QVBoxLayout(obs_card)
        obs_layout.setContentsMargins(14, 10, 14, 10)
        obs_layout.addWidget(QLabel("OBS 健康度均线"))
        self.health_label = QLabel("暂无数据")
        self.health_label.setObjectName("Muted")
        self.health_label.setWordWrap(True)
        obs_layout.addWidget(self.health_label)
        side.addWidget(obs_card)
        side.addStretch(1)
        body.addLayout(side, 2)
        root.addLayout(body, 1)

        controller.stats_changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        include = self.scope_combo.currentIndex() == 1
        summary = self.controller.career_summary(include_baseline=include)
        self.summary_labels["sessions"].setText(str(summary.session_count))
        self.summary_labels["duration"].setText(_duration(summary.duration_seconds))
        self.summary_labels["max_online"].setText(str(summary.max_online))
        self.summary_labels["danmaku"].setText(str(summary.danmaku_count))
        self.summary_labels["gift"].setText(f"¥{summary.gift_value:,.2f}\n1000 金瓜子 = ¥1")
        self.summary_labels["days"].setText(
            f"{summary.days_since_first} 天\n{summary.first_live_date}"
            if summary.days_since_first
            else "未设置"
        )
        self.area_label.setText(
            "\n".join(f"{name} · {count} 场" for name, count in summary.top_areas) or "暂无"
        )
        self.health_label.setText(
            f"平均码率 {summary.avg_bitrate:.0f} kbps\n"
            f"平均 FPS {summary.avg_fps:.1f}\n"
            f"累计丢帧 {summary.dropped_frames}"
        )
        self._sessions = self.controller.session_records(500)
        self.table.setRowCount(len(self._sessions))
        for row, item in enumerate(self._sessions):
            values = (
                item.when,
                item.title or "未命名",
                _duration(item.duration_seconds),
                str(item.peak_online),
                str(item.danmaku_count),
                f"¥{item.total_rmb:.2f}",
                "测试" if item.is_test else ("纪录" if item.is_record else ""),
            )
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(value))
        self.table.resizeColumnsToContents()

    def _selected(self) -> SessionRecord | None:
        row = self.table.currentRow()
        return self._sessions[row] if 0 <= row < len(self._sessions) else None

    def _context_menu(self, pos) -> None:  # noqa: ANN001
        row = self.table.rowAt(pos.y())
        if row >= 0:
            self.table.selectRow(row)
        item = self._selected()
        if item is None:
            return
        menu = QMenu(self)
        action = menu.addAction("取消测试标记" if item.is_test else "不计入统计（标记测试）")
        report = menu.addAction("查看单场复盘")
        delete = menu.addAction("删除测试局")
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen is action:
            self.controller.set_session_test(item.id, not item.is_test)
        elif chosen is report:
            self._open_selected()
        elif chosen is delete and (
            QMessageBox.question(
                self,
                "删除场次",
                f"确定删除 {item.when} 的统计记录？该操作不可撤销。",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.controller.delete_session(item.id)
            self.refresh()

    def _open_selected(self) -> None:
        item = self._selected()
        if item is None:
            return
        path = self.controller.report_for_session(item.id)
        if path is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _edit_baseline(self) -> None:
        dialog = BaselineDialog(self.controller.stats_store.baseline(), self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.controller.save_career_baseline(dialog.value())
            self.refresh()

    def _export(self) -> None:
        period = ("month", "year", "all")[self.period_combo.currentIndex()]
        path = self.controller.export_career_report(
            period, include_baseline=self.scope_combo.currentIndex() == 1
        )
        if path is not None:
            QMessageBox.information(self, "报告已导出", str(path))
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
