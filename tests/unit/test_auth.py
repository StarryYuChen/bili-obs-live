from __future__ import annotations

import httpx

from bili_obs.bilibili.auth import AuthService
from bili_obs.bilibili.client import BiliClient
from bili_obs.security.secrets_store import SecretsStore


def make_client(handler) -> BiliClient:
    return BiliClient(transport=httpx.MockTransport(handler))


def login_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path.endswith("/qrcode/generate"):
        return httpx.Response(
            200,
            json={"code": 0, "data": {"url": "https://example.invalid/qr", "qrcode_key": "qr-key"}},
        )
    if path.endswith("/qrcode/poll"):
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": {"code": 0, "message": "", "url": "https://example.invalid/done"},
            },
            headers=[
                ("set-cookie", "SESSDATA=secret-sessdata; Domain=.bilibili.com; Path=/"),
                ("set-cookie", "bili_jct=secret-csrf; Domain=.bilibili.com; Path=/"),
                ("set-cookie", "DedeUserID=42; Domain=.bilibili.com; Path=/"),
            ],
        )
    if path.endswith("/finger/spi"):
        return httpx.Response(
            200, json={"code": 0, "data": {"b_3": "buvid3-value", "b_4": "buvid4"}}
        )
    if path.endswith("/x/web-interface/nav"):
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "isLogin": True,
                    "mid": 42,
                    "uname": "tester",
                    "face": "https://example.invalid/face.jpg",
                    "live_room": {"roomid": 100},
                },
            },
        )
    if path.endswith("/room_id_by_uid"):
        return httpx.Response(200, json={"code": 0, "data": {"room_id": 100}})
    raise AssertionError(f"unexpected path: {path}")


def test_qr_login_saves_cookies_and_buvid3(tmp_path) -> None:
    client = make_client(login_handler)
    store = SecretsStore(tmp_path / "secrets.json")
    auth = AuthService(client, store)

    qr = auth.generate_qr()
    assert qr.key == "qr-key"
    result = auth.poll_qr("qr-key")
    assert result.code == 0
    assert result.account is not None
    assert result.account.uid == "42"
    assert result.account.room_id == "100"
    assert result.account.cookies["buvid3"] == "buvid3-value"
    assert store.load().account is not None


def test_restore_session_validates_saved_cookie(tmp_path) -> None:
    client = make_client(login_handler)
    store = SecretsStore(tmp_path / "secrets.json")
    auth = AuthService(client, store)
    auth.poll_qr("qr-key")

    restored, message = auth.restore_session()
    assert message == ""
    assert restored is not None
    assert restored.uid == "42"


def test_qr_poll_returns_scanned_state(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"code": 0, "data": {"code": 86090, "message": "待确认"}},
        )

    auth = AuthService(make_client(handler), SecretsStore(tmp_path / "secrets.json"))
    result = auth.poll_qr("key")
    assert result.code == 86090
    assert "确认" in result.message
