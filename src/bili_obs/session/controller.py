from __future__ import annotations

import logging
import time
from collections.abc import Callable
from contextlib import suppress
from typing import Any

from PySide6.QtCore import QObject, QThreadPool, QTimer, Signal

from ..bilibili.auth import AuthService
from ..bilibili.client import BiliClient
from ..bilibili.live import LiveService
from ..danmaku.engine import DanmakuEngine
from ..danmaku.models import (
    DanmakuConfig,
    DanmakuKind,
    OnlineRankEntry,
    OnlineRankSnapshot,
)
from ..errors import BiliError, ObsError
from ..models import (
    Account,
    AreaGroup,
    LivePhase,
    ObsConnectionInfo,
    ObsSceneState,
    ObsStats,
    ObsStreamSettings,
    ObsStreamStatus,
    StartOutcome,
    StreamCredentials,
)
from ..obs.health import compute_health
from ..obs.listener import ObsEventListener, obs_state_is_stopped
from ..obs.service import ObsService
from ..security.redaction import redactor
from ..security.secrets_store import SecretsStore
from ..settings import SettingsStore
from ..workers import FunctionTask
from .state import SessionState

logger = logging.getLogger(__name__)


class AppController(QObject):
    account_changed = Signal(object)
    auth_required = Signal(str)
    qr_ready = Signal(object)
    login_status = Signal(int, str)
    areas_changed = Signal(object)
    phase_changed = Signal(str, str)
    stream_ready = Signal(object)
    face_required = Signal(object)
    face_verified = Signal(bool)
    warning = Signal(str)
    error = Signal(str)
    busy_changed = Signal(bool)
    obs_connection_changed = Signal(bool, str)
    obs_status_changed = Signal(str)
    obs_test_result = Signal(bool, str)
    obs_stopped_while_live = Signal()
    danmaku_message = Signal(object)
    danmaku_status = Signal(str)
    danmaku_connected = Signal(bool)
    danmaku_send_result = Signal(bool, str)
    viewer_enter = Signal(object)
    viewer_count_changed = Signal(int)
    online_rank_changed = Signal(object)
    viewer_refresh_state = Signal(bool, str)
    obs_health_changed = Signal(object)
    obs_scene_state_changed = Signal(object)
    obs_inputs_changed = Signal(object)
    obs_current_scene_changed = Signal(str)
    obs_input_mute_changed = Signal(str, bool)
    obs_control_status = Signal(str)
    settings_changed = Signal()
    shutdown_ready = Signal()

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        settings_store: SettingsStore | None = None,
        secrets_store: SecretsStore | None = None,
        client: BiliClient | None = None,
    ) -> None:
        super().__init__(parent)
        self.settings_store = settings_store or SettingsStore()
        self.secrets_store = secrets_store or SecretsStore()
        secrets = self.secrets_store.load()
        self.account: Account | None = None
        self.areas: list[AreaGroup] = []
        self.state = SessionState()
        self.client = client or BiliClient()
        self.auth = AuthService(self.client, self.secrets_store)
        self.live = LiveService(self.client)
        self.danmaku = DanmakuEngine(self)
        self.danmaku.message_received.connect(self._on_danmaku_message)
        self.danmaku.status_changed.connect(self.danmaku_status)
        self.danmaku.connected_changed.connect(self.danmaku_connected)
        self.danmaku.error_occurred.connect(self.error.emit)
        self.danmaku.online_count_changed.connect(self._on_online_count)
        self.danmaku.online_rank_changed.connect(self._on_online_rank)
        self._danmaku_connected = False
        self._danmaku_send_inflight = False
        self._danmaku_send_times: list[float] = []
        self._last_danmaku_send = 0.0
        self._viewer_count = 0
        self._online_entries: tuple[OnlineRankEntry, ...] = ()
        self._rank_inflight = False
        self._rank_timer = QTimer(self)
        self._rank_timer.setInterval(50_000)
        self._rank_timer.timeout.connect(lambda: self.refresh_online_rank(auto=True))
        self.danmaku.connected_changed.connect(self._on_danmaku_connected)
        self.obs = ObsService(
            self.settings.obs_host,
            self.settings.obs_port,
            secrets.obs_password,
        )
        self._obs_password = secrets.obs_password
        self.listener: ObsEventListener | None = None
        self._tasks: set[FunctionTask] = set()
        self._busy_count = 0
        self._qr_inflight = False
        self._qr_key: str | None = None
        self._face_inflight = False
        self._last_start_args: tuple[str, int] | None = None
        self._obs_snapshot: ObsStreamSettings | None = None
        self._obs_push_inflight = False
        self._stop_after_obs_push = False
        self._obs_prompt_active = False
        self._obs_connected = False
        self._obs_streaming = False
        self._obs_health_inflight = False
        self._obs_last_bytes = 0
        self._obs_last_time = 0.0
        self._obs_health_timer = QTimer(self)
        self._obs_health_timer.setInterval(2_000)
        self._obs_health_timer.timeout.connect(self._poll_obs_health)
        self._obs_control_inflight = False
        self._shutting_down = False

    @property
    def settings(self):  # type: ignore[no-untyped-def]
        return self.settings_store.data

    @property
    def phase(self) -> LivePhase:
        return self.state.phase

    @property
    def is_live(self) -> bool:
        return self.state.bili_live

    @property
    def obs_password(self) -> str:
        return self._obs_password

    def initialize(self) -> None:
        self._run(self.auth.restore_session, self._on_restored, self._on_restore_failed)

    def _on_restored(self, result: tuple[Account | None, str]) -> None:
        account, message = result
        if account is None:
            self.state.logged_out()
            self.phase_changed.emit(str(LivePhase.LOGGED_OUT), message or "请扫码登录")
            self.auth_required.emit(message or "请扫码登录")
            return
        self._set_account(account)
        self.state.logged_in()
        self.phase_changed.emit(str(LivePhase.IDLE), "")
        self.refresh_areas()
        self.start_obs_listener()

    def _on_restore_failed(self, message: str) -> None:
        self.state.logged_out()
        self.phase_changed.emit(str(LivePhase.LOGGED_OUT), message)
        self.auth_required.emit(message)

    def _set_account(self, account: Account | None) -> None:
        self.account = account
        if account is not None:
            redactor.add_many(account.cookies)
        self.account_changed.emit(account)

    # ---------------------------------------------------------------- tasks
    def _run(
        self,
        fn: Callable[[], Any],
        on_ok: Callable[[Any], None],
        on_err: Callable[[str], None] | None = None,
        *,
        busy: bool = False,
    ) -> None:
        if self._shutting_down:
            return
        task = FunctionTask(fn)
        self._tasks.add(task)
        if busy:
            self._busy_count += 1
            self.busy_changed.emit(True)

        def cleanup() -> None:
            self._tasks.discard(task)
            if busy:
                self._busy_count = max(0, self._busy_count - 1)
                if self._busy_count == 0:
                    self.busy_changed.emit(False)

        def handle_ok(result: object) -> None:
            try:
                on_ok(result)
            except Exception:
                logger.exception("处理后台任务结果失败")
                self.error.emit("操作结果处理失败，请查看日志后重试。")
            finally:
                cleanup()

        def handle_err(message: str) -> None:
            try:
                if on_err is not None:
                    on_err(message)
                else:
                    self.error.emit(message)
            finally:
                cleanup()

        task.signals.finished.connect(handle_ok)
        task.signals.failed.connect(handle_err)
        QThreadPool.globalInstance().start(task)

    # ------------------------------------------------------------- QR login
    def request_qr(self) -> None:
        if self._qr_inflight:
            return
        self._qr_inflight = True
        self._run(self.auth.generate_qr, self._on_qr_ready, self._on_qr_failed)

    def _on_qr_ready(self, qr: object) -> None:
        self._qr_inflight = False
        self._qr_key = getattr(qr, "key", None)
        self.qr_ready.emit(qr)

    def _on_qr_failed(self, message: str) -> None:
        self._qr_inflight = False
        self.login_status.emit(-1, message)

    def poll_qr(self) -> None:
        if self._qr_inflight or not self._qr_key:
            return
        self._qr_inflight = True
        key = self._qr_key

        def done(result: object) -> None:
            self._qr_inflight = False
            code = int(getattr(result, "code", -1))
            self.login_status.emit(code, str(getattr(result, "message", "")))
            if code == 0:
                self._qr_key = None
                account = getattr(result, "account", None)
                if isinstance(account, Account):
                    self._set_account(account)
                    self.state.logged_in()
                    self.phase_changed.emit(str(LivePhase.IDLE), "")
                    self.refresh_areas()
                    self.start_obs_listener()
            elif code == 86038:
                self._qr_key = None

        def failed(message: str) -> None:
            self._qr_inflight = False
            self.login_status.emit(-1, message)

        self._run(lambda: self.auth.poll_qr(key), done, failed)

    def connect_danmaku(self) -> None:
        if self.account is None:
            self.error.emit("请先扫码登录，再连接弹幕。")
            return
        if self.danmaku.is_running:
            return
        try:
            room_id = int(self.account.room_id)
            uid = int(self.account.uid)
        except (TypeError, ValueError):
            self.error.emit("直播间号或账号 ID 格式不正确，请重新登录。")
            return
        config = DanmakuConfig(
            room_id=room_id,
            uid=uid,
            cookies=dict(self.account.cookies),
        )
        self.danmaku.start(config)
        self.danmaku_status.emit("正在连接弹幕服务器…")
        self._update_rank_timer()

    def disconnect_danmaku(self) -> None:
        if not self.danmaku.is_running:
            self.danmaku_connected.emit(False)
            self._update_rank_timer()
            return
        self.danmaku.stop()
        self.danmaku_status.emit("弹幕已断开")
        self.danmaku_connected.emit(False)
        self._update_rank_timer()

    def _on_danmaku_connected(self, connected: bool) -> None:
        self._danmaku_connected = connected
        self._update_rank_timer()
        if connected:
            self.refresh_online_rank(auto=True)

    def _on_danmaku_message(self, message: object) -> None:
        if message is None:
            return
        if getattr(message, "kind", None) is DanmakuKind.INTERACT:
            self.viewer_enter.emit(message)
            if self.settings.overlay_show_entries:
                self.danmaku_message.emit(message)
            return
        self.danmaku_message.emit(message)

    def _on_online_count(self, count: int) -> None:
        self._viewer_count = max(0, int(count))
        self.viewer_count_changed.emit(self._viewer_count)

    def _on_online_rank(self, entries: object) -> None:
        if not isinstance(entries, tuple):
            return
        self._online_entries = entries[:50]
        self.online_rank_changed.emit(
            OnlineRankSnapshot(online_num=self._viewer_count, entries=self._online_entries)
        )

    def _update_rank_timer(self) -> None:
        active = self.account is not None and (self.state.bili_live or self._danmaku_connected)
        if active and not self._rank_timer.isActive():
            self._rank_timer.start()
        elif not active and self._rank_timer.isActive():
            self._rank_timer.stop()

    def refresh_online_rank(self, *, auto: bool = False) -> None:
        if self.account is None or self._rank_inflight:
            return
        if auto and not (self.state.bili_live or self._danmaku_connected):
            return
        self._rank_inflight = True
        if not auto:
            self.viewer_refresh_state.emit(True, "正在刷新高能榜…")
        account = self.account

        def done(result: object) -> None:
            self._rank_inflight = False
            if isinstance(result, OnlineRankSnapshot):
                self._viewer_count = max(0, result.online_num)
                self._online_entries = result.entries
                self.viewer_count_changed.emit(self._viewer_count)
                self.online_rank_changed.emit(result)
            self.viewer_refresh_state.emit(False, "高能榜已刷新")
            self._update_rank_timer()

        def failed(message: str) -> None:
            self._rank_inflight = False
            self.viewer_refresh_state.emit(False, "高能榜刷新失败")
            if not auto:
                self.warning.emit(f"高能榜刷新失败：{message}")

        self._run(
            lambda: self.live.get_online_gold_rank(account.room_id, account.uid),
            done,
            failed,
        )

    def send_danmaku(self, message: str) -> None:
        if self.account is None:
            self.danmaku_send_result.emit(False, "请先扫码登录。")
            return
        text = message.strip()
        if not text:
            self.danmaku_send_result.emit(False, "弹幕内容不能为空。")
            return
        if len(text) > 20:
            self.danmaku_send_result.emit(False, "弹幕最多 20 个字符。")
            return
        if self._danmaku_send_inflight:
            self.danmaku_send_result.emit(False, "上一条弹幕正在发送中，请稍候。")
            return
        now = time.monotonic()
        self._danmaku_send_times = [value for value in self._danmaku_send_times if now - value < 10]
        if now - self._last_danmaku_send < 2.0:
            self.danmaku_send_result.emit(False, "发送过快，请 2 秒后再试。")
            return
        if len(self._danmaku_send_times) >= 5:
            self.danmaku_send_result.emit(False, "10 秒内发送过于频繁，请稍后再试。")
            return
        self._danmaku_send_inflight = True
        self._last_danmaku_send = now
        self._danmaku_send_times.append(now)
        account = self.account

        def done(_result: object) -> None:
            self._danmaku_send_inflight = False
            self.danmaku_send_result.emit(True, "弹幕已发送")

        def failed(message: str) -> None:
            self._danmaku_send_inflight = False
            self.danmaku_send_result.emit(False, message)

        self._run(
            lambda: self.live.send_danmaku(
                account.room_id,
                text,
                account.cookies.get("bili_jct", ""),
            ),
            done,
            failed,
        )

    def update_overlay_settings(self, **values: object) -> None:
        int_fields = {
            "overlay_x",
            "overlay_y",
            "overlay_w",
            "overlay_h",
            "overlay_opacity",
            "overlay_font_size",
        }
        bool_fields = {
            "overlay_visible",
            "overlay_locked",
            "overlay_auto_show",
            "overlay_hotkey_enabled",
            "auto_connect_danmaku",
            "minimize_to_tray",
            "overlay_show_entries",
        }
        for key, value in values.items():
            if not hasattr(self.settings, key):
                continue
            if key in bool_fields:
                setattr(self.settings, key, bool(value))
            elif key in int_fields:
                if key in ("overlay_x", "overlay_y") and value is None:
                    setattr(self.settings, key, None)
                elif isinstance(value, int) and not isinstance(value, bool):
                    setattr(self.settings, key, value)
        self.settings_store.save()
        self.settings_changed.emit()

    def logout(self) -> None:
        if self.state.bili_live:
            self.error.emit("直播进行中，请先停止直播再退出登录。")
            return
        self.disconnect_danmaku()
        self.stop_obs_listener()
        self.auth.logout()
        self.account = None
        self.areas = []
        self._obs_password = self.secrets_store.load().obs_password
        self._set_account(None)
        self.areas_changed.emit([])
        self.state.logged_out()
        self.phase_changed.emit(str(LivePhase.LOGGED_OUT), "已退出登录")
        self.auth_required.emit("请扫码登录")
        self._update_rank_timer()

    # -------------------------------------------------------------- areas
    def refresh_areas(self) -> None:
        if self.account is None:
            return
        self._run(self.live.get_areas, self._on_areas)

    def _on_areas(self, areas: object) -> None:
        if isinstance(areas, list):
            self.areas = [area for area in areas if isinstance(area, AreaGroup)]
            self.areas_changed.emit(self.areas)

    def select_area(self, option: object) -> None:
        parent = getattr(option, "parent", "")
        name = getattr(option, "name", "")
        area_id = getattr(option, "area_id", None)
        if not parent or not name or not isinstance(area_id, int):
            return
        self.settings.last_area_id = area_id
        self.settings.last_area_name = [parent, name]
        self.settings_store.save()
        self.settings_changed.emit()

    # --------------------------------------------------------------- live
    def start_live(self, title: str, area_id: int | None) -> None:
        if self.account is None:
            self.error.emit("请先扫码登录。")
            return
        if not self.state.can_start() or self.state.phase is LivePhase.STARTING:
            return
        if area_id is None:
            self.error.emit("请先选择直播分区。")
            return
        self._last_start_args = (title.strip(), area_id)
        self.settings.last_title = title.strip()
        self.settings.last_area_id = area_id
        option = self.find_area(area_id)
        if option is not None:
            self.settings.last_area_name = [option.parent, option.name]
        self.settings_store.save()
        self.settings_changed.emit()
        self.state.starting()
        self.phase_changed.emit(str(LivePhase.STARTING), "正在获取推流码…")
        self._run(
            lambda: self._do_start_live(title.strip(), area_id),
            self._on_started,
            self._on_start_failed,
            busy=True,
        )

    def _do_start_live(self, title: str, area_id: int) -> StartOutcome:
        account = self.account
        if account is None:
            raise BiliError("登录状态已失效，请重新登录。")
        warning = ""
        if title:
            try:
                self.live.update_title(account.room_id, title, account.cookies.get("bili_jct", ""))
            except BiliError as exc:
                warning = f"标题更新失败：{exc}"
        result = self.live.start_live(
            room_id=account.room_id,
            area_id=area_id,
            csrf=account.cookies.get("bili_jct", ""),
            uid=account.uid,
        )
        return StartOutcome(result=result, warning=warning)

    def _on_started(self, outcome: object) -> None:
        if not isinstance(outcome, StartOutcome):
            self._on_start_failed("开播返回数据格式错误。")
            return
        if outcome.warning:
            self.warning.emit(outcome.warning)
        result = outcome.result
        if result.face is not None:
            self.state.start_failed()
            self.phase_changed.emit(str(LivePhase.IDLE), "需要核验")
            self.face_required.emit(result.face)
            return
        if result.credentials is None:
            self._on_start_failed("B站未返回推流信息。")
            return
        self.state.live(result.credentials, obs_managed=False)
        self.phase_changed.emit(str(LivePhase.LIVE), "B站已开播")
        self.stream_ready.emit(result.credentials)
        self._update_rank_timer()
        if self.settings.auto_connect_danmaku:
            self.connect_danmaku()
        if self.settings.auto_push:
            self._start_obs_push(result.credentials)
        else:
            self.obs_status_changed.emit("自动推流已关闭，请手动复制推流信息")

    def _on_start_failed(self, message: str) -> None:
        self.state.start_failed()
        self.phase_changed.emit(str(LivePhase.IDLE), "开播失败")
        self.error.emit(message)

    def retry_start_live(self) -> None:
        if self._last_start_args is None:
            return
        title, area_id = self._last_start_args
        self.start_live(title, area_id)

    def _start_obs_push(self, credentials: StreamCredentials) -> None:
        if self._obs_push_inflight:
            return
        self._obs_push_inflight = True
        self.obs_status_changed.emit("正在启动 OBS 推流…")
        self._run(
            lambda: self.obs.start_stream(credentials.addr, credentials.code),
            self._on_obs_started,
            self._on_obs_start_failed,
        )

    def retry_obs_push(self) -> None:
        if self.state.phase is not LivePhase.LIVE or self.state.credentials is None:
            return
        self._start_obs_push(self.state.credentials)

    def _on_obs_started(self, snapshot: object) -> None:
        self._obs_push_inflight = False
        if isinstance(snapshot, ObsStreamSettings):
            self._obs_snapshot = snapshot
        self.state.obs_managed = True
        self.state.phase = LivePhase.LIVE
        self.obs_status_changed.emit("OBS 推流中")
        self.phase_changed.emit(str(LivePhase.LIVE), "B站已开播 / OBS 推流中")
        if self._stop_after_obs_push:
            self._stop_after_obs_push = False
            self.stop_live()

    def _on_obs_start_failed(self, message: str) -> None:
        self._obs_push_inflight = False
        self.state.obs_managed = False
        self.obs_status_changed.emit("OBS 未接管推流")
        if self._stop_after_obs_push:
            self._stop_after_obs_push = False
            self.stop_live()
            return
        self.error.emit(f"B站已开播，但 OBS 推流失败：{message}")

    def stop_live(self) -> None:
        if not self.state.can_stop():
            return
        if self._obs_push_inflight:
            # Do not race a StopStream against an in-flight StartStream. The
            # stop is completed as soon as the OBS attempt resolves.
            self._stop_after_obs_push = True
            self.obs_status_changed.emit("正在启动 OBS，完成后将停止直播…")
            return
        self.state.stopping()
        self.phase_changed.emit(str(LivePhase.STOPPING), "正在关闭直播间…")
        self._run(self._do_stop_live, self._on_stopped, self._on_stop_failed, busy=True)

    def _do_stop_live(self) -> list[str]:
        account = self.account
        if account is None:
            raise BiliError("登录状态已失效，请重新登录。")
        warnings: list[str] = []
        self.live.stop_live(account.room_id, account.cookies.get("bili_jct", ""))
        if self.state.obs_managed:
            try:
                self.obs.stop_stream()
            except ObsError as exc:
                warnings.append(f"B站已下播，但 OBS 停止推流失败：{exc}")
        if self.settings.restore_obs_settings and self._obs_snapshot is not None:
            try:
                self.obs.restore_settings(self._obs_snapshot)
            except ObsError as exc:
                warnings.append(f"恢复 OBS 推流设置失败：{exc}")
        return warnings

    def _on_stopped(self, warnings: object) -> None:
        self.state.idle_after_stop()
        self._obs_snapshot = None
        self._obs_push_inflight = False
        self._stop_after_obs_push = False
        self._obs_prompt_active = False
        self.stream_ready.emit(None)
        self.obs_status_changed.emit("OBS 未推流")
        self.phase_changed.emit(str(LivePhase.IDLE), "直播已停止")
        self._update_rank_timer()
        if isinstance(warnings, list):
            for warning in warnings:
                self.warning.emit(str(warning))

    def _on_stop_failed(self, message: str) -> None:
        self.state.phase = LivePhase.LIVE
        self.phase_changed.emit(str(LivePhase.LIVE), "下播失败")
        self.error.emit(f"关闭 B 站直播间失败：{message}")

    def check_face_status(self) -> None:
        if self.account is None or self._face_inflight:
            return
        self._face_inflight = True

        def done(result: object) -> None:
            self._face_inflight = False
            self.face_verified.emit(bool(result))

        def failed(message: str) -> None:
            self._face_inflight = False
            self.face_verified.emit(False)

        self._run(
            lambda: self.live.check_face_identified(
                self.account.room_id,
                self.account.cookies.get("bili_jct", ""),
            ),
            done,
            failed,
        )

    def find_area(self, area_id: int):
        for group in self.areas:
            for option in group.options:
                if option.area_id == area_id:
                    return option
        return None

    # ---------------------------------------------------------------- OBS
    def test_obs_connection(self, host: str, port: int, password: str) -> None:
        def probe() -> ObsConnectionInfo:
            service = ObsService(host, port, password)
            try:
                return service.test_connection()
            finally:
                service.close()

        def done(result: object) -> None:
            if isinstance(result, ObsConnectionInfo):
                self.obs_test_result.emit(
                    True,
                    f"OBS {result.obs_version} / WebSocket {result.websocket_version}",
                )
            else:
                self.obs_test_result.emit(False, "OBS 返回了无法识别的版本信息。")

        self._run(probe, done, lambda message: self.obs_test_result.emit(False, message))

    def save_obs_settings(self, host: str, port: int, password: str) -> None:
        self.settings.obs_host = host.strip() or "127.0.0.1"
        self.settings.obs_port = int(port)
        self.settings_store.save()
        secrets = self.secrets_store.load()
        secrets.obs_password = password
        self.secrets_store.save(secrets)
        self._obs_password = password
        self.obs.close()
        self.obs = ObsService(self.settings.obs_host, self.settings.obs_port, password)
        self.settings_changed.emit()
        self.start_obs_listener()

    def set_auto_push(self, enabled: bool) -> None:
        self.settings.auto_push = bool(enabled)
        self.settings_store.save()
        self.settings_changed.emit()

    def set_stop_policy(self, value: str) -> None:
        from ..models import StopPolicy

        try:
            policy = StopPolicy(value)
        except ValueError:
            return
        self.settings.stop_policy = policy
        self.settings_store.save()
        self.settings_changed.emit()

    def set_restore_obs_settings(self, enabled: bool) -> None:
        self.settings.restore_obs_settings = bool(enabled)
        self.settings_store.save()
        self.settings_changed.emit()

    def start_obs_listener(self) -> None:
        if self.account is None:
            return
        self.stop_obs_listener()
        self.listener = ObsEventListener(
            self.settings.obs_host,
            self.settings.obs_port,
            self._obs_password,
            self,
        )
        self.listener.connection_changed.connect(self._on_obs_connection_changed)
        self.listener.stream_state_changed.connect(self._on_obs_stream_state)
        self.listener.current_scene_changed.connect(self.obs_current_scene_changed)
        self.listener.input_mute_changed.connect(self.obs_input_mute_changed)
        self.listener.start()

    def stop_obs_listener(self) -> None:
        self._stop_obs_health()
        self._obs_connected = False
        self._obs_streaming = False
        if self.listener is not None:
            self.listener.stop()
            self.listener.deleteLater()
            self.listener = None

    def _on_obs_connection_changed(self, connected: bool, message: str) -> None:
        self._obs_connected = connected
        self.obs_connection_changed.emit(connected, message)
        if connected:
            self._query_obs_stream_state()
            self.refresh_obs_controls()
        else:
            self._obs_streaming = False
            self._stop_obs_health()
            self.obs_health_changed.emit(None)
            self.obs_scene_state_changed.emit(ObsSceneState(current="", scenes=()))
            self.obs_inputs_changed.emit(())
            self.obs_status_changed.emit("OBS 未连接")

    def _query_obs_stream_state(self) -> None:
        self._run(
            self.obs.get_stream_status,
            self._on_obs_initial_status,
            lambda _message: None,
        )

    def _on_obs_initial_status(self, result: object) -> None:
        if not self._obs_connected or not isinstance(result, ObsStreamStatus):
            return
        self._obs_streaming = result.active
        if result.active:
            self._start_obs_health()
        else:
            self._stop_obs_health()

    def _start_obs_health(self) -> None:
        if not self._obs_connected or not self._obs_streaming:
            return
        if not self._obs_health_timer.isActive():
            self._obs_last_bytes = 0
            self._obs_last_time = 0.0
            self._obs_health_timer.start()
        self._poll_obs_health()

    def _stop_obs_health(self) -> None:
        was_active = self._obs_health_timer.isActive()
        self._obs_health_timer.stop()
        self._obs_health_inflight = False
        self._obs_last_bytes = 0
        self._obs_last_time = 0.0
        if was_active:
            self.obs_health_changed.emit(None)

    def _poll_obs_health(self) -> None:
        if not self._obs_connected or not self._obs_streaming or self._obs_health_inflight:
            return
        self._obs_health_inflight = True
        self._run(
            self.obs.get_health_snapshot,
            self._on_obs_health,
            self._on_obs_health_failed,
        )

    def _on_obs_health(self, result: object) -> None:
        self._obs_health_inflight = False
        if not self._obs_connected or not isinstance(result, tuple) or len(result) != 2:
            return
        status, stats = result
        if not isinstance(status, ObsStreamStatus) or not isinstance(stats, ObsStats):
            return
        if not status.active:
            self._obs_streaming = False
            self._stop_obs_health()
            return
        now = time.monotonic()
        health = compute_health(
            status,
            stats,
            previous_bytes=self._obs_last_bytes,
            previous_time=self._obs_last_time,
            now=now,
        )
        self._obs_last_bytes = status.output_bytes
        self._obs_last_time = now
        self.obs_health_changed.emit(health)

    def _on_obs_health_failed(self, message: str) -> None:
        self._obs_health_inflight = False
        self._obs_health_timer.stop()
        self.obs_health_changed.emit(None)
        self.obs_status_changed.emit(f"OBS 状态获取失败：{message}")

    def refresh_obs_controls(self) -> None:
        if not self._obs_connected or self._obs_control_inflight:
            return
        self._obs_control_inflight = True
        self.obs_control_status.emit("正在读取 OBS 场景与音源…")

        def done(result: object) -> None:
            self._obs_control_inflight = False
            if isinstance(result, tuple) and len(result) == 2:
                scenes, inputs = result
                if isinstance(scenes, ObsSceneState):
                    self.obs_scene_state_changed.emit(scenes)
                if isinstance(inputs, tuple):
                    self.obs_inputs_changed.emit(inputs)
            self.obs_control_status.emit("OBS 控制已同步")

        def failed(message: str) -> None:
            self._obs_control_inflight = False
            self.obs_control_status.emit("OBS 控制同步失败")
            self.warning.emit(f"读取 OBS 场景/音源失败：{message}")

        self._run(self.obs.get_control_snapshot, done, failed)

    def set_obs_scene(self, scene_name: str) -> None:
        if not self._obs_connected:
            self.error.emit("OBS 未连接，无法切换场景。")
            return
        self._run(
            lambda: self.obs.set_current_program_scene(scene_name),
            lambda _result: self.obs_current_scene_changed.emit(scene_name),
            lambda message: self.error.emit(f"OBS 场景切换失败：{message}"),
        )

    def toggle_obs_mute(self, input_name: str) -> None:
        if not self._obs_connected:
            self.error.emit("OBS 未连接，无法切换静音。")
            return
        self._run(
            lambda: self.obs.toggle_input_mute(input_name),
            lambda _result: self.refresh_obs_controls(),
            lambda message: self.error.emit(f"OBS 静音切换失败：{message}"),
        )

    def _on_obs_stream_state(self, active: bool, state: str) -> None:
        self._obs_streaming = active
        if active:
            self._start_obs_health()
            self.obs_status_changed.emit("OBS 推流中")
            return
        self._stop_obs_health()
        if not obs_state_is_stopped(state):
            return
        if not self.state.should_handle_obs_stop():
            return
        policy = self.settings.stop_policy
        if policy == "auto":
            self.warning.emit("检测到 OBS 已停止推流，正在关闭 B 站直播间…")
            self.stop_live()
        elif policy == "ask":
            if self._obs_prompt_active:
                return
            self._obs_prompt_active = True
            self.obs_stopped_while_live.emit()
        else:
            self.warning.emit("检测到 OBS 已停止推流；B 站直播间保持开启。")

    def obs_prompt_resolved(self) -> None:
        self._obs_prompt_active = False

    # -------------------------------------------------------------- close
    def shutdown(self) -> None:
        if self._shutting_down:
            return
        self._shutting_down = True
        self._rank_timer.stop()
        self._stop_obs_health()
        self.disconnect_danmaku()
        self.stop_obs_listener()
        with suppress(Exception):
            self.obs.close()
        with suppress(Exception):
            self.client.close()
        self.shutdown_ready.emit()
