from __future__ import annotations

from bili_obs.danmaku.models import DanmakuKind, DanmakuMessage, OnlineRankEntry, OnlineRankSnapshot
from bili_obs.models import (
    Account,
    AreaGroup,
    AreaOption,
    ObsHealth,
    ObsInputState,
    ObsSceneState,
    StreamCredentials,
)
from bili_obs.security.secrets_store import SecretsStore
from bili_obs.session.controller import AppController
from bili_obs.settings import SettingsStore
from bili_obs.stats import StatsStore
from bili_obs.ui.main_window import MainWindow


def make_controller(tmp_path) -> AppController:
    return AppController(
        settings_store=SettingsStore(tmp_path / "settings.json"),
        secrets_store=SecretsStore(tmp_path / "secrets.json"),
        stats_store=StatsStore(tmp_path / "stats.db"),
    )


def test_main_window_constructs_offscreen(qtbot, tmp_path) -> None:
    controller = make_controller(tmp_path)
    window = MainWindow(controller)
    qtbot.addWidget(window)
    window.show()
    qtbot.wait(50)
    assert window.isVisible()
    assert "BiliOBSLive" in window.windowTitle()
    window.close()
    controller.shutdown()


def test_live_page_locks_configuration_while_live(qtbot, tmp_path) -> None:
    controller = make_controller(tmp_path)
    controller.account = Account(
        uid="42",
        uname="tester",
        room_id="100",
        cookies={"SESSDATA": "secret", "bili_jct": "csrf"},
    )
    controller.state.logged_in()
    controller.settings.last_area_id = 235
    window = MainWindow(controller)
    qtbot.addWidget(window)
    window.show()

    areas = [AreaGroup("虚拟", (AreaOption("虚拟", "虚拟主播", 235),))]
    controller.areas = areas
    controller.account_changed.emit(controller.account)
    controller.areas_changed.emit(areas)
    controller.phase_changed.emit("idle", "")
    page = window.live_page
    assert page.start_btn.isEnabled()

    controller.state.live(StreamCredentials("rtmp://x", "key"), obs_managed=True)
    controller.stream_ready.emit(StreamCredentials("rtmp://x", "key"))
    controller.phase_changed.emit("live", "")
    assert not page.title_edit.isEnabled()
    assert not page.area_btn.isEnabled()
    assert page.start_btn.text() == "停止直播"

    controller.state.idle_after_stop()
    window.close()
    controller.shutdown()


def test_viewer_and_obs_pages_render_lightweight_data(qtbot, tmp_path) -> None:
    controller = make_controller(tmp_path)
    window = MainWindow(controller)
    qtbot.addWidget(window)
    window.show()

    window.viewer_page._set_rank(
        OnlineRankSnapshot(
            online_num=88,
            entries=(OnlineRankEntry(rank=1, uid=1, uname="观众", score=1234),),
        )
    )
    window.viewer_page._on_enter(
        DanmakuMessage(DanmakuKind.INTERACT, "新观众", "进入直播间", "新粉", 3)
    )
    window.obs_page._on_scenes(ObsSceneState("主场景", ("主场景", "聊天")))
    window.obs_page._on_inputs((ObsInputState("麦克风", "wasapi_input_capture", False),))
    window.obs_page._on_health(
        ObsHealth(bitrate_kbps=6000, fps=60, dropped_frames=2, drop_rate=0.1, duration_seconds=90)
    )
    assert window.viewer_page.count_label.text() == "88"
    assert window.viewer_page.rank_table.rowCount() == 1
    assert window.viewer_page.enter_list.count() == 1
    assert window.obs_page.scene_combo.currentText() == "主场景"
    assert window.obs_page.audio_table.rowCount() == 1
    assert "kbps" in window.obs_page.bitrate_label.text()
    window.close()
    controller.shutdown()
