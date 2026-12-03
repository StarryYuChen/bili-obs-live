from __future__ import annotations

from urllib.parse import parse_qs

import httpx

from bili_obs.bilibili.client import BiliClient
from bili_obs.bilibili.live import LiveService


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
