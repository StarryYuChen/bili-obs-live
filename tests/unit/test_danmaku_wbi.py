from __future__ import annotations

import httpx

from bili_obs.bilibili.client import BiliClient
from bili_obs.danmaku.api import fetch_danmu_info
from bili_obs.danmaku.errors import DanmakuAuthError
from bili_obs.danmaku.wbi import WbiKeys, WbiSigner, mixin_key, sign_params

IMG_KEY = "0123456789abcdef" * 4
SUB_KEY = "fedcba9876543210" * 4


def test_mixin_key_and_signature_vector() -> None:
    assert mixin_key(IMG_KEY, SUB_KEY) == "ef225870f2afa3d3bb5119a3dce7c69d"
    signed = sign_params(
        {"id": 1017, "type": 0, "web_location": "444.8"},
        WbiKeys(IMG_KEY, SUB_KEY),
        timestamp=1700000000,
    )
    assert signed["wts"] == "1700000000"
    assert signed["w_rid"] == "75dcb42848bb20b9b1c7cd28ed24d892"


def test_wbi_signer_caches_keys() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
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

    client = BiliClient(transport=httpx.MockTransport(handler))
    signer = WbiSigner(client)
    signer.sign({"id": 1})
    signer.sign({"id": 2})
    assert len(calls) == 1
    client.close()


def test_fetch_danmu_info_fetches_buvid_and_hosts() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path.endswith("/x/frontend/finger/spi"):
            return httpx.Response(200, json={"code": 0, "data": {"b_3": "buvid3-test"}})
        if request.url.path.endswith("/x/web-interface/nav"):
            return httpx.Response(
                200,
                json={
                    "code": -101,
                    "data": {
                        "wbi_img": {
                            "img_url": f"https://i0.hdslb.com/bfs/wbi/{IMG_KEY}.png",
                            "sub_url": f"https://i0.hdslb.com/bfs/wbi/{SUB_KEY}.png",
                        }
                    },
                },
            )
        if request.url.path.endswith("/getDanmuInfo"):
            assert "w_rid" in request.url.params
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "token": "token-test",
                        "host_list": [
                            {"host": "broadcastlv.chat.bilibili.com", "wss_port": 443},
                            {"host": "backup.example", "port": 2245},
                        ],
                    },
                },
            )
        raise AssertionError(request.url.path)

    client = BiliClient(transport=httpx.MockTransport(handler))
    info = fetch_danmu_info(client, 1017)
    assert info.token == "token-test"
    assert info.hosts[0].host == "broadcastlv.chat.bilibili.com"
    assert info.hosts[0].wss_port == 443
    assert info.hosts[1].wss_port == 2245
    assert client.cookies_dict()["buvid3"] == "buvid3-test"
    client.close()


def test_fetch_danmu_info_auth_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/spi"):
            return httpx.Response(200, json={"code": 0, "data": {"b_3": "buvid3"}})
        if request.url.path.endswith("/nav"):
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
        return httpx.Response(200, json={"code": -352, "message": "风控校验失败"})

    client = BiliClient(transport=httpx.MockTransport(handler))
    try:
        fetch_danmu_info(client, 1017)
    except DanmakuAuthError as exc:
        assert "登录" in str(exc) or "风控" in str(exc)
    else:
        raise AssertionError("expected auth error")
    finally:
        client.close()
