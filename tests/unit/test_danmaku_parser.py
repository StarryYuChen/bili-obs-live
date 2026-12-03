from __future__ import annotations

from bili_obs.danmaku.models import DanmakuKind
from bili_obs.danmaku.parser import parse_message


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


def test_ignore_pk_and_unknown_events() -> None:
    assert parse_message({"cmd": "PK_BATTLE_START_NEW", "data": {}}) is None
    assert parse_message({"cmd": "SEND_GIFT"}) is None
    assert parse_message("not a dict") is None
