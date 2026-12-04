from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ...audio.dsp import AcousticReport, Prescription, analyze, prescribe, render_preview
from ...audio.recorder import AudioError, AudioPlayer, AudioRecorder, list_input_devices
from ...session.controller import AppController
from ..widgets.common import Card, make_button


class MetricBars(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(90)
        self.values = [0.0, 0.0, 0.0, 0.0]
        self.labels = ["超低频", "闷糊", "清晰度", "齿音"]

    def set_values(self, report: AcousticReport | None) -> None:
        self.values = (
            [report.sub_bass_ratio, report.mud_ratio, report.clarity_ratio, report.sibilance_ratio]
            if report
            else [0.0, 0.0, 0.0, 0.0]
        )
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#0f172a"))
        width = self.width() - 90
        colors = ("#38bdf8", "#fbbf24", "#34d399", "#fb7185")
        for index, (label, value) in enumerate(zip(self.labels, self.values, strict=True)):
            y = 12 + index * 20
            painter.setPen(QColor("#cbd5e1"))
            painter.drawText(6, y + 9, label)
            painter.fillRect(60, y, width, 10, QColor("#1e293b"))
            painter.fillRect(60, y, int(width * min(1.0, value * 3)), 10, QColor(colors[index]))
        painter.end()


class MicTuningPage(QWidget):
    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.recorder = AudioRecorder()
        self.player = AudioPlayer()
        self._samples = None
        self._tuned = None
        self._report: AcousticReport | None = None
        self._prescription: Prescription | None = None
        self._recording_started = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self._llm_serial = 0
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(12)
        title = QLabel("麦克风 AI 调音")
        title.setObjectName("PageTitle")
        subtitle = QLabel("15 秒本地声学体检；原始音频只驻留内存，不上传、不落盘。")
        subtitle.setObjectName("PageSub")
        root.addWidget(title)
        root.addWidget(subtitle)
        root.addWidget(self._build_device_card())
        root.addWidget(self._build_record_card())
        root.addWidget(self._build_analysis_card())
        root.addWidget(self._build_apply_card())
        controller.obs_inputs_changed.connect(self._refresh_sources)
        controller.mic_llm_finished.connect(self._on_llm)
        controller.mic_apply_finished.connect(self._on_apply)
        self._refresh_devices()

    def _build_device_card(self) -> Card:
        card = Card()
        form = QFormLayout(card)
        form.setContentsMargins(16, 12, 16, 12)
        row = QHBoxLayout()
        self.device_combo = QComboBox()
        row.addWidget(self.device_combo, 1)
        refresh = make_button("刷新麦克风")
        refresh.clicked.connect(self._refresh_devices)
        row.addWidget(refresh)
        form.addRow("录音设备", row)
        row2 = QHBoxLayout()
        self.source_combo = QComboBox()
        row2.addWidget(self.source_combo, 1)
        refresh2 = make_button("刷新 OBS 音源")
        refresh2.clicked.connect(self.controller.refresh_obs_controls)
        row2.addWidget(refresh2)
        self.source_combo.currentTextChanged.connect(self._save_source_selection)
        form.addRow("OBS 麦克风源", row2)
        self.style_combo = QComboBox()
        self.style_combo.addItems(["电台磁性", "清晰解说", "温和聊天", "游戏防爆麦"])
        self.style_combo.currentTextChanged.connect(lambda _text: self._rebuild_prescription())
        form.addRow("目标风格", self.style_combo)
        return card

    def _build_record_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 12)
        self.phase_label = QLabel("阶段 1/2 · 保持安静 3 秒，采集房间底噪")
        self.phase_label.setObjectName("SectionTitle")
        layout.addWidget(self.phase_label)
        self.demo_label = QLabel(
            "阶段 2 朗读：低沉胸腔音「你好，欢迎来到直播间」；正常语速「今天聊点轻松的内容」；"
            "爆破音「怕怕怕、爸爸、抱抱」；齿音「四是四十是十、西西西、嘘嘘嘘」。"
        )
        self.demo_label.setWordWrap(True)
        self.demo_label.setObjectName("Muted")
        layout.addWidget(self.demo_label)
        self.level = QProgressBar()
        self.level.setRange(0, 100)
        self.level.setFormat("实时电平")
        layout.addWidget(self.level)
        row = QHBoxLayout()
        self.record_btn = make_button("开始声学体检", "Primary")
        self.record_btn.clicked.connect(self._start_recording)
        row.addWidget(self.record_btn)
        self.countdown = QLabel("15 秒")
        self.countdown.setObjectName("Muted")
        row.addWidget(self.countdown)
        row.addStretch(1)
        self.original_btn = make_button("试听原声")
        self.original_btn.clicked.connect(self._play_original)
        row.addWidget(self.original_btn)
        self.tuned_btn = make_button("试听调音后")
        self.tuned_btn.clicked.connect(self._play_tuned)
        row.addWidget(self.tuned_btn)
        self.stop_btn = make_button("停止试听")
        self.stop_btn.clicked.connect(self.player.stop)
        row.addWidget(self.stop_btn)
        layout.addLayout(row)
        return card

    def _build_analysis_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 12)
        title = QLabel("声学体检报告 / 调音处方")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)
        self.metrics = MetricBars()
        layout.addWidget(self.metrics)
        self.report_label = QLabel("尚未录音")
        self.report_label.setObjectName("Muted")
        self.report_label.setWordWrap(True)
        layout.addWidget(self.report_label)
        self.diagnosis = QLabel("")
        self.diagnosis.setWordWrap(True)
        layout.addWidget(self.diagnosis)
        slider_row = QHBoxLayout()
        slider_row.addWidget(QLabel("更暖 ↔ 更亮"))
        self.brightness = QSlider(Qt.Orientation.Horizontal)
        self.brightness.setRange(-10, 10)
        self.brightness.valueChanged.connect(lambda _value: self._render_tuned())
        slider_row.addWidget(self.brightness, 1)
        slider_row.addWidget(QLabel("防爆麦 / 压缩"))
        self.compression = QSlider(Qt.Orientation.Horizontal)
        self.compression.setRange(0, 10)
        self.compression.valueChanged.connect(lambda _value: self._render_tuned())
        slider_row.addWidget(self.compression, 1)
        layout.addLayout(slider_row)
        return card

    def _build_apply_card(self) -> Card:
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 12)
        title = QLabel("一键应用到 OBS 原生滤镜链")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)
        self.llm_check = QCheckBox(
            "启用 OpenAI 兼容 API 补充诊断（只发送几百字节体检 JSON，不上传音频）"
        )
        self.llm_check.setChecked(self.controller.settings.mic_llm_enabled)
        layout.addWidget(self.llm_check)
        form = QFormLayout()
        self.base_url_edit = QLineEdit(self.controller.settings.mic_llm_base_url)
        self.base_url_edit.setPlaceholderText("https://api.example.com/v1")
        form.addRow("Base URL", self.base_url_edit)
        self.model_edit = QLineEdit(self.controller.settings.mic_llm_model)
        self.model_edit.setPlaceholderText("model-name")
        form.addRow("Model", self.model_edit)
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText(
            "已保存到 secrets.json（留空不改）"
            if self.controller.llm_api_key
            else "API Key（仅保存到 secrets.json）"
        )
        form.addRow("API Key", self.key_edit)
        layout.addLayout(form)
        row = QHBoxLayout()
        save_ai = make_button("保存 AI 设置")
        save_ai.clicked.connect(self._save_llm)
        row.addWidget(save_ai)
        self.apply_btn = make_button("应用调音到 OBS", "Primary")
        self.apply_btn.clicked.connect(self._apply)
        row.addWidget(self.apply_btn)
        self.restore_btn = make_button("移除/还原 BiliOBS 调音滤镜")
        self.restore_btn.clicked.connect(self._restore)
        row.addWidget(self.restore_btn)
        row.addStretch(1)
        self.apply_status = QLabel("")
        self.apply_status.setObjectName("TinyMuted")
        row.addWidget(self.apply_status)
        layout.addLayout(row)
        hint = QLabel(
            "按顺序创建/更新带「[BiliOBS]」前缀的降噪、噪声门、三段均衡、压缩器、限制器；"
            "首次写入前会把原有 [BiliOBS] 滤镜快照保存到本地，可一键移除/还原，不删除你的其他滤镜。"
        )
        hint.setObjectName("TinyMuted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    def _refresh_devices(self) -> None:
        try:
            devices = list_input_devices()
        except AudioError as exc:
            self.device_combo.clear()
            self.device_combo.addItem(f"不可用：{exc}", -1)
            return
        self.device_combo.clear()
        for device in devices:
            self.device_combo.addItem(device.name, device.index)
        preferred = self.controller.settings.last_mic_device
        if preferred:
            index = self.device_combo.findText(preferred)
            if index >= 0:
                self.device_combo.setCurrentIndex(index)

    def _refresh_sources(self, value: object = None) -> None:
        inputs = value if isinstance(value, tuple) else self.controller.obs_audio_inputs
        current = self.source_combo.currentText()
        self.source_combo.clear()
        for item in inputs:
            self.source_combo.addItem(item.name)
        index = self.source_combo.findText(current or self.controller.settings.last_obs_mic_source)
        if index >= 0:
            self.source_combo.setCurrentIndex(index)

    def _save_source_selection(self, _text: str) -> None:
        device = self.device_combo.currentText()
        source = self.source_combo.currentText()
        if source:
            self.controller.set_mic_selection(device, source)

    def _start_recording(self) -> None:
        index = self.device_combo.currentData()
        if not isinstance(index, int) or index < 0:
            QMessageBox.warning(self, "没有麦克风", "未找到可用录音设备。")
            return
        try:
            self.recorder.start(index, duration=15.0)
        except AudioError as exc:
            QMessageBox.warning(self, "录音失败", str(exc))
            return
        self._samples = None
        self._report = None
        self._prescription = None
        self.metrics.set_values(None)
        self.report_label.setText("正在采集…阶段 1 请保持安静")
        self.diagnosis.setText("")
        self._recording_started = time.monotonic()
        self.record_btn.setEnabled(False)
        self._timer.start()

    def _tick(self) -> None:
        elapsed = time.monotonic() - self._recording_started
        remaining = max(0, 15 - int(elapsed))
        self.countdown.setText(f"{remaining} 秒")
        self.level.setValue(int(self.recorder.level * 100))
        if elapsed < 3:
            self.phase_label.setText("阶段 1/2 · 保持安静，采集房间底噪")
        else:
            self.phase_label.setText("阶段 2/2 · 请朗读示范文本")
        if elapsed >= 15:
            self._finish_recording()

    def _finish_recording(self) -> None:
        self._timer.stop()
        self.level.setValue(0)
        samples = self.recorder.stop()
        self.record_btn.setEnabled(True)
        self.countdown.setText("完成")
        if samples.size < self.recorder.sample_rate * 1.0:
            self.report_label.setText("录音过短，请重试。")
            return
        self._samples = samples
        self._report = analyze(samples, self.recorder.sample_rate)
        self.metrics.set_values(self._report)
        self.report_label.setText(
            f"底噪 {self._report.noise_dbfs:.1f} dBFS · 人声 RMS {self._report.rms_dbfs:.1f} dBFS · "
            f"峰值 {self._report.peak_dbfs:.1f} dBFS · Crest {self._report.crest_db:.1f} dB\n"
            f"超低频 {self._report.sub_bass_ratio:.1%} · 闷糊 {self._report.mud_ratio:.1%} · "
            f"清晰度 {self._report.clarity_ratio:.1%} · 齿音 {self._report.sibilance_ratio:.1%}"
        )
        self._rebuild_prescription()

    def _rebuild_prescription(self) -> None:
        if self._report is None:
            return
        self._prescription = prescribe(self._report, self.style_combo.currentText())
        self.diagnosis.setText(self._prescription.diagnosis)
        self._render_tuned()
        if self.llm_check.isChecked() and self.controller.settings.mic_llm_enabled:
            self._llm_serial += 1
            self.controller.request_llm_prescription(self._report, self._prescription)

    def _on_llm(self, result: object, message: str) -> None:
        if isinstance(result, Prescription):
            self._prescription = result
            self.diagnosis.setText(f"{result.diagnosis}\n（已由大模型补充，数值已钳位）")
            self._render_tuned()
        else:
            self.diagnosis.setText(f"{self.diagnosis.text()}\n{message}")

    def _render_tuned(self) -> None:
        if self._samples is None or self._prescription is None:
            return
        self._tuned = render_preview(
            self._samples,
            self.recorder.sample_rate,
            self._prescription,
            warmth=-self.brightness.value() // 4,
            brightness=self.brightness.value(),
            compression=self.compression.value(),
        )

    def _play_original(self) -> None:
        if self._samples is not None:
            try:
                self.player.play(self._samples, self.recorder.sample_rate)
            except AudioError as exc:
                self.apply_status.setText(str(exc))

    def _play_tuned(self) -> None:
        if self._samples is None or self._prescription is None:
            return
        self._render_tuned()
        try:
            self.player.play(self._tuned, self.recorder.sample_rate)
        except AudioError as exc:
            self.apply_status.setText(str(exc))

    def _save_llm(self) -> None:
        key = self.key_edit.text().strip()
        if not key:
            key = self.controller.llm_api_key
        self.controller.set_llm_config(
            enabled=self.llm_check.isChecked(),
            base_url=self.base_url_edit.text(),
            model=self.model_edit.text(),
            api_key=key,
        )
        self.key_edit.clear()
        self.key_edit.setPlaceholderText(
            "已保存到 secrets.json（留空不改）"
            if self.controller.llm_api_key
            else "API Key（仅保存到 secrets.json）"
        )
        self.apply_status.setText("AI 设置已保存，API Key 已脱敏存储" if key else "AI 设置已保存")

    def _apply(self) -> None:
        if self._prescription is None:
            self.apply_status.setText("请先完成声学体检")
            return
        source = self.source_combo.currentText().strip()
        if not source:
            self.apply_status.setText("请选择 OBS 麦克风源")
            return
        self.controller.set_mic_selection(self.device_combo.currentText(), source)
        self.apply_btn.setEnabled(False)
        self.controller.apply_mic_prescription(source, self._prescription)

    def _restore(self) -> None:
        source = self.source_combo.currentText().strip()
        if not source:
            self.apply_status.setText("请选择 OBS 麦克风源")
            return
        self.restore_btn.setEnabled(False)
        self.controller.restore_mic_filters(source)

    def _on_apply(self, ok: bool, message: str) -> None:
        self.apply_btn.setEnabled(True)
        self.restore_btn.setEnabled(True)
        self.apply_status.setText(message)

    def hideEvent(self, event) -> None:  # noqa: N802
        self._timer.stop()
        self.recorder.stop()
        self.player.stop()
        self._samples = None
        self._tuned = None
        self._report = None
        self._prescription = None
        super().hideEvent(event)

    def shutdown(self) -> None:
        self._timer.stop()
        self.recorder.close()
        self.player.stop()
        self._samples = None
        self._tuned = None
        self._report = None
        self._prescription = None
