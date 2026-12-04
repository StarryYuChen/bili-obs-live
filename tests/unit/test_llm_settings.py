from __future__ import annotations

from PySide6.QtWidgets import QApplication, QMessageBox

from bili_obs.security.secrets_store import SecretsStore
from bili_obs.session.controller import AppController
from bili_obs.settings import SettingsStore
from bili_obs.stats import StatsStore
from bili_obs.ui.pages.settings_page import SettingsPage


def test_llm_api_key_is_persisted_and_maskable(tmp_path) -> None:
    app = QApplication.instance()
    if app is None:
        QApplication([])
    controller = AppController(
        settings_store=SettingsStore(tmp_path / "settings.json"),
        secrets_store=SecretsStore(tmp_path / "secrets.json"),
        stats_store=StatsStore(tmp_path / "stats.db"),
    )
    controller.set_llm_config(
        enabled=True,
        base_url="https://example.test/v1",
        model="demo",
        api_key="sk-test-key-123456",
    )
    assert controller.llm_api_key == "sk-test-key-123456"
    assert controller.settings.mic_llm_enabled is True
    loaded = SecretsStore(tmp_path / "secrets.json").load()
    assert loaded.llm_api_key == "sk-test-key-123456"
    assert "sk-test-key-123456" not in repr(loaded)
    controller.shutdown()


def test_settings_page_accepts_api_key(qtbot, tmp_path, monkeypatch) -> None:
    app = QApplication.instance()
    if app is None:
        QApplication([])
    controller = AppController(
        settings_store=SettingsStore(tmp_path / "settings.json"),
        secrets_store=SecretsStore(tmp_path / "secrets.json"),
        stats_store=StatsStore(tmp_path / "stats.db"),
    )
    page = SettingsPage(controller, None)
    qtbot.addWidget(page)
    page.ai_base_edit.setText("https://example.test/v1")
    page.ai_model_edit.setText("demo")
    page.ai_key_edit.setText("sk-ui-key-123456")
    page.ai_enabled_check.setChecked(True)
    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: None)
    page._save_ai()
    assert controller.llm_api_key == "sk-ui-key-123456"
    assert "secrets.json" in page.ai_key_status.text()
    controller.shutdown()
