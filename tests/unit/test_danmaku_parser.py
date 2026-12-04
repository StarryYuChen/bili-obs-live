from __future__ import annotations

import base64

from bili_obs.danmaku.models import DanmakuKind
from bili_obs.danmaku.parser import (
    parse_message,
    parse_online_rank_count,
    parse_online_rank_v2,
)


def danmu_command(text: str = "晚上好") -> dict:
    info = [
        [
            0,
            1,
            25,
            16777215,
            1700000000000,
            -1,
            0,
            "0",
            0,
            0,
            0,
            "",
            0,
            "{}",
            "{}",
            {"user": {"base": {"name": "小明"}}},
        ],
        text,
        [42, "小明", 0, 0, 0, 10000, 1, ""],
        [12, "粉丝团", "主播", 1, 123, "", 0, 0, 0, 0, 3, 1, 99],
    ]
    return {"cmd": "DANMU_MSG", "info": info}


def test_parse_danmu_with_badge() -> None:
    message = parse_message(danmu_command())
    assert message is not None
    assert message.kind is DanmakuKind.DANMU
    assert message.uname == "小明"
    assert message.text == "晚上好"
    assert message.badge_name == "粉丝团"
    assert message.badge_level == 12
    assert message.guard_level == 3


def test_parse_free_and_paid_gift() -> None:
    free = parse_message(
        {
            "cmd": "SEND_GIFT",
            "data": {
                "uname": "小红",
                "giftName": "辣条",
                "num": 5,
                "coin_type": "silver",
            },
        }
    )
    paid = parse_message(
        {
            "cmd": "SEND_GIFT",
            "data": {
                "uname": "老板",
                "giftName": "小心心",
                "num": 10,
                "coin_type": "gold",
                "price": 100,
            },
        }
    )
    assert free is not None and free.kind is DanmakuKind.GIFT
    assert free.is_paid is False
    assert free.gift_count == 5
    assert paid is not None and paid.is_paid is True
    assert paid.gift_name == "小心心"


def test_parse_super_chat() -> None:
    message = parse_message(
        {
            "cmd": "SUPER_CHAT_MESSAGE",
            "data": {
                "message": "点歌",
                "price": 30,
                "user_info": {"uname": "金主"},
            },
        }
    )
    assert message is not None
    assert message.kind is DanmakuKind.SUPER_CHAT
    assert message.uname == "金主"
    assert message.price == 30.0
    assert message.text == "点歌"


def test_parse_guard() -> None:
    message = parse_message(
        {
            "cmd": "GUARD_BUY",
            "data": {"username": "舰长A", "guard_level": 3, "num": 1},
        }
    )
    assert message is not None
    assert message.kind is DanmakuKind.GUARD
    assert message.gift_name == "舰长"
    assert message.guard_level == 3
    assert message.is_paid is True


def test_parse_interact_word_with_badge() -> None:
    message = parse_message(
        {
            "cmd": "INTERACT_WORD",
            "data": {
                "uname": "新观众",
                "uid": 123,
                "msg_type": 1,
                "fans_medal": {"medal_name": "新粉", "medal_level": 3},
            },
        }
    )
    assert message is not None
    assert message.kind is DanmakuKind.INTERACT
    assert message.uname == "新观众"
    assert message.text == "进入直播间"
    assert message.uid == 123
    assert message.badge_name == "新粉"
    assert message.badge_level == 3


def test_parse_online_count_and_rank_snapshot() -> None:
    assert parse_online_rank_count({"cmd": "ONLINE_RANK_COUNT", "data": {"count": 4321}}) == 4321
    assert parse_online_rank_count({"cmd": "ONLINE_RANK_COUNT", "data": {"onlineNum": 12}}) == 12
    entries = parse_online_rank_v2(
        {
            "cmd": "ONLINE_RANK_V2",
            "data": {
                "list": [
                    {"rank": 2, "uid": 2, "uname": "B", "score": "20", "guard_level": 3},
                    {"rank": 1, "uid": 1, "uname": "A", "score": 100},
                ]
            },
        }
    )
    assert entries is not None
    assert [entry.uname for entry in entries] == ["A", "B"]
    assert entries[0].score == 100
    assert entries[1].guard_level == 3


def varint(value: int) -> bytes:
    out = bytearray()
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def field_bytes(number: int, value: bytes) -> bytes:
    return varint(number << 3 | 2) + varint(len(value)) + value


def field_int(number: int, value: int) -> bytes:
    return varint(number << 3) + varint(value)


def test_parse_interact_word_v2_protobuf() -> None:
    medal = field_int(2, 3) + field_bytes(3, "新粉".encode())
    user = field_int(1, 123) + field_bytes(2, field_bytes(1, "新观众".encode()))
    pb = field_int(1, 123) + field_bytes(2, "新观众".encode()) + field_int(5, 1)
    pb += field_bytes(9, medal) + field_bytes(22, user)
    message = parse_message(
        {"cmd": "INTERACT_WORD_V2", "data": {"pb": base64.b64encode(pb).decode()}}
    )
    assert message is not None
    assert message.kind is DanmakuKind.INTERACT
    assert message.uname == "新观众"
    assert message.uid == 123
    assert message.badge_name == "新粉"
    assert message.badge_level == 3
    assert message.text == "进入直播间"


def test_parse_send_gift_v2_protobuf_marks_gold_paid() -> None:
    gift = (
        field_int(1, 1)
        + field_bytes(2, "礼物".encode())
        + field_int(3, 2)
        + field_int(5, 100)
        + field_int(6, 200)
        + field_bytes(8, b"gold")
    )
    pb = field_int(1, 456) + field_bytes(2, "老板".encode()) + field_bytes(10, gift)
    message = parse_message({"cmd": "SEND_GIFT_V2", "data": {"pb": base64.b64encode(pb).decode()}})
    assert message is not None
    assert message.kind is DanmakuKind.GIFT
    assert message.uname == "老板"
    assert message.gift_name == "礼物"
    assert message.gift_count == 2
    assert message.is_paid is True
    assert message.total_coin == 200


def test_send_gift_price_without_coin_type_is_paid() -> None:
    message = parse_message(
        {"cmd": "SEND_GIFT", "data": {"uname": "老板", "giftName": "礼物", "num": 2, "price": 100}}
    )
    assert message is not None
    assert message.is_paid is True


def test_ignore_pk_and_unknown_events() -> None:
    assert parse_message({"cmd": "PK_BATTLE_START_NEW", "data": {}}) is None
    assert parse_message({"cmd": "SEND_GIFT"}) is None
    assert parse_message("not a dict") is None
    assert parse_online_rank_count({"cmd": "ONLINE_RANK_COUNT"}) is None
    assert parse_online_rank_v2({"cmd": "ONLINE_RANK_V2", "data": {}}) is None
