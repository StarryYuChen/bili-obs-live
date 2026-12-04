from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...models import ObsHealth, ObsInputState, ObsSceneState
from ...session.controller import AppController
from ..widgets.common import Card, make_button


class ObsPage(QWidget):
    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self._scenes: tuple[str, ...] = ()
        self._inputs: tuple[ObsInputState, ...] = ()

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

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("OBS 遥控")
        title.setObjectName("PageTitle")
        subtitle = QLabel("仅通过 OBS WebSocket 读取健康度、切换场景和音源静音。")
        subtitle.setObjectName("PageSub")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch(1)
        self.connection_label = QLabel("OBS 未连接")
        self.connection_label.setObjectName("Muted")
        header.addWidget(self.connection_label)
        root.addLayout(header)

        root.addWidget(self._build_health_card())
        root.addWidget(self._build_scene_card())
        root.addWidget(self._build_audio_card())
        root.addStretch(1)
        scroll.setWidget(content)

        controller.obs_connection_changed.connect(self._on_connection)
        controller.obs_health_changed.connect(self._on_health)
        controller.obs_scene_state_changed.connect(self._on_scenes)
        controller.obs_current_scene_changed.connect(self._on_current_scene)
        controller.obs_inputs_changed.connect(self._on_inputs)
        controller.obs_input_mute_changed.connect(self._on_mute_event)
        controller.obs_control_status.connect(self._on_status)

    def _build_health_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)
        title = QLabel("推流健康度")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)
        row = QHBoxLayout()
        row.setSpacing(22)
        self.bitrate_label = self._metric(row, "码率", "—")
        self.fps_label = self._metric(row, "FPS", "—")
        self.drop_label = self._metric(row, "丢帧", "—")
        self.duration_label = self._metric(row, "时长", "—")
        row.addStretch(1)
        layout.addLayout(row)
        self.health_status = QLabel("等待 OBS 推流…")
        self.health_status.setObjectName("TinyMuted")
        layout.addWidget(self.health_status)
        return card

    def _metric(self, row: QHBoxLayout, label: str, value: str) -> QLabel:
        box = QVBoxLayout()
        caption = QLabel(label)
        caption.setObjectName("Muted")
        value_label = QLabel(value)
        value_label.setObjectName("AccountName")
        box.addWidget(caption)
        box.addWidget(value_label)
        row.addLayout(box)
        return value_label

    def _build_scene_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)
        title = QLabel("场景切换")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)
        row = QHBoxLayout()
        self.scene_combo = QComboBox()
        self.scene_combo.setMinimumWidth(240)
        row.addWidget(self.scene_combo, 1)
        self.scene_btn = make_button("切换场景")
        self.scene_btn.clicked.connect(self._switch_scene)
        row.addWidget(self.scene_btn)
        self.scene_refresh_btn = make_button("刷新场景/音源")
        self.scene_refresh_btn.clicked.connect(self.controller.refresh_obs_controls)
        row.addWidget(self.scene_refresh_btn)
        layout.addLayout(row)
        self.control_status = QLabel("")
        self.control_status.setObjectName("TinyMuted")
        layout.addWidget(self.control_status)
        return card

    def _build_audio_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)
        title = QLabel("音源静音")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)
        self.audio_table = QTableWidget(0, 3)
        self.audio_table.setHorizontalHeaderLabels(["音源", "类型", "操作"])
        self.audio_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.audio_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.audio_table.verticalHeader().setVisible(False)
        self.audio_table.horizontalHeader().setStretchLastSection(True)
        self.audio_table.setColumnWidth(0, 260)
        self.audio_table.setColumnWidth(1, 200)
        self.audio_table.setMinimumHeight(110)
        layout.addWidget(self.audio_table)
        return card

    def _on_connection(self, connected: bool, _message: str) -> None:
        self.connection_label.setText("OBS 已连接" if connected else "OBS 未连接")
        if not connected:
            self._on_health(None)
            self.control_status.setText("OBS 未连接")
            self._scenes = ()
            self.scene_combo.clear()
            self._inputs = ()
            self.audio_table.setRowCount(0)

    def _on_health(self, value: object) -> None:
        if not isinstance(value, ObsHealth):
            self.bitrate_label.setText("—")
            self.fps_label.setText("—")
            self.drop_label.setText("—")
            self.duration_label.setText("—")
            self.health_status.setText("未推流 / 未连接")
            return
        self.bitrate_label.setText(f"{value.bitrate_kbps:.0f} kbps")
        self.fps_label.setText(f"{value.fps:.1f}")
        self.drop_label.setText(f"{value.dropped_frames} ({value.drop_rate:.2f}%)")
        self.duration_label.setText(self._format_duration(value.duration_seconds))
        self.health_status.setText("推流中，每 2 秒更新")

    def _on_scenes(self, value: object) -> None:
        if not isinstance(value, ObsSceneState):
            return
        self._scenes = value.scenes
        self.scene_combo.blockSignals(True)
        self.scene_combo.clear()
        self.scene_combo.addItems(self._scenes)
        index = self.scene_combo.findText(value.current)
        if index >= 0:
            self.scene_combo.setCurrentIndex(index)
        self.scene_combo.blockSignals(False)

    def _on_current_scene(self, scene_name: str) -> None:
        index = self.scene_combo.findText(scene_name)
        if index >= 0:
            self.scene_combo.blockSignals(True)
            self.scene_combo.setCurrentIndex(index)
            self.scene_combo.blockSignals(False)

    def _switch_scene(self) -> None:
        scene = self.scene_combo.currentText().strip()
        if scene:
            self.controller.set_obs_scene(scene)

    def _on_inputs(self, value: object) -> None:
        if not isinstance(value, tuple):
            return
        self._inputs = value
        self.audio_table.setRowCount(len(self._inputs))
        for row, item in enumerate(self._inputs):
            self.audio_table.setItem(row, 0, QTableWidgetItem(item.name))
            self.audio_table.setItem(row, 1, QTableWidgetItem(item.kind))
            button = make_button("取消静音" if item.muted else "静音")
            button.clicked.connect(
                lambda _checked=False, name=item.name: self.controller.toggle_obs_mute(name)
            )
            self.audio_table.setCellWidget(row, 2, button)

    def _on_mute_event(self, input_name: str, muted: bool) -> None:
        for row, item in enumerate(self._inputs):
            if item.name != input_name:
                continue
            updated = ObsInputState(name=item.name, kind=item.kind, muted=muted)
            self._inputs = self._inputs[:row] + (updated,) + self._inputs[row + 1 :]
            button = self.audio_table.cellWidget(row, 2)
            if button is not None:
                button.setText("取消静音" if muted else "静音")
            break

    def _on_status(self, text: str) -> None:
        self.control_status.setText(text)

    @staticmethod
    def _format_duration(seconds: int) -> str:
        seconds = max(0, int(seconds))
        hours, remainder = divmod(seconds, 3600)
        minutes, secs = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"
