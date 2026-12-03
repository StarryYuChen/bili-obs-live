from __future__ import annotations

import time
from dataclasses import dataclass, field

from ..models import LivePhase, StreamCredentials


@dataclass(slots=True)
class SessionState:
    phase: LivePhase = LivePhase.LOGGED_OUT
    bili_live: bool = False
    obs_managed: bool = False
    credentials: StreamCredentials | None = None
    _ignore_obs_stop_until: float = 0.0
    _last_obs_stop_handled: float = 0.0
    _stop_requested: bool = False
    _start_warning: str = field(default="", repr=False)

    def logged_in(self) -> None:
        self.phase = LivePhase.IDLE
        self.bili_live = False
        self.obs_managed = False
        self.credentials = None

    def logged_out(self) -> None:
        self.phase = LivePhase.LOGGED_OUT
        self.bili_live = False
        self.obs_managed = False
        self.credentials = None

    def starting(self) -> None:
        self.phase = LivePhase.STARTING
        self._stop_requested = False

    def live(self, credentials: StreamCredentials, obs_managed: bool = False) -> None:
        self.phase = LivePhase.LIVE
        self.bili_live = True
        self.obs_managed = obs_managed
        self.credentials = credentials

    def stopping(self) -> None:
        self.phase = LivePhase.STOPPING
        self._stop_requested = True
        self.suppress_obs_stop(15.0)

    def idle_after_stop(self) -> None:
        self.phase = LivePhase.IDLE
        self.bili_live = False
        self.obs_managed = False
        self.credentials = None
        self._stop_requested = False

    def start_failed(self) -> None:
        self.phase = LivePhase.IDLE
        self.bili_live = False
        self.obs_managed = False
        self.credentials = None

    def can_start(self) -> bool:
        return self.phase in (LivePhase.IDLE, LivePhase.LOGGED_OUT)

    def can_stop(self) -> bool:
        return self.phase is LivePhase.LIVE and self.bili_live

    def suppress_obs_stop(self, seconds: float = 12.0) -> None:
        self._ignore_obs_stop_until = time.monotonic() + max(0.0, seconds)

    def should_handle_obs_stop(self, now: float | None = None) -> bool:
        current = time.monotonic() if now is None else now
        if not self.bili_live or self.phase is not LivePhase.LIVE:
            return False
        if current < self._ignore_obs_stop_until:
            return False
        if current - self._last_obs_stop_handled < 2.0:
            return False
        self._last_obs_stop_handled = current
        return True
