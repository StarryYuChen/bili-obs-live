from __future__ import annotations

import logging
import threading
import time
from contextlib import suppress

import obsws_python as obs
from obsws_python.error import OBSSDKError, OBSSDKRequestError, OBSSDKTimeoutError

from ..errors import (
    ObsAlreadyStreamingError,
    ObsError,
    ObsRequestError,
)
from ..models import (
    ObsConnectionInfo,
    ObsInputState,
    ObsSceneState,
    ObsStats,
    ObsStreamSettings,
    ObsStreamStatus,
)
from .errors import already_streaming_error, raise_obs_error

logger = logging.getLogger(__name__)


class ObsService:
    """Thread-safe OBS request client.

    All requests are serialised because a ReqClient owns one WebSocket. The
    event listener is a separate client/connection owned by ObsEventListener.
    """

    def __init__(self, host: str, port: int, password: str) -> None:
        self.host = host
        self.port = int(port)
        self._password = password
        self._client: obs.ReqClient | None = None
        self._lock = threading.RLock()

    def close(self) -> None:
        with self._lock:
            if self._client is not None:
                with suppress(Exception):
                    self._client.disconnect()
                self._client = None

    def _invalidate(self) -> None:
        if self._client is not None:
            with suppress(Exception):
                self._client.disconnect()
            self._client = None

    def _ensure_client(self) -> obs.ReqClient:
        if self._client is not None:
            return self._client
        try:
            self._client = obs.ReqClient(
                host=self.host,
                port=self.port,
                password=self._password,
                timeout=5,
            )
        except Exception as exc:
            raise_obs_error(exc)
        return self._client

    def _call(self, method: str, *args: object, **kwargs: object):  # type: ignore[no-untyped-def]
        with self._lock:
            client = self._ensure_client()
            try:
                return getattr(client, method)(*args, **kwargs)
            except Exception as exc:
                # A rejected request (for example StartStream while an output
                # is busy) does not mean the socket is broken. Keep the client
                # usable so the caller can restore the previous settings.
                if not isinstance(exc, OBSSDKRequestError) and isinstance(
                    exc, (ConnectionRefusedError, OSError, OBSSDKTimeoutError, OBSSDKError)
                ):
                    self._invalidate()
                raise_obs_error(exc)

    def test_connection(self) -> ObsConnectionInfo:
        raw = self._call("send", "GetVersion", raw=True)
        if not isinstance(raw, dict):
            raise ObsRequestError("OBS 返回的版本信息格式不正确。")
        return ObsConnectionInfo(
            obs_version=str(raw.get("obsVersion") or "未知"),
            websocket_version=str(raw.get("obsWebSocketVersion") or "未知"),
        )

    def get_stream_status(self) -> ObsStreamStatus:
        raw = self._call("send", "GetStreamStatus", raw=True)
        if not isinstance(raw, dict):
            raise ObsRequestError("OBS 返回的推流状态格式不正确。")
        return ObsStreamStatus(
            active=bool(raw.get("outputActive")),
            reconnecting=bool(raw.get("outputReconnecting")),
            output_bytes=_int(raw.get("outputBytes")),
            output_duration_ms=_int(raw.get("outputDuration")),
            output_skipped_frames=_int(raw.get("outputSkippedFrames")),
            output_total_frames=_int(raw.get("outputTotalFrames")),
        )

    def get_stats(self) -> ObsStats:
        raw = self._call("send", "GetStats", raw=True)
        if not isinstance(raw, dict):
            raise ObsRequestError("OBS 返回的性能数据格式不正确。")
        return ObsStats(
            active_fps=_float(raw.get("activeFps")),
            cpu_usage=_float(raw.get("cpuUsage")),
            output_skipped_frames=_int(raw.get("outputSkippedFrames")),
            output_total_frames=_int(raw.get("outputTotalFrames")),
        )

    def get_health_snapshot(self) -> tuple[ObsStreamStatus, ObsStats]:
        return self.get_stream_status(), self.get_stats()

    def get_scene_list(self) -> ObsSceneState:
        raw = self._call("send", "GetSceneList", raw=True)
        if not isinstance(raw, dict):
            raise ObsRequestError("OBS 返回的场景列表格式不正确。")
        scenes = raw.get("scenes")
        names: list[str] = []
        if isinstance(scenes, list):
            for scene in scenes:
                if isinstance(scene, dict) and scene.get("sceneName"):
                    names.append(str(scene["sceneName"]))
        return ObsSceneState(
            current=str(raw.get("currentProgramSceneName") or ""),
            scenes=tuple(names),
        )

    def get_control_snapshot(self) -> tuple[ObsSceneState, tuple[ObsInputState, ...]]:
        scenes = self.get_scene_list()
        raw = self._call("send", "GetInputList", raw=True)
        inputs: list[ObsInputState] = []
        if isinstance(raw, dict) and isinstance(raw.get("inputs"), list):
            for item in raw["inputs"]:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("inputName") or "")
                kind = str(item.get("inputKind") or "")
                if not name or not _is_audio_input(kind):
                    continue
                muted = self._call(
                    "send",
                    "GetInputMute",
                    {"inputName": name},
                    raw=True,
                )
                muted_value = bool(muted.get("inputMuted")) if isinstance(muted, dict) else False
                inputs.append(ObsInputState(name=name, kind=kind, muted=muted_value))
        return scenes, tuple(inputs)

    def set_current_program_scene(self, scene_name: str) -> None:
        if not scene_name:
            raise ObsRequestError("场景名称为空。")
        self._call("set_current_program_scene", scene_name)

    def toggle_input_mute(self, input_name: str) -> None:
        if not input_name:
            raise ObsRequestError("音源名称为空。")
        self._call("toggle_input_mute", input_name)

    def get_source_filter_kinds(self) -> tuple[str, ...]:
        raw = self._call("send", "GetSourceFilterKindList", raw=True)
        values = raw.get("sourceFilterKinds") if isinstance(raw, dict) else None
        if not isinstance(values, list):
            values = raw.get("sourceFilterKindList") if isinstance(raw, dict) else None
        if not isinstance(values, list):
            return ()
        return tuple(str(value) for value in values if isinstance(value, str))

    def get_source_filter_list(self, source_name: str) -> list[dict[str, object]]:
        raw = self._call("send", "GetSourceFilterList", {"sourceName": source_name}, raw=True)
        filters = raw.get("filters") if isinstance(raw, dict) else None
        return (
            [dict(item) for item in filters if isinstance(item, dict)]
            if isinstance(filters, list)
            else []
        )

    def create_source_filter(
        self,
        source_name: str,
        filter_name: str,
        filter_kind: str,
        settings: dict[str, object],
    ) -> None:
        self._call("create_source_filter", source_name, filter_name, filter_kind, settings)

    def set_source_filter_settings(
        self, source_name: str, filter_name: str, settings: dict[str, object]
    ) -> None:
        self._call("set_source_filter_settings", source_name, filter_name, settings)

    def set_source_filter_enabled(self, source_name: str, filter_name: str, enabled: bool) -> None:
        self._call("set_source_filter_enabled", source_name, filter_name, enabled)

    def set_source_filter_index(self, source_name: str, filter_name: str, index: int) -> None:
        self._call("set_source_filter_index", source_name, filter_name, max(0, index))

    def remove_source_filter(self, source_name: str, filter_name: str) -> None:
        self._call("remove_source_filter", source_name, filter_name)

    def get_stream_settings(self) -> ObsStreamSettings:
        raw = self._call("send", "GetStreamServiceSettings", raw=True)
        if not isinstance(raw, dict):
            raise ObsRequestError("OBS 返回的推流设置格式不正确。")
        settings = raw.get("streamServiceSettings")
        return ObsStreamSettings(
            service_type=str(raw.get("streamServiceType") or ""),
            settings=dict(settings) if isinstance(settings, dict) else {},
        )

    def start_stream(self, addr: str, key: str) -> ObsStreamSettings:
        """Apply Bilibili RTMP settings and start OBS streaming.

        Returns a snapshot of the previous settings so the caller can restore it
        later. If OBS is already streaming, nothing is overwritten.
        """
        if not addr or not key:
            raise ObsRequestError("推流地址或密钥为空，无法启动 OBS。")
        status = self.get_stream_status()
        if status.active:
            raise already_streaming_error()

        snapshot = self.get_stream_settings()
        try:
            self._call(
                "set_stream_service_settings",
                "rtmp_custom",
                {"server": addr, "key": key},
            )
            self._call("start_stream")
        except Exception:
            with suppress(Exception):
                self.restore_settings(snapshot)
            raise

        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            try:
                if self.get_stream_status().active:
                    logger.info("OBS 已开始推流")
                    return snapshot
            except ObsError:
                pass
            time.sleep(0.3)
        with suppress(ObsError):
            self.stop_stream()
        raise ObsRequestError("OBS 启动推流超时，请检查 OBS 的推流状态。")

    def stop_stream(self) -> None:
        status = self.get_stream_status()
        if not status.active:
            return
        self._call("stop_stream")
        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline:
            try:
                if not self.get_stream_status().active:
                    logger.info("OBS 已停止推流")
                    return
            except ObsError:
                pass
            time.sleep(0.25)
        raise ObsRequestError("OBS 停止推流超时，请手动停止 OBS 推流。")

    def restore_settings(self, snapshot: ObsStreamSettings) -> None:
        if not snapshot.service_type:
            return
        if self.get_stream_status().active:
            raise ObsAlreadyStreamingError("OBS 仍在推流，无法恢复旧推流设置。")
        self._call(
            "set_stream_service_settings",
            snapshot.service_type,
            snapshot.settings,
        )
        logger.info("已恢复 OBS 原有推流设置")


def _int(value: object, default: int = 0) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _float(value: object, default: float = 0.0) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _is_audio_input(kind: str) -> bool:
    lowered = kind.lower()
    return any(
        marker in lowered for marker in ("wasapi", "coreaudio", "pulse", "alsa", "audio", "jack")
    )


def obs_is_available(host: str, port: int, password: str) -> bool:
    service = ObsService(host, port, password)
    try:
        service.test_connection()
        return True
    except ObsError:
        return False
    finally:
        service.close()
