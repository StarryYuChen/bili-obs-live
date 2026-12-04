from __future__ import annotations

import base64
import json
import time
from typing import Any

from .models import DanmakuKind, DanmakuMessage, OnlineRankEntry
from .protobuf import first_int, first_text, parse_fields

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


def _decode_pb(data: object) -> dict[int, list[Any]] | None:
    if not isinstance(data, str) or not data:
        return None
    try:
        return parse_fields(base64.b64decode(data))
    except (ValueError, TypeError):
        return None


def _uinfo_name(value: object) -> tuple[str, int]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return "", 0
    if not isinstance(value, dict):
        return "", 0
    base = value.get("base")
    if isinstance(base, dict):
        return _text(base.get("name") or base.get("uname"), 80), _as_int(value.get("uid"))
    return _text(value.get("name") or value.get("uname"), 80), _as_int(value.get("uid"))


def _gift_text(data: dict[str, Any], *keys: str, limit: int = 60) -> str:
    for key in keys:
        value = data.get(key)
        if value:
            return _text(value, limit)
    return ""


def _gift_pb(data: dict[str, Any]) -> DanmakuMessage | None:
    pb = _decode_pb(data.get("pb"))
    if pb is None:
        return None
    gift = parse_fields(pb[10][0].value) if 10 in pb and isinstance(pb[10][0].value, bytes) else {}
    sender = (
        parse_fields(pb[15][0].value) if 15 in pb and isinstance(pb[15][0].value, bytes) else {}
    )
    sender_name = ""
    if 2 in sender and isinstance(sender[2][0].value, bytes):
        sender_name = first_text(parse_fields(sender[2][0].value), 1)
    uname = first_text(pb, 2) or sender_name or "匿名用户"
    uid = first_int(pb, 1)
    gift_name = first_text(gift, 2) or "礼物"
    count = max(1, first_int(gift, 3, 1))
    price = first_int(gift, 5)
    total_coin = first_int(gift, 6)
    coin_type = first_text(gift, 8).lower()
    is_paid = coin_type == "gold" or (not coin_type and (total_coin > 0 or price > 0))
    return DanmakuMessage(
        kind=DanmakuKind.GIFT,
        uname=uname,
        gift_name=gift_name,
        gift_count=count,
        is_paid=is_paid,
        price=float(price),
        uid=uid,
        total_coin=float(total_coin or price * count),
        timestamp=time.time(),
    )


def _gift(command: dict[str, Any]) -> DanmakuMessage | None:
    data = command.get("data")
    if not isinstance(data, dict):
        return None
    if "pb" in data:
        parsed = _gift_pb(data)
        if parsed is not None:
            return parsed
    uname = _text(data.get("uname"), 80) or "匿名用户"
    gift_name = _gift_text(data, "giftName", "gift_name") or "礼物"
    count = max(1, _as_int(data.get("num"), 1))
    coin_type = str(data.get("coin_type") or "").lower()
    total_coin = _as_float(data.get("total_coin"))
    price = _as_float(data.get("price"))
    is_paid = coin_type == "gold" or (not coin_type and (total_coin > 0 or price > 0))
    return DanmakuMessage(
        kind=DanmakuKind.GIFT,
        uname=uname,
        gift_name=gift_name,
        gift_count=count,
        is_paid=is_paid,
        price=price,
        uid=_as_int(data.get("uid")),
        total_coin=total_coin or price * count,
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
        name, info_uid = _uinfo_name(user_info)
        uname = name
        uid = info_uid or uid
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


def _interact_v2(data: dict[str, Any]) -> DanmakuMessage | None:
    pb = _decode_pb(data.get("pb"))
    if pb is None:
        return None
    uname = first_text(pb, 2)
    uid = first_int(pb, 1)
    msg_type = first_int(pb, 5, 1)
    badge_name = ""
    badge_level = 0
    if 9 in pb and isinstance(pb[9][0].value, bytes):
        medal = parse_fields(pb[9][0].value)
        badge_name = first_text(medal, 3)[:30]
        badge_level = first_int(medal, 2)
    if not uname and 22 in pb and isinstance(pb[22][0].value, bytes):
        user = parse_fields(pb[22][0].value)
        uid = first_int(user, 1, uid) or uid
        if 2 in user and isinstance(user[2][0].value, bytes):
            base = parse_fields(user[2][0].value)
            uname = first_text(base, 1)
    if not uname:
        uname = "匿名用户"
    action = {1: "进入直播间", 2: "关注了直播间", 3: "分享了直播间"}.get(msg_type, "进入直播间")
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
        if cmd == "INTERACT_WORD":
            return _interact(command)
        if cmd == "INTERACT_WORD_V2":
            data = command.get("data")
            return _interact_v2(data) if isinstance(data, dict) else None
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    return None
