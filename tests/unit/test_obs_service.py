from __future__ import annotations

import pytest

from bili_obs.errors import ObsAlreadyStreamingError, ObsRequestError
from bili_obs.obs.service import ObsService


class FakeReqClient:
    def __init__(self) -> None:
        self.active = False
        self.reconnecting = False
        self.calls: list[object] = []
        self.old_settings = {"server": "rtmp://old", "key": "old-key"}
        self.service_type = "rtmp_custom"
        self.fail_start = False
        self.fail_stop = False
        self.output_bytes = 123456
        self.output_duration = 60_000
        self.scenes = ["主场景", "聊天"]
        self.current_scene = "主场景"
        self.inputs = [
            {"inputName": "麦克风", "inputKind": "wasapi_input_capture"},
            {"inputName": "桌面音频", "inputKind": "wasapi_output_capture"},
            {"inputName": "摄像头", "inputKind": "dshow_input"},
        ]
        self.muted = {"麦克风": False, "桌面音频": True}
        self.filter_kinds = [
            "noise_suppress_filter_v2",
            "noise_gate_filter",
            "basic_eq_filter",
            "compressor_filter",
            "limiter_filter",
        ]
        self.filters = {}

    def send(self, param, data=None, raw=False):  # noqa: ANN001, ANN201
        self.calls.append(("send", param))
        if param == "GetVersion":
            return {"obsVersion": "30.2.2", "obsWebSocketVersion": "5.5.2"}
        if param == "GetStreamStatus":
            return {
                "outputActive": self.active,
                "outputReconnecting": self.reconnecting,
                "outputBytes": self.output_bytes,
                "outputDuration": self.output_duration,
                "outputSkippedFrames": 12,
                "outputTotalFrames": 6000,
            }
        if param == "GetStats":
            return {
                "activeFps": 59.9,
                "cpuUsage": 12.5,
                "outputSkippedFrames": 12,
                "outputTotalFrames": 6000,
            }
        if param == "GetStreamServiceSettings":
            return {
                "streamServiceType": self.service_type,
                "streamServiceSettings": dict(self.old_settings),
            }
        if param == "GetSceneList":
            return {
                "currentProgramSceneName": self.current_scene,
                "scenes": [{"sceneName": name} for name in self.scenes],
            }
        if param == "GetInputList":
            return {"inputs": list(self.inputs)}
        if param == "GetInputMute":
            name = data["inputName"]
            return {"inputMuted": self.muted[name]}
        if param == "GetSourceFilterKindList":
            return {"sourceFilterKinds": list(self.filter_kinds)}
        if param == "GetSourceFilterList":
            return {"filters": [dict(item) for item in self.filters.values()]}
        raise AssertionError(param)

    def set_stream_service_settings(self, service_type, settings):  # noqa: ANN001
        self.calls.append(("set_settings", service_type, dict(settings)))
        self.service_type = service_type
        self.old_settings = dict(settings)

    def start_stream(self) -> None:
        self.calls.append(("start",))
        if self.fail_start:
            raise RuntimeError("start failed")
        self.active = True

    def stop_stream(self) -> None:
        self.calls.append(("stop",))
        if self.fail_stop:
            raise RuntimeError("stop failed")
        self.active = False

    def set_current_program_scene(self, scene_name):  # noqa: ANN001
        self.calls.append(("set_scene", scene_name))
        self.current_scene = scene_name

    def toggle_input_mute(self, input_name):  # noqa: ANN001
        self.calls.append(("toggle_mute", input_name))
        self.muted[input_name] = not self.muted[input_name]

    def create_source_filter(self, source, name, kind, settings):  # noqa: ANN001
        self.calls.append(("create_filter", name, kind))
        self.filters[name] = {
            "filterName": name,
            "filterKind": kind,
            "filterEnabled": True,
            "filterSettings": dict(settings),
        }

    def set_source_filter_settings(self, source, name, settings):  # noqa: ANN001
        self.calls.append(("filter_settings", name))
        self.filters[name]["filterSettings"] = dict(settings)

    def set_source_filter_enabled(self, source, name, enabled):  # noqa: ANN001
        self.calls.append(("filter_enabled", name, enabled))

    def set_source_filter_index(self, source, name, index):  # noqa: ANN001
        self.calls.append(("filter_index", name, index))

    def remove_source_filter(self, source, name):  # noqa: ANN001
        self.calls.append(("remove_filter", name))
        self.filters.pop(name, None)

    def disconnect(self) -> None:
        self.calls.append(("disconnect",))


def make_service(client: FakeReqClient) -> ObsService:
    service = ObsService("127.0.0.1", 4455, "")
    service._client = client  # type: ignore[assignment]
    return service


def test_start_stream_applies_settings_and_returns_snapshot() -> None:
    client = FakeReqClient()
    snapshot = make_service(client).start_stream("rtmp://bili/live", "?key=secret")
    assert snapshot.service_type == "rtmp_custom"
    assert snapshot.settings["server"] == "rtmp://old"
    assert (
        "set_settings",
        "rtmp_custom",
        {"server": "rtmp://bili/live", "key": "?key=secret"},
    ) in client.calls
    assert ("start",) in client.calls


def test_start_stream_refuses_when_already_streaming() -> None:
    client = FakeReqClient()
    client.active = True
    with pytest.raises(ObsAlreadyStreamingError):
        make_service(client).start_stream("rtmp://bili/live", "key")
    assert not any(call[0] == "set_settings" for call in client.calls)


def test_start_stream_restores_settings_on_failure() -> None:
    client = FakeReqClient()
    client.fail_start = True
    with pytest.raises(ObsRequestError):
        make_service(client).start_stream("rtmp://bili/live", "key")
    assert any(
        call[0] == "set_settings" and call[2]["server"] == "rtmp://old" for call in client.calls
    )


def test_stop_stream() -> None:
    client = FakeReqClient()
    client.active = True
    make_service(client).stop_stream()
    assert client.active is False
    assert ("stop",) in client.calls


def test_connection_returns_versions() -> None:
    info = make_service(FakeReqClient()).test_connection()
    assert info.obs_version == "30.2.2"
    assert info.websocket_version == "5.5.2"


def test_health_stats_and_scene_input_snapshot() -> None:
    client = FakeReqClient()
    service = make_service(client)
    status, stats = service.get_health_snapshot()
    assert status.output_bytes == 123456
    assert status.output_duration_ms == 60_000
    assert stats.active_fps == 59.9
    scenes, inputs = service.get_control_snapshot()
    assert scenes.current == "主场景"
    assert scenes.scenes == ("主场景", "聊天")
    assert [(item.name, item.muted) for item in inputs] == [
        ("麦克风", False),
        ("桌面音频", True),
    ]


def test_scene_and_mute_remote_calls() -> None:
    client = FakeReqClient()
    service = make_service(client)
    service.set_current_program_scene("聊天")
    service.toggle_input_mute("麦克风")
    assert ("set_scene", "聊天") in client.calls
    assert ("toggle_mute", "麦克风") in client.calls


def test_filter_kinds_list_and_crud() -> None:
    client = FakeReqClient()
    service = make_service(client)
    assert "noise_gate_filter" in service.get_source_filter_kinds()
    service.create_source_filter("麦克风", "[BiliOBS] 噪声门", "noise_gate_filter", {"x": 1})
    service.set_source_filter_settings("麦克风", "[BiliOBS] 噪声门", {"x": 2})
    service.set_source_filter_enabled("麦克风", "[BiliOBS] 噪声门", True)
    service.set_source_filter_index("麦克风", "[BiliOBS] 噪声门", 0)
    filters = service.get_source_filter_list("麦克风")
    assert filters[0]["filterSettings"] == {"x": 2}
    service.remove_source_filter("麦克风", "[BiliOBS] 噪声门")
    assert service.get_source_filter_list("麦克风") == []
