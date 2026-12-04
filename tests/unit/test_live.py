from __future__ import annotations

from urllib.parse import parse_qs

import httpx
import pytest

from bili_obs.bilibili.client import BiliClient
from bili_obs.bilibili.live import LiveService
from bili_obs.errors import BiliAPIError

IMG_KEY = "0123456789abcdef" * 4
SUB_KEY = "fedcba9876543210" * 4


def make_service(handler) -> LiveService:
    return LiveService(BiliClient(transport=httpx.MockTransport(handler)))


def base_handler(start_payload: dict, status: int = 200):
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/x/report/click/now"):
            return httpx.Response(200, json={"code": 0, "data": {"now": 1700000000}})
        if path.endswith("/getHomePageLiveVersion"):
            return httpx.Response(
                200,
                json={"code": 0, "data": {"curr_version": "8.17.1.11402", "build": 11402}},
            )
        if path.endswith("/startLive"):
            return httpx.Response(status, json=start_payload)
        raise AssertionError(path)

    return handler


def test_start_live_parses_rtmp_and_signs_request() -> None:
    seen: dict[str, list[str]] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/startLive"):
            seen.update(parse_qs(request.content.decode("utf-8")))
        return base_handler(
            {
                "code": 0,
                "data": {
                    "rtmp": {"addr": "rtmp://live.example/live-bvc/", "code": "?key=secret"},
                    "protocols": [],
                },
            }
        )(request)

    service = make_service(handler)
    result = service.start_live(room_id=123, area_id=235, csrf="csrf-token", uid="42")
    assert result.code == 0
    assert result.credentials is not None
    assert result.credentials.addr == "rtmp://live.example/live-bvc/"
    assert result.credentials.code == "?key=secret"
    assert seen["room_id"] == ["123"]
    assert seen["area_v2"] == ["235"]
    assert seen["platform"] == ["pc_link"]
    assert "sign" in seen


def test_start_live_returns_face_challenge_60024() -> None:
    service = make_service(
        base_handler(
            {"code": 60024, "message": "需要人脸", "data": {"qr": "https://face.example/qr"}}
        )
    )
    result = service.start_live(room_id=123, area_id=235, csrf="csrf", uid="42")
    assert result.code == 60024
    assert result.face is not None
    assert result.face.payload == "https://face.example/qr"
    assert result.face.poll_supported is True


def test_start_live_60043_falls_back_to_official_page() -> None:
    service = make_service(base_handler({"code": 60043, "message": "需要核验", "data": {}}))
    result = service.start_live(room_id=123, area_id=235, csrf="csrf", uid="42")
    assert result.code == 60043
    assert result.face is not None
    assert "mid=42" in result.face.payload
    assert result.face.poll_supported is False


def test_start_live_maps_60037() -> None:
    service = make_service(base_handler({"code": 60037, "message": "限制"}))
    try:
        service.start_live(room_id=123, area_id=235, csrf="csrf", uid="42")
    except Exception as exc:
        assert "60037" in str(exc)
    else:
        raise AssertionError("expected error")


def test_get_areas_parses_groups() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/Area/getList"):
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": [
                        {
                            "name": "虚拟",
                            "list": [
                                {"id": 1, "name": "虚拟主播"},
                                {"id": 2, "name": "虚拟日常"},
                            ],
                        }
                    ],
                },
            )
        raise AssertionError(request.url.path)

    groups = make_service(handler).get_areas()
    assert len(groups) == 1
    assert groups[0].name == "虚拟"
    assert [item.area_id for item in groups[0].options] == [1, 2]


def test_room_live_and_stop_requests() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path.endswith("/get_info"):
            return httpx.Response(200, json={"code": 0, "data": {"live_status": 1}})
        if request.url.path.endswith("/stopLive"):
            return httpx.Response(200, json={"code": 0, "data": {"change": 1}})
        raise AssertionError(request.url.path)

    service = make_service(handler)
    assert service.is_room_live(100) is True
    service.stop_live(100, "csrf")
    assert any(path.endswith("/stopLive") for path in calls)


def wbi_nav() -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "code": 0,
            "data": {
                "wbi_img": {
                    "img_url": f"https://i0.hdslb.com/bfs/wbi/{IMG_KEY}.png",
                    "sub_url": f"https://i0.hdslb.com/bfs/wbi/{SUB_KEY}.png",
                }
            },
        },
    )


def test_send_danmaku_signs_and_posts_form() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/x/web-interface/nav"):
            return wbi_nav()
        if request.url.path.endswith("/msg/send"):
            seen["params"] = dict(request.url.params)
            seen["form"] = parse_qs(request.content.decode())
            return httpx.Response(200, json={"code": 0, "message": "0"})
        raise AssertionError(request.url.path)

    service = make_service(handler)
    service.send_danmaku(100, "晚上好", "csrf-token")
    params = seen["params"]
    form = seen["form"]
    assert isinstance(params, dict) and "w_rid" in params and "wts" in params
    assert isinstance(form, dict)
    assert form["msg"] == ["晚上好"]
    assert form["roomid"] == ["100"]
    assert form["csrf"] == ["csrf-token"]
    assert form["csrf_token"] == ["csrf-token"]


def test_send_danmaku_maps_frequency_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/x/web-interface/nav"):
            return wbi_nav()
        return httpx.Response(200, json={"code": 10030, "message": "发送太快"})

    with pytest.raises(BiliAPIError) as exc:
        make_service(handler).send_danmaku(100, "测试", "csrf")
    assert "过快" in str(exc.value)


def test_get_online_gold_rank_retries_with_room_anchor() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/get_info"):
            calls.append("info")
            return httpx.Response(200, json={"code": 0, "data": {"uid": 99}})
        if request.url.path.endswith("/getOnlineGoldRank"):
            ruid = request.url.params.get("ruid")
            calls.append(f"rank:{ruid}")
            if ruid != "99":
                return httpx.Response(200, json={"code": -400, "message": "bad ruid"})
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "onlineNum": 1,
                        "OnlineRankItem": [{"userRank": 1, "uid": 7, "name": "观众", "score": 10}],
                    },
                },
            )
        raise AssertionError(request.url.path)

    snapshot = make_service(handler).get_online_gold_rank(100, 42)
    assert len(snapshot.entries) == 1
    assert calls == ["rank:42", "info", "rank:99"]


def test_get_online_gold_rank_parses_text_entries() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/getOnlineGoldRank"):
            seen.update(dict(request.url.params))
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "onlineNum": 321,
                        "OnlineRankItem": [
                            {"userRank": 1, "uid": 7, "name": "榜一", "score": 999},
                            {"userRank": 2, "uid": 8, "name": "榜二", "score": "12"},
                            {"userRank": 3, "uid": 9, "name": "", "score": 1},
                        ],
                    },
                },
            )
        raise AssertionError(request.url.path)

    snapshot = make_service(handler).get_online_gold_rank(100, 42)
    assert snapshot.online_num == 321
    assert [entry.uname for entry in snapshot.entries] == ["榜一", "榜二"]
    assert snapshot.entries[1].score == 12
    assert seen["roomId"] == "100"
    assert seen["ruid"] == "42"
    assert seen["pageSize"] == "50"
