from __future__ import annotations

from PySide6.QtWidgets import QApplication

from bili_obs.models import Account, StopPolicy, StreamCredentials
from bili_obs.security.secrets_store import SecretsStore
from bili_obs.session.controller import AppController
from bili_obs.settings import SettingsStore
from bili_obs.stats import StatsStore


def make_controller(tmp_path) -> AppController:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    controller = AppController(
        settings_store=SettingsStore(tmp_path / "settings.json"),
        secrets_store=SecretsStore(tmp_path / "secrets.json"),
        stats_store=StatsStore(tmp_path / "stats.db"),
    )
    controller.account = Account(
        uid="42",
        uname="tester",
        room_id="100",
        cookies={"SESSDATA": "secret", "bili_jct": "csrf"},
    )
    controller.state.logged_in()
    controller.state.live(StreamCredentials("rtmp://x", "key"), obs_managed=True)
    return controller


def test_auto_policy_closes_live(tmp_path) -> None:
    controller = make_controller(tmp_path)
    controller.settings.stop_policy = StopPolicy.AUTO
    called: list[bool] = []
    controller.stop_live = lambda: called.append(True)  # type: ignore[method-assign]
    controller._on_obs_stream_state(False, "OBS_WEBSOCKET_OUTPUT_STOPPED")
    assert called == [True]
    controller.shutdown()


def test_ask_policy_emits_prompt(tmp_path) -> None:
    controller = make_controller(tmp_path)
    controller.settings.stop_policy = StopPolicy.ASK
    prompted: list[bool] = []
    controller.obs_stopped_while_live.connect(lambda: prompted.append(True))
    controller._on_obs_stream_state(False, "OBS_WEBSOCKET_OUTPUT_STOPPED")
    assert prompted == [True]
    controller.shutdown()


def test_reconnecting_event_does_not_trigger(tmp_path) -> None:
    controller = make_controller(tmp_path)
    controller.settings.stop_policy = StopPolicy.AUTO
    called: list[bool] = []
    controller.stop_live = lambda: called.append(True)  # type: ignore[method-assign]
    controller._on_obs_stream_state(False, "OBS_WEBSOCKET_OUTPUT_RECONNECTING")
    assert called == []
    controller.shutdown()
