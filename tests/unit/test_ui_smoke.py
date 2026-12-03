from __future__ import annotations

from bili_obs.models import Account, AreaGroup, AreaOption, StreamCredentials
from bili_obs.security.secrets_store import SecretsStore
from bili_obs.session.controller import AppController
from bili_obs.settings import SettingsStore
from bili_obs.ui.main_window import MainWindow


def make_controller(tmp_path) -> AppController:
    return AppController(
        settings_store=SettingsStore(tmp_path / "settings.json"),
        secrets_store=SecretsStore(tmp_path / "secrets.json"),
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
