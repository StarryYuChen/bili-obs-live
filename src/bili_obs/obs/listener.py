from __future__ import annotations

import logging
import threading
from contextlib import suppress

import obsws_python as obs
from obsws_python.subs import Subs
from PySide6.QtCore import QObject, Signal

from .errors import describe_obs_exception

logger = logging.getLogger(__name__)


class ObsEventListener(QObject):
    """Background OBS event connection with reconnect.

    The EventClient owns its own receive thread. We keep a small supervisor
    thread so an OBS restart automatically reconnects.
    """

    connection_changed = Signal(bool, str)
    stream_state_changed = Signal(bool, str)
    current_scene_changed = Signal(str)
    input_mute_changed = Signal(str, bool)

    def __init__(self, host: str, port: int, password: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.host = host
        self.port = int(port)
        self._password = password
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._connected = False
        self._last_error = ""

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="obs-event-listener", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None

    def _emit_connection(self, connected: bool, message: str = "") -> None:
        if connected == self._connected and message == self._last_error:
            return
        self._connected = connected
        self._last_error = message
        self.connection_changed.emit(connected, message)

    def _run(self) -> None:
        while not self._stop.is_set():
            client: obs.EventClient | None = None
            try:
                client = obs.EventClient(
                    host=self.host,
                    port=self.port,
                    password=self._password,
                    subs=Subs.OUTPUTS | Subs.SCENES | Subs.INPUTS,
                    timeout=5,
                )
                client.callback.register(self.on_stream_state_changed)
                client.callback.register(self.on_current_program_scene_changed)
                client.callback.register(self.on_input_mute_state_changed)
                self._emit_connection(True, "")
                logger.info("OBS 事件监听已连接")
                while not self._stop.is_set():
                    worker = getattr(client, "worker", None)
                    if worker is not None and not worker.is_alive():
                        break
                    self._stop.wait(1.0)
            except Exception as exc:
                message = describe_obs_exception(exc)
                self._emit_connection(False, message)
                logger.info("OBS 事件监听未连接：%s", message)
            finally:
                if client is not None:
                    with suppress(Exception):
                        client.disconnect()
            if self._stop.is_set():
                break
            self._emit_connection(False, self._last_error or "OBS 连接已断开")
            self._stop.wait(5.0)
        self._emit_connection(False, "OBS 连接已停止")

    def on_stream_state_changed(self, data: object) -> None:
        try:
            active = bool(getattr(data, "output_active", False))
            state = str(getattr(data, "output_state", ""))
            self.stream_state_changed.emit(active, state)
        except Exception:
            logger.warning("处理 OBS 推流状态事件失败")

    def on_current_program_scene_changed(self, data: object) -> None:
        try:
            scene_name = str(getattr(data, "scene_name", "") or "")
            if scene_name:
                self.current_scene_changed.emit(scene_name)
        except Exception:
            logger.warning("处理 OBS 场景切换事件失败")

    def on_input_mute_state_changed(self, data: object) -> None:
        try:
            input_name = str(getattr(data, "input_name", "") or "")
            muted = bool(getattr(data, "input_muted", False))
            if input_name:
                self.input_mute_changed.emit(input_name, muted)
        except Exception:
            logger.warning("处理 OBS 静音事件失败")


def obs_state_is_stopped(state: str) -> bool:
    return "STOPPED" in state.upper()
