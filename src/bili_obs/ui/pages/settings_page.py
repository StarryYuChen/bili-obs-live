from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...models import StopPolicy
from ...session.controller import AppController
from ..overlay.window import OverlayWindow
from ..widgets.common import Card, make_button


class SettingsPage(QWidget):
    def __init__(
        self,
        controller: AppController,
        overlay: OverlayWindow | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.overlay = overlay
        self._syncing_visibility = False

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

        title = QLabel("设置")
        title.setObjectName("PageTitle")
        subtitle = QLabel("配置 OBS、下播联动、系统托盘与桌面弹幕悬浮窗。")
        subtitle.setObjectName("PageSub")
        root.addWidget(title)
        root.addWidget(subtitle)

        root.addWidget(self._build_obs_card())
        root.addWidget(self._build_ai_card())
        root.addWidget(self._build_mic_hotkey_card())
        root.addWidget(self._build_policy_card())
        root.addWidget(self._build_window_card())
        root.addWidget(self._build_overlay_card())
        root.addStretch(1)
        scroll.setWidget(content)

        self.controller.obs_test_result.connect(self._on_test_result)
        self.controller.mic_hotkey_status.connect(self._on_mic_hotkey_status)
        if self.overlay is not None:
            self.overlay.visibility_changed.connect(self._on_overlay_visibility)
            self.overlay.locked_changed.connect(self._on_overlay_locked)
            self.overlay.connection_changed.connect(self._on_overlay_connection)
            self.overlay.hotkey_failed.connect(self._on_hotkey_failed)
        self._load_values()
        self._sync_overlay_ui()
        self._sync_hotkey_availability()

    def _build_obs_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(10)

        title = QLabel("OBS WebSocket")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)

        self.host_edit = QLineEdit()
        self.host_edit.setPlaceholderText("127.0.0.1")
        form.addRow("主机", self.host_edit)

        self.port_spin = QSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(4455)
        form.addRow("端口", self.port_spin)

        password_row = QHBoxLayout()
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("OBS WebSocket 密码（没有可留空）")
        password_row.addWidget(self.password_edit, 1)
        self.show_password = QCheckBox("显示")
        self.show_password.toggled.connect(self._toggle_password)
        password_row.addWidget(self.show_password)
        form.addRow("密码", password_row)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        self.test_btn = make_button("测试连接")
        self.test_btn.clicked.connect(self._test)
        buttons.addWidget(self.test_btn)
        buttons.addStretch(1)
        self.save_obs_btn = make_button("保存 OBS 设置", "Primary")
        self.save_obs_btn.clicked.connect(self._save_obs)
        buttons.addWidget(self.save_obs_btn)
        layout.addLayout(buttons)

        hint = QLabel("OBS 菜单：工具 → WebSocket 服务器设置；默认端口 4455。")
        hint.setObjectName("TinyMuted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    def _build_policy_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(10)

        title = QLabel("下播联动")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)
        self.policy_combo = QComboBox()
        self.policy_combo.addItem("弹窗询问（推荐）", str(StopPolicy.ASK))
        self.policy_combo.addItem("检测到 OBS 停止后自动关闭 B 站直播间", str(StopPolicy.AUTO))
        self.policy_combo.addItem("仅提示，不关闭 B 站直播间", str(StopPolicy.IGNORE))
        form.addRow("OBS 停止推流时", self.policy_combo)
        layout.addLayout(form)

        self.restore_check = QCheckBox("下播后恢复 OBS 原来的推流设置（默认关闭）")
        layout.addWidget(self.restore_check)
        hint = QLabel(
            "默认弹窗询问；15 秒内未选择会保留 B 站直播间。本工具不保存推流密钥，密钥只会传给 OBS。"
        )
        hint.setObjectName("TinyMuted")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        save_row = QHBoxLayout()
        save_row.addStretch(1)
        self.save_policy_btn = make_button("保存下播设置", "Primary")
        self.save_policy_btn.clicked.connect(self._save_policy)
        save_row.addWidget(self.save_policy_btn)
        layout.addLayout(save_row)
        return card

    def _build_ai_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(10)
        title = QLabel("AI 调音 API（可选）")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)
        self.ai_enabled_check = QCheckBox("启用 OpenAI 兼容 API 补充诊断")
        layout.addWidget(self.ai_enabled_check)
        form = QFormLayout()
        self.ai_base_edit = QLineEdit()
        self.ai_base_edit.setPlaceholderText("https://api.example.com/v1")
        form.addRow("Base URL", self.ai_base_edit)
        self.ai_model_edit = QLineEdit()
        self.ai_model_edit.setPlaceholderText("model-name")
        form.addRow("Model", self.ai_model_edit)
        self.ai_key_edit = QLineEdit()
        self.ai_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.ai_key_edit.setPlaceholderText("API Key 仅保存到 secrets.json，留空不修改")
        form.addRow("API Key", self.ai_key_edit)
        layout.addLayout(form)
        self.ai_key_status = QLabel("")
        self.ai_key_status.setObjectName("TinyMuted")
        layout.addWidget(self.ai_key_status)
        row = QHBoxLayout()
        hint = QLabel("只发送几百字节的声学 JSON + 目标风格，绝不上传原始音频。")
        hint.setObjectName("TinyMuted")
        hint.setWordWrap(True)
        row.addWidget(hint, 1)
        save = make_button("保存 AI 设置", "Primary")
        save.clicked.connect(self._save_ai)
        row.addWidget(save)
        layout.addLayout(row)
        return card

    def _build_mic_hotkey_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(10)
        title = QLabel("快捷闭麦")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)
        row = QHBoxLayout()
        self.mic_hotkey_check = QCheckBox("启用全局快捷闭麦")
        row.addWidget(self.mic_hotkey_check)
        self.mic_hotkey_edit = QKeySequenceEdit()
        self.mic_hotkey_edit.setMaximumSequenceLength(1)
        row.addWidget(self.mic_hotkey_edit, 1)
        save = make_button("保存快捷键", "Primary")
        save.clicked.connect(self._save_mic_hotkey)
        row.addWidget(save)
        layout.addLayout(row)
        self.mic_hotkey_status = QLabel("")
        self.mic_hotkey_status.setObjectName("TinyMuted")
        layout.addWidget(self.mic_hotkey_status)
        hint = QLabel(
            "快捷键会切换 OBS 中选定的麦克风源静音；使用 Windows RegisterHotKey，不安装键盘钩子。"
        )
        hint.setObjectName("TinyMuted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    def _build_window_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(10)

        title = QLabel("窗口行为")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)
        self.minimize_to_tray_check = QCheckBox("点击关闭按钮或最小化时收起至系统托盘（默认开启）")
        self.minimize_to_tray_check.toggled.connect(self._on_minimize_to_tray_changed)
        layout.addWidget(self.minimize_to_tray_check)
        hint = QLabel("关闭本开关后，关闭主窗口会按原有逻辑退出程序。")
        hint.setObjectName("TinyMuted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    def _build_overlay_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(10)

        title = QLabel("弹幕悬浮窗")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)

        opacity_row = QHBoxLayout()
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(30, 100)
        self.opacity_slider.setSingleStep(1)
        self.opacity_slider.valueChanged.connect(self._on_opacity_changed)
        opacity_row.addWidget(self.opacity_slider, 1)
        self.opacity_value = QLabel("78%")
        self.opacity_value.setMinimumWidth(42)
        opacity_row.addWidget(self.opacity_value)
        form.addRow("背景透明度", opacity_row)

        self.font_spin = QSpinBox()
        self.font_spin.setRange(10, 28)
        self.font_spin.setSuffix(" px")
        self.font_spin.valueChanged.connect(self._on_font_changed)
        form.addRow("字号", self.font_spin)
        layout.addLayout(form)

        self.show_overlay_check = QCheckBox("显示悬浮窗")
        self.show_overlay_check.toggled.connect(self._on_show_overlay_toggled)
        layout.addWidget(self.show_overlay_check)

        self.auto_show_check = QCheckBox("开播时自动打开悬浮窗")
        self.auto_show_check.toggled.connect(self._on_auto_show_changed)
        layout.addWidget(self.auto_show_check)

        self.auto_connect_check = QCheckBox("开播时自动连接弹幕")
        self.auto_connect_check.toggled.connect(self._on_auto_connect_changed)
        layout.addWidget(self.auto_connect_check)

        self.hotkey_check = QCheckBox("启用全局快捷键 Ctrl+Shift+T（切换锁定/穿透）")
        self.hotkey_check.toggled.connect(self._on_hotkey_changed)
        layout.addWidget(self.hotkey_check)

        self.show_entries_check = QCheckBox("在悬浮窗显示进房提醒（默认关闭，避免刷屏）")
        self.show_entries_check.toggled.connect(self._on_show_entries_changed)
        layout.addWidget(self.show_entries_check)

        button_row = QHBoxLayout()
        self.lock_btn = make_button("锁定 / 穿透")
        self.lock_btn.clicked.connect(self._toggle_lock)
        button_row.addWidget(self.lock_btn)
        self.reset_pos_btn = make_button("重置窗口位置")
        self.reset_pos_btn.clicked.connect(self._reset_position)
        button_row.addWidget(self.reset_pos_btn)
        button_row.addStretch(1)
        self.connection_label = QLabel("弹幕：未连接")
        self.connection_label.setObjectName("Muted")
        button_row.addWidget(self.connection_label)
        layout.addLayout(button_row)

        hint = QLabel(
            "锁定后悬浮窗鼠标点击穿透，并隐藏拖动栏与缩放手柄；"
            "按 Ctrl+Shift+T 或回到本页解锁。锁定状态下窗口不会进入游戏画面采集。"
        )
        hint.setObjectName("TinyMuted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    # --------------------------------------------------------------- values
    def _load_values(self) -> None:
        settings = self.controller.settings
        self.host_edit.setText(settings.obs_host)
        self.port_spin.setValue(settings.obs_port)
        self.password_edit.setText(self.controller.obs_password)
        index = self.policy_combo.findData(str(settings.stop_policy))
        self.policy_combo.setCurrentIndex(max(0, index))
        self.restore_check.setChecked(settings.restore_obs_settings)
        self.ai_enabled_check.setChecked(settings.mic_llm_enabled)
        self.ai_base_edit.setText(settings.mic_llm_base_url)
        self.ai_model_edit.setText(settings.mic_llm_model)
        if self.controller.llm_api_key:
            self.ai_key_edit.setPlaceholderText("已保存到 secrets.json，留空不修改")
            self.ai_key_status.setText("API Key 已保存到 secrets.json（不会在界面中显示）")
        else:
            self.ai_key_edit.setPlaceholderText("API Key 仅保存到 secrets.json")
            self.ai_key_status.setText("尚未保存 API Key")
        self.mic_hotkey_check.setChecked(settings.mic_hotkey_enabled)
        self.mic_hotkey_edit.setKeySequence(settings.mic_hotkey)

        self.opacity_slider.blockSignals(True)
        self.opacity_slider.setValue(settings.overlay_opacity)
        self.opacity_slider.blockSignals(False)
        self.opacity_value.setText(f"{settings.overlay_opacity}%")
        self.font_spin.blockSignals(True)
        self.font_spin.setValue(settings.overlay_font_size)
        self.font_spin.blockSignals(False)
        self.show_overlay_check.blockSignals(True)
        self.show_overlay_check.setChecked(
            bool(self.overlay and self.overlay.isVisible()) or settings.overlay_visible
        )
        self.show_overlay_check.blockSignals(False)
        for checkbox, value in (
            (self.auto_show_check, settings.overlay_auto_show),
            (self.auto_connect_check, settings.auto_connect_danmaku),
            (self.hotkey_check, settings.overlay_hotkey_enabled),
            (self.minimize_to_tray_check, settings.minimize_to_tray),
            (self.show_entries_check, settings.overlay_show_entries),
        ):
            checkbox.blockSignals(True)
            checkbox.setChecked(value)
            checkbox.blockSignals(False)

    def _sync_overlay_ui(self) -> None:
        if self.overlay is None:
            self.show_overlay_check.setEnabled(False)
            self.lock_btn.setEnabled(False)
            self.reset_pos_btn.setEnabled(False)
            return
        visible = self.overlay.isVisible() or self.controller.settings.overlay_visible
        self._syncing_visibility = True
        self.show_overlay_check.setChecked(visible)
        self._syncing_visibility = False
        self.lock_btn.setText("解锁（可交互）" if self.overlay.is_locked else "锁定 / 穿透")
        self.connection_label.setText(
            "弹幕：已连接" if self.overlay.is_connected else "弹幕：未连接"
        )

    # --------------------------------------------------------------- actions
    def _toggle_password(self, shown: bool) -> None:
        self.password_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password
        )

    def _test(self) -> None:
        host = self.host_edit.text().strip() or "127.0.0.1"
        port = self.port_spin.value()
        self.test_btn.setEnabled(False)
        self.test_btn.setText("测试中…")
        self.controller.test_obs_connection(host, port, self.password_edit.text())

    def _on_test_result(self, ok: bool, message: str) -> None:
        self.test_btn.setEnabled(True)
        self.test_btn.setText("测试连接")
        box = QMessageBox(self)
        box.setWindowTitle("OBS 连接测试")
        box.setIcon(QMessageBox.Icon.Information if ok else QMessageBox.Icon.Warning)
        box.setText(message)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        box.exec()

    def _save_obs(self) -> None:
        host = self.host_edit.text().strip() or "127.0.0.1"
        self.controller.save_obs_settings(host, self.port_spin.value(), self.password_edit.text())
        QMessageBox.information(self, "已保存", "OBS 设置已保存。")

    def _save_mic_hotkey(self) -> None:
        sequence = self.mic_hotkey_edit.keySequence().toString()
        self.controller.set_mic_hotkey(sequence, self.mic_hotkey_check.isChecked())

    def _on_mic_hotkey_status(self, ok: bool, message: str) -> None:
        self.mic_hotkey_status.setText(
            f"{'已启用' if ok else '未启用'}：{message}"
            if message
            else ("已启用" if ok else "未启用")
        )

    def _save_ai(self) -> None:
        key = self.ai_key_edit.text().strip() or self.controller.llm_api_key
        self.controller.set_llm_config(
            enabled=self.ai_enabled_check.isChecked(),
            base_url=self.ai_base_edit.text(),
            model=self.ai_model_edit.text(),
            api_key=key,
        )
        self.ai_key_edit.clear()
        if key:
            self.ai_key_edit.setPlaceholderText("已保存到 secrets.json，留空不修改")
            self.ai_key_status.setText("API Key 已保存到 secrets.json（不会在界面中显示）")
        else:
            self.ai_key_status.setText("未填写 API Key")
        QMessageBox.information(self, "已保存", "AI 调音设置已保存。")

    def _save_policy(self) -> None:
        self.controller.set_stop_policy(str(self.policy_combo.currentData()))
        self.controller.set_restore_obs_settings(self.restore_check.isChecked())
        QMessageBox.information(self, "已保存", "下播联动设置已保存。")

    def _on_opacity_changed(self, value: int) -> None:
        self.opacity_value.setText(f"{value}%")
        if self.overlay is not None:
            QTimer.singleShot(250, lambda: self.overlay.set_opacity(value))

    def _on_font_changed(self, value: int) -> None:
        if self.overlay is not None:
            self.overlay.set_font_size(value)

    def _on_show_overlay_toggled(self, checked: bool) -> None:
        if self._syncing_visibility or self.overlay is None:
            return
        if checked:
            self.overlay.show_overlay()
        else:
            self.overlay.hide_overlay()

    def _on_auto_show_changed(self, checked: bool) -> None:
        self.controller.update_overlay_settings(overlay_auto_show=checked)

    def _on_auto_connect_changed(self, checked: bool) -> None:
        self.controller.update_overlay_settings(auto_connect_danmaku=checked)

    def _on_hotkey_changed(self, checked: bool) -> None:
        if self.overlay is not None:
            self.overlay.set_hotkey_enabled(checked)

    def _on_show_entries_changed(self, checked: bool) -> None:
        self.controller.update_overlay_settings(overlay_show_entries=checked)

    def _on_minimize_to_tray_changed(self, checked: bool) -> None:
        self.controller.update_overlay_settings(minimize_to_tray=checked)

    def _toggle_lock(self) -> None:
        if self.overlay is not None:
            self.overlay.toggle_lock()

    def _reset_position(self) -> None:
        if self.overlay is not None:
            self.overlay.reset_position()

    def _on_overlay_visibility(self, visible: bool) -> None:
        self._syncing_visibility = True
        self.show_overlay_check.setChecked(visible)
        self._syncing_visibility = False

    def _on_overlay_locked(self, locked: bool) -> None:
        self.lock_btn.setText("解锁（可交互）" if locked else "锁定 / 穿透")

    def _on_overlay_connection(self, connected: bool) -> None:
        self.connection_label.setText("弹幕：已连接" if connected else "弹幕：未连接")

    def _sync_hotkey_availability(self) -> None:
        if self.overlay is None:
            return
        if self.controller.settings.overlay_hotkey_enabled and not self.overlay.hotkey.registered:
            self.hotkey_check.blockSignals(True)
            self.hotkey_check.setChecked(False)
            self.hotkey_check.blockSignals(False)
            self.controller.update_overlay_settings(overlay_hotkey_enabled=False)

    def _on_hotkey_failed(self, message: str) -> None:
        self.hotkey_check.blockSignals(True)
        self.hotkey_check.setChecked(False)
        self.hotkey_check.blockSignals(False)
        self.controller.update_overlay_settings(overlay_hotkey_enabled=False)
        if self.overlay is not None:
            self.overlay.hotkey.stop()
        QMessageBox.warning(self, "全局快捷键不可用", message)
