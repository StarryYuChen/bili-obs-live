from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class DanmakuKind(StrEnum):
    DANMU = "danmu"
    GIFT = "gift"
    SUPER_CHAT = "super_chat"
    GUARD = "guard"
    INTERACT = "interact"


@dataclass(frozen=True, slots=True)
class DanmakuMessage:
    kind: DanmakuKind
    uname: str
    text: str = ""
    badge_name: str = ""
    badge_level: int = 0
    gift_name: str = ""
    gift_count: int = 1
    is_paid: bool = False
    price: float = 0.0
    guard_level: int = 0
    uid: int = 0
    total_coin: float = 0.0
    timestamp: float = 0.0

    def __repr__(self) -> str:
        return (
            f"DanmakuMessage(kind={self.kind!r}, uname={self.uname!r}, "
            f"text_len={len(self.text)}, badge={self.badge_name!r}/{self.badge_level})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class DanmakuConfig:
    room_id: int
    uid: int = 0
    cookies: dict[str, str] = field(default_factory=dict, repr=False)

    def __repr__(self) -> str:
        return f"DanmakuConfig(room_id={self.room_id}, uid={self.uid}, cookies=***)"


@dataclass(frozen=True, slots=True)
class OnlineRankEntry:
    rank: int
    uid: int
    uname: str
    score: int
    guard_level: int = 0


@dataclass(frozen=True, slots=True)
class OnlineRankSnapshot:
    online_num: int
    entries: tuple[OnlineRankEntry, ...]


@dataclass(frozen=True, slots=True)
class DanmakuHost:
    host: str
    wss_port: int


@dataclass(frozen=True, slots=True, repr=False)
class DanmuInfo:
    token: str
    hosts: tuple[DanmakuHost, ...]

    def __repr__(self) -> str:
        return f"DanmuInfo(hosts={len(self.hosts)}, token=***)"
