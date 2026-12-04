from __future__ import annotations

from PySide6.QtWidgets import QApplication

from bili_obs.danmaku.models import DanmakuKind, DanmakuMessage
from bili_obs.security.secrets_store import SecretsStore
from bili_obs.session import controller as controller_module
from bili_obs.session.controller import AppController
from bili_obs.settings import SettingsStore
from bili_obs.stats import StatsStore


def test_controller_begins_and_finishes_stats(tmp_path, monkeypatch) -> None:
    app = QApplication.instance()
    if app is None:
        QApplication([])
    controller = AppController(
        settings_store=SettingsStore(tmp_path / "settings.json"),
        secrets_store=SecretsStore(tmp_path / "secrets.json"),
        stats_store=StatsStore(tmp_path / "stats.db"),
    )
    controller.settings.last_title = "复盘测试"
    controller.settings.last_area_name = ["虚拟", "虚拟主播"]
    monkeypatch.setattr(controller_module, "reports_dir", lambda: tmp_path / "reports")
    controller._begin_stats_session()
    controller._on_danmaku_message(DanmakuMessage(DanmakuKind.DANMU, "观众", "哈哈", uid=1))
    controller._on_online_count(12)
    controller._finish_stats_session()
    records = controller.session_records()
    assert len(records) == 1
    assert records[0].danmaku_count == 1
    assert records[0].peak_online == 12
    assert records[0].is_record is True
    assert list((tmp_path / "reports").glob("session-*.html"))
    assert controller.achievements.is_unlocked("first_live")
    controller.shutdown()
