from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import StrEnum


class StopPolicy(StrEnum):
    ASK = "ask"
    AUTO = "auto"
    IGNORE = "ignore"


class LivePhase(StrEnum):
    LOGGED_OUT = "logged_out"
    IDLE = "idle"
    STARTING = "starting"
    LIVE = "live"
    STOPPING = "stopping"


@dataclass(slots=True)
class AppSettings:
    last_title: str = ""
    last_area_id: int | None = None
    last_area_name: list[str] = field(default_factory=list)
    auto_push: bool = True
    obs_host: str = "127.0.0.1"
    obs_port: int = 4455
    stop_policy: StopPolicy = StopPolicy.ASK
    restore_obs_settings: bool = False
    auto_connect_danmaku: bool = True
    minimize_to_tray: bool = True
    overlay_show_entries: bool = False
    achievement_sound_enabled: bool = True
    achievement_overlay_enabled: bool = True
    achievement_overlay_port: int = 8765
    mic_llm_enabled: bool = False
    mic_llm_base_url: str = ""
    mic_llm_model: str = ""
    last_mic_device: str = ""
    last_obs_mic_source: str = ""
    mic_hotkey: str = "Ctrl+Shift+M"
    mic_hotkey_enabled: bool = True
    overlay_x: int | None = None
    overlay_y: int | None = None
    overlay_w: int = 520
    overlay_h: int = 380
    overlay_opacity: int = 78
    overlay_font_size: int = 14
    overlay_visible: bool = False
    overlay_locked: bool = False
    overlay_auto_show: bool = True
    overlay_hotkey_enabled: bool = True

    @classmethod
    def from_dict(cls, raw: object) -> AppSettings:
        if not isinstance(raw, dict):
            return cls()

        def text(key: str, default: str = "") -> str:
            value = raw.get(key, default)
            return value if isinstance(value, str) else default

        def flag(key: str, default: bool) -> bool:
            value = raw.get(key, default)
            return value if isinstance(value, bool) else default

        area_id = raw.get("last_area_id")
        if isinstance(area_id, bool) or not isinstance(area_id, int):
            area_id = None

        names = raw.get("last_area_name")
        if not isinstance(names, list) or not all(isinstance(item, str) for item in names):
            names = []
        else:
            names = names[:2]

        port = raw.get("obs_port", 4455)
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            port = 4455

        try:
            policy = StopPolicy(str(raw.get("stop_policy", StopPolicy.ASK)))
        except ValueError:
            policy = StopPolicy.ASK

        def optional_int(key: str) -> int | None:
            value = raw.get(key)
            if isinstance(value, bool) or not isinstance(value, int):
                return None
            return value

        def bounded_int(key: str, default: int, low: int, high: int) -> int:
            value = raw.get(key, default)
            if isinstance(value, bool) or not isinstance(value, int):
                return default
            return max(low, min(high, value))

        overlay_w = bounded_int("overlay_w", 520, 280, 2000)
        overlay_h = bounded_int("overlay_h", 380, 160, 1500)
        overlay_x = optional_int("overlay_x")
        overlay_y = optional_int("overlay_y")

        return cls(
            last_title=text("last_title"),
            last_area_id=area_id,
            last_area_name=names,
            auto_push=flag("auto_push", True),
            obs_host=text("obs_host", "127.0.0.1") or "127.0.0.1",
            obs_port=port,
            stop_policy=policy,
            restore_obs_settings=flag("restore_obs_settings", False),
            auto_connect_danmaku=flag("auto_connect_danmaku", True),
            minimize_to_tray=flag("minimize_to_tray", True),
            overlay_show_entries=flag("overlay_show_entries", False),
            achievement_sound_enabled=flag("achievement_sound_enabled", True),
            achievement_overlay_enabled=flag("achievement_overlay_enabled", True),
            achievement_overlay_port=bounded_int("achievement_overlay_port", 8765, 1024, 65535),
            mic_llm_enabled=flag("mic_llm_enabled", False),
            mic_llm_base_url=text("mic_llm_base_url"),
            mic_llm_model=text("mic_llm_model"),
            last_mic_device=text("last_mic_device"),
            last_obs_mic_source=text("last_obs_mic_source"),
            mic_hotkey=text("mic_hotkey", "Ctrl+Shift+M") or "Ctrl+Shift+M",
            mic_hotkey_enabled=flag("mic_hotkey_enabled", True),
            overlay_x=overlay_x,
            overlay_y=overlay_y,
            overlay_w=overlay_w,
            overlay_h=overlay_h,
            overlay_opacity=bounded_int("overlay_opacity", 78, 30, 100),
            overlay_font_size=bounded_int("overlay_font_size", 14, 10, 28),
            overlay_visible=flag("overlay_visible", False),
            overlay_locked=flag("overlay_locked", False),
            overlay_auto_show=flag("overlay_auto_show", True),
            overlay_hotkey_enabled=flag("overlay_hotkey_enabled", True),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "last_title": self.last_title,
            "last_area_id": self.last_area_id,
            "last_area_name": list(self.last_area_name),
            "auto_push": self.auto_push,
            "obs_host": self.obs_host,
            "obs_port": self.obs_port,
            "stop_policy": str(self.stop_policy),
            "restore_obs_settings": self.restore_obs_settings,
            "auto_connect_danmaku": self.auto_connect_danmaku,
            "minimize_to_tray": self.minimize_to_tray,
            "overlay_show_entries": self.overlay_show_entries,
            "achievement_sound_enabled": self.achievement_sound_enabled,
            "achievement_overlay_enabled": self.achievement_overlay_enabled,
            "achievement_overlay_port": self.achievement_overlay_port,
            "mic_llm_enabled": self.mic_llm_enabled,
            "mic_llm_base_url": self.mic_llm_base_url,
            "mic_llm_model": self.mic_llm_model,
            "last_mic_device": self.last_mic_device,
            "last_obs_mic_source": self.last_obs_mic_source,
            "mic_hotkey": self.mic_hotkey,
            "mic_hotkey_enabled": self.mic_hotkey_enabled,
            "overlay_x": self.overlay_x,
            "overlay_y": self.overlay_y,
            "overlay_w": self.overlay_w,
            "overlay_h": self.overlay_h,
            "overlay_opacity": self.overlay_opacity,
            "overlay_font_size": self.overlay_font_size,
            "overlay_visible": self.overlay_visible,
            "overlay_locked": self.overlay_locked,
            "overlay_auto_show": self.overlay_auto_show,
            "overlay_hotkey_enabled": self.overlay_hotkey_enabled,
        }


@dataclass(slots=True, repr=False)
class Account:
    uid: str
    uname: str
    room_id: str
    cookies: dict[str, str] = field(repr=False)
    face: str = ""
    saved_at: float = field(default_factory=time.time)

    def __repr__(self) -> str:
        return f"Account(uid={self.uid!r}, uname={self.uname!r}, room_id={self.room_id!r})"

    def public_dict(self) -> dict[str, str]:
        return {"uid": self.uid, "uname": self.uname, "room_id": self.room_id, "face": self.face}


@dataclass(slots=True, frozen=True)
class AreaOption:
    parent: str
    name: str
    area_id: int

    @property
    def display_name(self) -> str:
        return f"{self.parent} / {self.name}"


@dataclass(slots=True, frozen=True)
class AreaGroup:
    name: str
    options: tuple[AreaOption, ...]


@dataclass(slots=True, frozen=True)
class StreamCredentials:
    addr: str
    code: str
    live_key: str = ""

    def __repr__(self) -> str:
        return "StreamCredentials(addr=***, code=***)"


@dataclass(slots=True, frozen=True)
class FaceChallenge:
    code: int
    payload: str
    message: str
    poll_supported: bool


@dataclass(slots=True, frozen=True)
class StartLiveResult:
    code: int
    message: str
    credentials: StreamCredentials | None = None
    face: FaceChallenge | None = None
    risk_voucher: str = ""


@dataclass(slots=True, frozen=True)
class QRLogin:
    url: str
    key: str

    def __repr__(self) -> str:
        return "QRLogin(url=..., key=***)"


@dataclass(slots=True, frozen=True)
class QRPollResult:
    code: int
    message: str
    account: Account | None = None


@dataclass(slots=True, frozen=True)
class ObsConnectionInfo:
    obs_version: str
    websocket_version: str


@dataclass(slots=True, frozen=True)
class ObsStreamSettings:
    service_type: str
    settings: dict[str, object]

    def __repr__(self) -> str:
        return f"ObsStreamSettings(service_type={self.service_type!r}, settings=***)"


@dataclass(slots=True, frozen=True)
class ObsStreamStatus:
    active: bool
    reconnecting: bool = False
    output_bytes: int = 0
    output_duration_ms: int = 0
    output_skipped_frames: int = 0
    output_total_frames: int = 0


@dataclass(slots=True, frozen=True)
class ObsStats:
    active_fps: float = 0.0
    cpu_usage: float = 0.0
    output_skipped_frames: int = 0
    output_total_frames: int = 0


@dataclass(slots=True, frozen=True)
class ObsHealth:
    bitrate_kbps: float
    fps: float
    dropped_frames: int
    drop_rate: float
    duration_seconds: int


@dataclass(slots=True, frozen=True)
class ObsSceneState:
    current: str
    scenes: tuple[str, ...]


@dataclass(slots=True, frozen=True)
class ObsInputState:
    name: str
    kind: str
    muted: bool


@dataclass(slots=True, frozen=True)
class StartOutcome:
    result: StartLiveResult
    warning: str = ""
