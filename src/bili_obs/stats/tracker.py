from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field

from ..danmaku.models import DanmakuKind, DanmakuMessage
from .store import SessionSnapshot


@dataclass(slots=True)
class LiveSessionTracker:
    started_at: float = field(default_factory=time.time)
    title: str = ""
    area_name: str = ""
    peak_online: int = 0
    danmaku_count: int = 0
    active_uids: set[int] = field(default_factory=set)
    phrases: Counter[str] = field(default_factory=Counter)
    gift_count: int = 0
    gift_value: float = 0.0
    sc_count: int = 0
    sc_value: float = 0.0
    self_danmaku_count: int = 0
    haha_count: int = 0
    last_message_at: float = 0.0
    question_times: list[float] = field(default_factory=list)
    obs_bitrates: list[float] = field(default_factory=list)
    obs_fps: list[float] = field(default_factory=list)
    obs_dropped_frames: int = 0
    obs_peak_drop_rate: float = 0.0

    def on_message(self, message: DanmakuMessage) -> None:
        now = time.time()
        if message.kind is DanmakuKind.DANMU:
            self.danmaku_count += 1
            self.last_message_at = now
            text = message.text.strip()
            if text:
                self.phrases[text[:80]] += 1
            if "哈哈" in text or "草" in text:
                self.haha_count += text.count("哈哈") + text.count("草")
            if "?" in text or "？" in text:
                self.question_times.extend([now] * (text.count("?") + text.count("？")))
                self.question_times = [value for value in self.question_times if now - value <= 5]
        elif message.kind is DanmakuKind.INTERACT:
            self.last_message_at = now
        elif message.kind is DanmakuKind.GIFT:
            self.gift_count += message.gift_count
            self.gift_value += max(
                0.0,
                message.total_coin
                if message.total_coin > 0
                else message.price * message.gift_count,
            )
        elif message.kind is DanmakuKind.SUPER_CHAT:
            self.sc_count += 1
            self.sc_value += max(0.0, message.price)
        if message.uid > 0:
            self.active_uids.add(message.uid)

    def on_viewer_count(self, count: int) -> None:
        self.peak_online = max(self.peak_online, max(0, int(count)))

    def on_self_danmaku(self) -> None:
        self.self_danmaku_count += 1

    def on_health(self, bitrate_kbps: float, fps: float, dropped: int, drop_rate: float) -> None:
        if bitrate_kbps > 0:
            self.obs_bitrates.append(float(bitrate_kbps))
        if fps > 0:
            self.obs_fps.append(float(fps))
        self.obs_dropped_frames = max(self.obs_dropped_frames, max(0, int(dropped)))
        self.obs_peak_drop_rate = max(self.obs_peak_drop_rate, max(0.0, float(drop_rate)))

    def question_burst(self, *, threshold: int = 8, window: float = 5.0) -> bool:
        now = time.time()
        recent = [value for value in self.question_times if now - value <= window]
        return len(recent) >= threshold

    def snapshot(self, ended_at: float | None = None) -> SessionSnapshot:
        avg_bitrate = sum(self.obs_bitrates) / len(self.obs_bitrates) if self.obs_bitrates else 0.0
        avg_fps = sum(self.obs_fps) / len(self.obs_fps) if self.obs_fps else 0.0
        return SessionSnapshot(
            started_at=self.started_at,
            ended_at=ended_at or time.time(),
            title=self.title,
            area_name=self.area_name,
            peak_online=self.peak_online,
            danmaku_count=self.danmaku_count,
            active_uid_count=len(self.active_uids),
            top_phrases=dict(self.phrases),
            gift_count=self.gift_count,
            gift_value=self.gift_value,
            sc_count=self.sc_count,
            sc_value=self.sc_value,
            obs_avg_bitrate=avg_bitrate,
            obs_avg_fps=avg_fps,
            obs_dropped_frames=self.obs_dropped_frames,
            obs_peak_drop_rate=self.obs_peak_drop_rate,
        )
