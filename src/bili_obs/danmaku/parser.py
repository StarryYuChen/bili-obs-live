from __future__ import annotations

import time
from typing import Any

from .models import DanmakuKind, DanmakuMessage, OnlineRankEntry

GUARD_NAMES = {1: "总督", 2: "提督", 3: "舰长"}


def _as_int(value: object, default: int = 0) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _as_float(value: object, default: float = 0.0) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _text(value: object, limit: int = 500) -> str:
    text = str(value or "").replace("\x00", " ").strip()
    if len(text) > limit:
        text = text[:limit] + "…"
    return text


def _badge(info: list[Any]) -> tuple[str, int]:
    if len(info) < 4 or not isinstance(info[3], list):
        return "", 0
    badge = info[3]
    name = _text(badge[1], 30) if len(badge) > 1 else ""
    level = _as_int(badge[0]) if badge else 0
    return name, max(0, level)


def _user_name(info: list[Any]) -> str:
    if len(info) > 2 and isinstance(info[2], list) and len(info[2]) > 1:
        name = _text(info[2][1], 80)
        if name:
            return name
    try:
        extra = info[0][15]
        if isinstance(extra, dict):
            user = extra.get("user")
            if isinstance(user, dict):
                base = user.get("base")
                if isinstance(base, dict):
                    name = _text(base.get("name"), 80)
                    if name:
                        return name
    except (IndexError, TypeError):
        pass
    return "匿名用户"


def _danmu(command: dict[str, Any]) -> DanmakuMessage | None:
    info = command.get("info")
    if not isinstance(info, list) or len(info) < 2:
        return None
    text = _text(info[1])
    if not text:
        return None
    badge_name, badge_level = _badge(info)
    guard_level = 0
    if len(info) > 3 and isinstance(info[3], list) and len(info[3]) > 10:
        guard_level = _as_int(info[3][10])
    uid = 0
    if len(info) > 2 and isinstance(info[2], list) and info[2]:
        uid = _as_int(info[2][0])
    return DanmakuMessage(
        kind=DanmakuKind.DANMU,
        uname=_user_name(info),
        text=text,
        badge_name=badge_name,
        badge_level=badge_level,
        guard_level=max(0, guard_level),
        uid=uid,
        timestamp=time.time(),
    )


def _gift(command: dict[str, Any]) -> DanmakuMessage | None:
    data = command.get("data")
    if not isinstance(data, dict):
        return None
    uname = _text(data.get("uname"), 80) or "匿名用户"
    gift_name = _text(data.get("giftName") or data.get("gift_name"), 60) or "礼物"
    count = max(1, _as_int(data.get("num"), 1))
    coin_type = str(data.get("coin_type") or "").lower()
    total_coin = _as_float(data.get("total_coin"))
    is_paid = coin_type == "gold" or (not coin_type and total_coin > 0)
    return DanmakuMessage(
        kind=DanmakuKind.GIFT,
        uname=uname,
        gift_name=gift_name,
        gift_count=count,
        is_paid=is_paid,
        price=_as_float(data.get("price")),
        uid=_as_int(data.get("uid")),
        timestamp=time.time(),
    )


def _super_chat(command: dict[str, Any]) -> DanmakuMessage | None:
    data = command.get("data")
    if not isinstance(data, dict):
        return None
    user_info = data.get("user_info")
    uname = "匿名用户"
    if isinstance(user_info, dict):
        uname = _text(user_info.get("uname"), 80) or uname
    message = _text(data.get("message"))
    if not message:
        return None
    return DanmakuMessage(
        kind=DanmakuKind.SUPER_CHAT,
        uname=uname,
        text=message,
        gift_name="醒目留言",
        is_paid=True,
        price=_as_float(data.get("price")),
        uid=_as_int(data.get("uid")),
        timestamp=time.time(),
    )


def _guard(command: dict[str, Any]) -> DanmakuMessage | None:
    data = command.get("data")
    if not isinstance(data, dict):
        return None
    uname = _text(data.get("username") or data.get("uname"), 80) or "匿名用户"
    level = _as_int(data.get("guard_level"))
    guard_name = GUARD_NAMES.get(level, "大航海")
    count = max(1, _as_int(data.get("num"), 1))
    return DanmakuMessage(
        kind=DanmakuKind.GUARD,
        uname=uname,
        gift_name=guard_name,
        gift_count=count,
        is_paid=True,
        guard_level=level,
        uid=_as_int(data.get("uid")),
        timestamp=time.time(),
    )


def _interact(command: dict[str, Any]) -> DanmakuMessage | None:
    data = command.get("data")
    if not isinstance(data, dict):
        return None
    uname = _text(data.get("uname"), 80)
    uid = _as_int(data.get("uid"))
    if not uname:
        user_info = data.get("uinfo") or data.get("user_info")
        if isinstance(user_info, dict):
            base = user_info.get("base")
            if isinstance(base, dict):
                uname = _text(base.get("name"), 80)
            uid = _as_int(user_info.get("uid"), uid) or uid
    if not uname:
        uname = "匿名用户"

    medal = data.get("fans_medal") or data.get("medal_info") or data.get("medal")
    badge_name = ""
    badge_level = 0
    if isinstance(medal, dict):
        badge_name = _text(medal.get("medal_name") or medal.get("name"), 30)
        badge_level = _as_int(medal.get("medal_level") or medal.get("level"))

    action = {1: "进入直播间", 2: "关注了直播间", 3: "分享了直播间"}.get(
        _as_int(data.get("msg_type")), "进入直播间"
    )
    return DanmakuMessage(
        kind=DanmakuKind.INTERACT,
        uname=uname,
        text=action,
        badge_name=badge_name,
        badge_level=max(0, badge_level),
        uid=uid,
        timestamp=time.time(),
    )


def parse_online_rank_count(command: object) -> int | None:
    if not isinstance(command, dict) or command.get("cmd") != "ONLINE_RANK_COUNT":
        return None
    data = command.get("data")
    if not isinstance(data, dict):
        return None
    for key in ("count", "online_count", "onlineNum"):
        if key in data:
            value = _as_int(data.get(key), -1)
            return value if value >= 0 else None
    return None


def parse_online_rank_v2(command: object) -> tuple[OnlineRankEntry, ...] | None:
    if not isinstance(command, dict) or command.get("cmd") != "ONLINE_RANK_V2":
        return None
    data = command.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("list"), list):
        return None
    entries: list[OnlineRankEntry] = []
    for item in data["list"]:
        if not isinstance(item, dict):
            continue
        uname = _text(item.get("uname") or item.get("name"), 80)
        if not uname:
            continue
        rank = _as_int(item.get("rank"), len(entries) + 1)
        entries.append(
            OnlineRankEntry(
                rank=max(1, rank),
                uid=_as_int(item.get("uid")),
                uname=uname,
                score=max(0, _as_int(item.get("score"))),
                guard_level=max(0, _as_int(item.get("guard_level"))),
            )
        )
    entries.sort(key=lambda entry: entry.rank)
    return tuple(entries[:50])


def parse_message(command: object) -> DanmakuMessage | None:
    if not isinstance(command, dict):
        return None
    cmd = str(command.get("cmd") or "")
    try:
        if cmd.startswith("DANMU_MSG"):
            return _danmu(command)
        if cmd.startswith("SEND_GIFT"):
            return _gift(command)
        if cmd == "SUPER_CHAT_MESSAGE":
            return _super_chat(command)
        if cmd == "GUARD_BUY":
            return _guard(command)
        if cmd in ("INTERACT_WORD", "INTERACT_WORD_V2"):
            return _interact(command)
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    return None
