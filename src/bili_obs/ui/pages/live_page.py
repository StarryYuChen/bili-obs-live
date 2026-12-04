from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from ...models import Account, AreaOption, FaceChallenge, LivePhase, StreamCredentials
from ...session.controller import AppController
from ..dialogs.face_dialog import FaceDialog
from ..dialogs.partition_dialog import PartitionDialog
from ..dialogs.qr_dialog import QRLoginDialog
from ..widgets.common import Card, MaskedField, StatusPill, make_button


class LivePage(QWidget):
    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self._area: AreaOption | None = None
        self._busy = False

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(14)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(3)
        title = QLabel("直播控制")
        title.setObjectName("PageTitle")
        subtitle = QLabel("扫码登录、配置分区，并让 OBS 自动推流到 B 站。")
        subtitle.setObjectName("PageSub")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch(1)
        self.status_pill = StatusPill("未登录")
        header.addWidget(self.status_pill, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(header)

        root.addWidget(self._build_account_card())
        root.addWidget(self._build_config_card())
        root.addWidget(self._build_status_card())
        self.stream_card = self._build_stream_card()
        root.addWidget(self.stream_card)
        root.addStretch(1)

        self._connect_controller()
        self.title_edit.setText(controller.settings.last_title)
        self.auto_push_check.blockSignals(True)
        self.auto_push_check.setChecked(controller.settings.auto_push)
        self.auto_push_check.blockSignals(False)
        if controller.settings.last_area_name:
            self.area_label.setText(" / ".join(controller.settings.last_area_name))
        self._on_account(controller.account)
        self._on_phase(str(controller.phase), "")

    def _build_account_card(self) -> Card:
        card = Card()
        layout = QHBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(12)

        self.avatar = QLabel("?")
        self.avatar.setObjectName("Avatar")
        self.avatar.setFixedSize(48, 48)
        self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.avatar)

        info = QVBoxLayout()
        info.setSpacing(2)
        self.name_label = QLabel("未登录")
        self.name_label.setObjectName("AccountName")
        self.meta_label = QLabel("扫码登录后自动保存凭证")
        self.meta_label.setObjectName("Muted")
        info.addWidget(self.name_label)
        info.addWidget(self.meta_label)
        layout.addLayout(info, 1)

        self.login_btn = make_button("扫码登录", "Primary")
        self.login_btn.clicked.connect(self._open_login)
        layout.addWidget(self.login_btn)
        self.logout_btn = make_button("退出登录")
        self.logout_btn.clicked.connect(self._logout)
        layout.addWidget(self.logout_btn)
        self.logout_btn.hide()
        return card

    def _build_config_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(10)

        title = QLabel("直播配置")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.addWidget(self._muted("直播标题"), 0, 0)
        self.title_edit = QLineEdit()
        self.title_edit.setMaxLength(40)
        self.title_edit.setPlaceholderText("留空则保持直播间当前标题")
        grid.addWidget(self.title_edit, 0, 1)

        grid.addWidget(self._muted("直播分区"), 1, 0)
        area_row = QHBoxLayout()
        self.area_label = QLabel("尚未选择分区")
        self.area_label.setObjectName("Muted")
        area_row.addWidget(self.area_label, 1)
        self.area_btn = make_button("选择分区")
        self.area_btn.clicked.connect(self._choose_area)
        area_row.addWidget(self.area_btn)
        self.sync_btn = make_button("同步")
        self.sync_btn.clicked.connect(self._sync_areas)
        area_row.addWidget(self.sync_btn)
        grid.addLayout(area_row, 1, 1)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)

        hint = QLabel("开播时会自动同步标题；直播中配置将锁定，避免误操作。")
        hint.setObjectName("TinyMuted")
        layout.addWidget(hint)

        send_row = QHBoxLayout()
        send_row.setSpacing(8)
        self.danmaku_edit = QLineEdit()
        self.danmaku_edit.setMaxLength(20)
        self.danmaku_edit.setPlaceholderText("快捷发送弹幕（最多 20 字，回车发送）")
        self.danmaku_edit.returnPressed.connect(self._send_danmaku)
        self.danmaku_edit.setEnabled(False)
        send_row.addWidget(self.danmaku_edit, 1)
        self.danmaku_send_btn = make_button("发送弹幕", "Primary")
        self.danmaku_send_btn.setEnabled(False)
        self.danmaku_send_btn.clicked.connect(self._send_danmaku)
        send_row.addWidget(self.danmaku_send_btn)
        layout.addLayout(send_row)
        self.danmaku_send_status = QLabel("")
        self.danmaku_send_status.setObjectName("TinyMuted")
        layout.addWidget(self.danmaku_send_status)
        return card

    def _build_status_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(10)

        row = QHBoxLayout()
        left = QVBoxLayout()
        left.setSpacing(3)
        title = QLabel("开播状态")
        title.setObjectName("SectionTitle")
        self.obs_status_label = QLabel("OBS 未连接")
        self.obs_status_label.setObjectName("Muted")
        left.addWidget(title)
        left.addWidget(self.obs_status_label)
        row.addLayout(left, 1)

        self.retry_push_btn = make_button("重试 OBS 推流")
        self.retry_push_btn.clicked.connect(self.controller.retry_obs_push)
        self.retry_push_btn.hide()
        row.addWidget(self.retry_push_btn)

        self.start_btn = make_button("开始直播", "Primary")
        self.start_btn.setMinimumWidth(150)
        self.start_btn.setMinimumHeight(42)
        self.start_btn.clicked.connect(self._toggle_live)
        row.addWidget(self.start_btn)
        layout.addLayout(row)

        self.auto_push_check = QCheckBox("获取推流码后自动让 OBS 开始推流")
        self.auto_push_check.toggled.connect(self.controller.set_auto_push)
        layout.addWidget(self.auto_push_check)
        return card

    def _build_stream_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(8)
        title = QLabel("推流信息")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.addWidget(self._muted("服务器"), 0, 0)
        self.server_field = MaskedField(secret=False)
        grid.addWidget(self.server_field, 0, 1)
        grid.addWidget(self._muted("推流密钥"), 1, 0)
        self.key_field = MaskedField(secret=True)
        grid.addWidget(self.key_field, 1, 1)
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)

        note = QLabel("本工具不保存推流密钥；密钥仅传给 OBS，OBS 可能在其自身配置中保留。")
        note.setObjectName("TinyMuted")
        note.setWordWrap(True)
        layout.addWidget(note)
        card.hide()
        return card

    @staticmethod
    def _muted(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("Muted")
        return label

    def _connect_controller(self) -> None:
        c = self.controller
        c.account_changed.connect(self._on_account)
        c.areas_changed.connect(self._on_areas)
        c.phase_changed.connect(self._on_phase)
        c.stream_ready.connect(self._on_stream_ready)
        c.face_required.connect(self._on_face_required)
        c.warning.connect(self._warning)
        c.error.connect(self._error)
        c.obs_status_changed.connect(self._on_obs_status)
        c.obs_stopped_while_live.connect(self._ask_close_after_obs_stop)
        c.busy_changed.connect(self._on_busy)
        c.danmaku_send_result.connect(self._on_danmaku_send_result)

    # ------------------------------------------------------------- account
    def _on_account(self, value: object) -> None:
        enabled = isinstance(value, Account)
        self.danmaku_edit.setEnabled(enabled)
        self.danmaku_send_btn.setEnabled(enabled)
        if isinstance(value, Account):
            self.avatar.setText(value.uname[:1] or "B")
            self.name_label.setText(value.uname)
            self.meta_label.setText(f"UID {value.uid}  ·  直播间 {value.room_id}")
            self.login_btn.hide()
            self.logout_btn.show()
            self._area = None
            self.area_label.setText("正在加载分区…")
        else:
            self.avatar.setText("?")
            self.name_label.setText("未登录")
            self.meta_label.setText("扫码登录后自动保存凭证")
            self.login_btn.show()
            self.logout_btn.hide()
            self.stream_card.hide()
            self._area = None
            self.area_label.setText("尚未选择分区")
        self._update_ready()

    def _open_login(self) -> None:
        dialog = QRLoginDialog(self.controller, self)
        dialog.exec()

    def _send_danmaku(self) -> None:
        text = self.danmaku_edit.text().strip()
        if not text:
            return
        self.danmaku_send_btn.setEnabled(False)
        self.danmaku_send_status.setText("发送中…")
        self.controller.send_danmaku(text)

    def _on_danmaku_send_result(self, ok: bool, message: str) -> None:
        self.danmaku_send_btn.setEnabled(self.controller.account is not None)
        self.danmaku_send_status.setText(message)
        if ok:
            self.danmaku_edit.clear()

    def _logout(self) -> None:
        if self.controller.is_live:
            self._warning("直播进行中，请先停止直播再退出登录。")
            return
        answer = QMessageBox.question(
            self,
            "退出登录",
            "确定退出当前 B 站账号吗？本地保存的登录凭证会同时清除。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.controller.logout()

    # ---------------------------------------------------------------- area
    def _on_areas(self, value: object) -> None:
        if not isinstance(value, list):
            return
        if self.controller.account is None:
            self._area = None
            self.area_label.setText("尚未选择分区")
            self._update_ready()
            return
        if self.controller.settings.last_area_id is not None:
            found = self.controller.find_area(self.controller.settings.last_area_id)
            if found is not None:
                self._area = found
                self.area_label.setText(found.display_name)
            elif self.controller.settings.last_area_name:
                self.area_label.setText(" / ".join(self.controller.settings.last_area_name))
            else:
                self.area_label.setText("请选择直播分区")
        elif self.controller.settings.last_area_name:
            self.area_label.setText(" / ".join(self.controller.settings.last_area_name))
        elif value:
            self.area_label.setText("请选择直播分区")
        self._update_ready()

    def _choose_area(self) -> None:
        if not self.controller.areas:
            self._warning("暂无分区数据，请先点击“同步”。")
            return
        dialog = PartitionDialog(
            self.controller.areas,
            current_id=self._area.area_id if self._area else self.controller.settings.last_area_id,
            parent=self,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected = dialog.selected()
            if selected is not None:
                self._area = selected
                self.area_label.setText(selected.display_name)
                self.controller.select_area(selected)
                self._update_ready()

    def _sync_areas(self) -> None:
        if self.controller.account is None:
            self._warning("请先扫码登录。")
            return
        self.area_label.setText("正在同步分区…")
        self.controller.refresh_areas()

    # --------------------------------------------------------------- live
    def _toggle_live(self) -> None:
        if self.controller.phase is LivePhase.LIVE:
            answer = QMessageBox.question(
                self,
                "停止直播",
                "确定停止 B 站直播并停止 OBS 推流吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self.controller.stop_live()
            return

        if self.controller.account is None:
            self._open_login()
            return
        if self._area is None:
            area_id = self.controller.settings.last_area_id
            if area_id is None:
                self._warning("请先选择直播分区。")
                return
            self.controller.start_live(self.title_edit.text(), area_id)
            return
        self.controller.start_live(self.title_edit.text(), self._area.area_id)

    def _on_phase(self, phase: str, detail: str) -> None:
        mapping = {
            LivePhase.LOGGED_OUT: ("logged_out", "未登录"),
            LivePhase.IDLE: ("idle", "待开播"),
            LivePhase.STARTING: ("starting", "开播中"),
            LivePhase.LIVE: ("live", "直播中"),
            LivePhase.STOPPING: ("stopping", "下播中"),
        }
        state, text = mapping.get(LivePhase(phase), ("logged_out", phase))
        if detail and state == "idle" and detail not in ("直播已停止", ""):
            text = detail if len(detail) <= 10 else text
        self.status_pill.set_state(state, text)

        editable = state in ("idle", "logged_out")
        self.title_edit.setEnabled(editable and not self._busy)
        self.area_btn.setEnabled(editable and not self._busy)
        self.sync_btn.setEnabled(editable and not self._busy)
        self.auto_push_check.setEnabled(editable and not self._busy)
        self.logout_btn.setEnabled(editable and not self._busy)

        self.start_btn.setObjectName("Danger" if state == "live" else "Primary")
        self.start_btn.style().unpolish(self.start_btn)
        self.start_btn.style().polish(self.start_btn)
        if state == "live":
            self.start_btn.setText("停止直播")
        elif state == "starting":
            self.start_btn.setText("正在开播…")
        elif state == "stopping":
            self.start_btn.setText("正在下播…")
        else:
            self.start_btn.setText("开始直播")
        self._update_ready()

    def _on_busy(self, busy: bool) -> None:
        self._busy = busy
        if busy:
            self.start_btn.setEnabled(False)
        else:
            self._update_ready()

    def _update_ready(self) -> None:
        self._update_retry()
        if self._busy:
            self.start_btn.setEnabled(False)
            return
        if self.controller.phase is LivePhase.LIVE:
            self.start_btn.setEnabled(True)
        elif self.controller.phase is LivePhase.IDLE:
            self.start_btn.setEnabled(
                self.controller.account is not None and self._area is not None
            )
        else:
            self.start_btn.setEnabled(False)

    def _update_retry(self) -> None:
        visible = (
            self.controller.phase is LivePhase.LIVE
            and self.controller.settings.auto_push
            and not self.controller.state.obs_managed
        )
        self.retry_push_btn.setVisible(visible)

    def _on_obs_status(self, message: str) -> None:
        self.obs_status_label.setText(message)
        self._update_retry()

    def _on_stream_ready(self, value: object) -> None:
        if isinstance(value, StreamCredentials):
            self.stream_card.show()
            self.server_field.set_value(value.addr)
            self.key_field.set_value(value.code)
        else:
            self.stream_card.hide()
            self.server_field.clear()
            self.key_field.clear()

    # --------------------------------------------------------------- dialogs
    def _on_face_required(self, value: object) -> None:
        if not isinstance(value, FaceChallenge):
            return
        dialog = FaceDialog(self.controller, value, self)
        dialog.retry_requested.connect(self.controller.retry_start_live)
        dialog.exec()

    def _ask_close_after_obs_stop(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("OBS 已停止推流")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText("检测到 OBS 已停止推流。")
        box.setInformativeText("是否同时关闭 B 站直播间？\n15 秒内未选择将保留直播间。")
        close_button = box.addButton("关闭 B 站直播间", QMessageBox.ButtonRole.AcceptRole)
        keep_button = box.addButton("保留直播间", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(keep_button)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        timer = QTimer(box)
        timer.setSingleShot(True)
        timer.timeout.connect(box.reject)
        timer.start(15000)
        box.exec()
        timer.stop()
        self.controller.obs_prompt_resolved()
        if box.clickedButton() is close_button:
            self.controller.stop_live()

    def _message_box(self, icon: QMessageBox.Icon, title: str, text: str) -> None:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setIcon(icon)
        box.setText(text)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        box.exec()

    def _warning(self, message: str) -> None:
        self._message_box(QMessageBox.Icon.Warning, "提示", message)

    def _error(self, message: str) -> None:
        self._message_box(QMessageBox.Icon.Critical, "操作失败", message)
