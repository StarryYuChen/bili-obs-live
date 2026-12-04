from __future__ import annotations

from bili_obs.danmaku.models import DanmakuKind, DanmakuMessage
from bili_obs.security.secrets_store import SecretsStore
from bili_obs.session.controller import AppController
from bili_obs.settings import SettingsStore
from bili_obs.stats import StatsStore
from bili_obs.ui.overlay.window import OverlayWindow


def test_overlay_messages_and_lock_toggle(qtbot, tmp_path) -> None:
    controller = AppController(
        settings_store=SettingsStore(tmp_path / "settings.json"),
        secrets_store=SecretsStore(tmp_path / "secrets.json"),
        stats_store=StatsStore(tmp_path / "stats.db"),
    )
    overlay = OverlayWindow(controller, mock_mode=True)
    qtbot.addWidget(overlay)
    overlay.show_overlay()
    qtbot.wait(30)
    assert overlay.isVisible()

    for message in (
        DanmakuMessage(DanmakuKind.DANMU, "小明", "你好", "粉丝团", 12),
        DanmakuMessage(DanmakuKind.GIFT, "小红", gift_name="辣条", gift_count=2),
        DanmakuMessage(DanmakuKind.SUPER_CHAT, "金主", "点歌", price=30),
        DanmakuMessage(DanmakuKind.GUARD, "舰长A", gift_name="舰长", guard_level=3),
    ):
        overlay.append_message(message)

    assert overlay.text.document().blockCount() >= 4
    for index in range(250):
        overlay.append_message(DanmakuMessage(DanmakuKind.DANMU, f"用户{index}", "测试"))
    assert overlay.text.document().blockCount() <= 201
    overlay.set_locked(True)
    assert overlay.is_locked is True
    assert not overlay.header.isVisible()
    assert not overlay.grip.isVisible()
    overlay.set_locked(False)
    assert overlay.is_locked is False
    assert overlay.header.isVisible()
    assert overlay.grip.isVisible()

    overlay.hide_overlay()
    assert controller.settings.overlay_visible is False
    overlay.shutdown()
    controller.shutdown()


def test_overlay_geometry_is_saved(qtbot, tmp_path) -> None:
    controller = AppController(
        settings_store=SettingsStore(tmp_path / "settings.json"),
        secrets_store=SecretsStore(tmp_path / "secrets.json"),
        stats_store=StatsStore(tmp_path / "stats.db"),
    )
    overlay = OverlayWindow(controller, mock_mode=True)
    qtbot.addWidget(overlay)
    overlay.setGeometry(160, 120, 480, 300)
    overlay._save_geometry()
    assert controller.settings.overlay_x == 160
    assert controller.settings.overlay_y == 120
    assert controller.settings.overlay_w == 480
    assert controller.settings.overlay_h == 300
    overlay.shutdown()
    controller.shutdown()
