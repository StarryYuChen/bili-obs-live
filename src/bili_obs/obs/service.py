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
from ..models import ObsConnectionInfo, ObsStreamSettings, ObsStreamStatus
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
        )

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


def obs_is_available(host: str, port: int, password: str) -> bool:
    service = ObsService(host, port, password)
    try:
        service.test_connection()
        return True
    except ObsError:
        return False
    finally:
        service.close()
