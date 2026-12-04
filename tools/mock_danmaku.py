from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QObject, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from bili_obs.danmaku.models import DanmakuKind, DanmakuMessage  # noqa: E402
from bili_obs.danmaku.parser import parse_message, parse_online_rank_count  # noqa: E402
from bili_obs.security.secrets_store import SecretsStore  # noqa: E402
from bili_obs.session.controller import AppController  # noqa: E402
from bili_obs.settings import SettingsStore  # noqa: E402
from bili_obs.stats import StatsStore  # noqa: E402
from bili_obs.ui.overlay.window import OverlayWindow  # noqa: E402
from bili_obs.ui.styles import APP_QSS  # noqa: E402


class MockFeed(QObject):
    def __init__(self, overlay: OverlayWindow, controller: AppController) -> None:
        super().__init__(overlay)
        self.overlay = overlay
        self.controller = controller
        self.index = 0
        self.enter_message = parse_message(
            {
                "cmd": "INTERACT_WORD",
                "data": {
                    "uname": "新观众",
                    "uid": 123456,
                    "msg_type": 1,
                    "fans_medal": {"medal_name": "新粉", "medal_level": 3},
                },
            }
        )
        self.messages = [
            DanmakuMessage(DanmakuKind.DANMU, "小明", "主播晚上好！", "粉丝团", 12),
            DanmakuMessage(DanmakuKind.DANMU, "路人甲", "这个操作太秀了", "", 0),
            DanmakuMessage(DanmakuKind.GIFT, "小红", gift_name="辣条", gift_count=5, is_paid=False),
            DanmakuMessage(
                DanmakuKind.GIFT, "老板", gift_name="小心心", gift_count=10, is_paid=True
            ),
            DanmakuMessage(DanmakuKind.SUPER_CHAT, "金主", "点歌《夜曲》，谢谢主播！", price=30.0),
            DanmakuMessage(
                DanmakuKind.GUARD, "舰长A", gift_name="舰长", gift_count=1, guard_level=3
            ),
            DanmakuMessage(DanmakuKind.DANMU, "老观众", "又来看直播啦", "老粉", 25),
        ]
        self.timer = QTimer(self)
        self.timer.setInterval(1600)
        self.timer.timeout.connect(self.emit_next)

    def start(self) -> None:
        self.emit_next()
        self.timer.start()

    def emit_next(self) -> None:
        if self.enter_message is not None and self.index % 4 == 3:
            self.overlay.append_message(self.enter_message)
            self.controller.viewer_enter.emit(self.enter_message)
        else:
            self.overlay.append_message(self.messages[self.index % len(self.messages)])
        count = parse_online_rank_count(
            {"cmd": "ONLINE_RANK_COUNT", "data": {"count": 1200 + self.index * 3}}
        )
        if count is not None:
            self.controller.viewer_count_changed.emit(count)
        self.index += 1


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("BiliOBSLive Mock")
    app.setStyle("Fusion")
    app.setStyleSheet(APP_QSS)

    temp_dir = Path(tempfile.mkdtemp(prefix="bili-obs-mock-"))
    controller = AppController(
        settings_store=SettingsStore(temp_dir / "settings.json"),
        secrets_store=SecretsStore(temp_dir / "secrets.json"),
        stats_store=StatsStore(temp_dir / "stats.db"),
    )
    overlay = OverlayWindow(controller, mock_mode=True)
    overlay.set_status("本地 Mock 演示")
    overlay.set_connected(True)
    overlay.show_overlay()
    if "--locked" in sys.argv:
        overlay.set_locked(True)

    feed = MockFeed(overlay, controller)
    feed.start()
    overlay.closed.connect(app.quit)
    app.aboutToQuit.connect(overlay.shutdown)
    app.aboutToQuit.connect(controller.shutdown)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
