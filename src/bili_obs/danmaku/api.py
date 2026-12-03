from __future__ import annotations

import logging

from ..bilibili.client import BiliClient
from ..security.redaction import redactor
from .errors import DanmakuAuthError, DanmakuError
from .models import DanmakuHost, DanmuInfo
from .wbi import WbiSigner

logger = logging.getLogger(__name__)

DANMU_INFO_URL = "https://api.live.bilibili.com/xlive/web-room/v1/index/getDanmuInfo"
FINGERPRINT_URL = "https://api.bilibili.com/x/frontend/finger/spi"


def _ensure_buvid3(client: BiliClient) -> None:
    if client.cookies_dict().get("buvid3"):
        return
    data = client.get_json(FINGERPRINT_URL)
    try:
        code = int(data.get("code", -1))
    except (TypeError, ValueError):
        code = -1
    payload = data.get("data")
    if code != 0 or not isinstance(payload, dict):
        raise DanmakuAuthError("无法获取设备标识（buvid3），请重新登录后重试。")
    b3 = payload.get("b_3")
    if not isinstance(b3, str) or not b3:
        raise DanmakuAuthError("B站未返回设备标识（buvid3），请稍后重试。")
    client.set_cookie("buvid3", b3)
    redactor.add_secret(b3)
    logger.debug("弹幕连接已补取 buvid3（值已脱敏）")


def fetch_danmu_info(
    client: BiliClient,
    room_id: str | int,
    *,
    signer: WbiSigner | None = None,
) -> DanmuInfo:
    _ensure_buvid3(client)
    signer = signer or WbiSigner(client)
    params = signer.sign({"id": str(room_id), "type": "0", "web_location": "444.8"})
    data = client.get_json(DANMU_INFO_URL, params=params)
    try:
        code = int(data.get("code", -1))
    except (TypeError, ValueError):
        code = -1
    message = str(data.get("message") or data.get("msg") or "")
    payload = data.get("data")

    if code != 0:
        if code in (-101, -352, 65530):
            raise DanmakuAuthError("弹幕鉴权失败，登录状态可能已过期或触发风控，请重新登录后再试。")
        raise DanmakuError(f"获取弹幕服务器失败（错误码 {code}）：{message or '请稍后重试。'}")

    if not isinstance(payload, dict):
        raise DanmakuError("B站返回的弹幕服务器信息格式不正确。")
    token = payload.get("token")
    hosts_raw = payload.get("host_list")
    if not isinstance(token, str) or not token:
        raise DanmakuAuthError("弹幕服务器未返回认证令牌，请重新登录后再试。")
    if not isinstance(hosts_raw, list):
        raise DanmakuError("弹幕服务器节点列表格式不正确。")

    hosts: list[DanmakuHost] = []
    for item in hosts_raw:
        if not isinstance(item, dict):
            continue
        host = item.get("host")
        if not isinstance(host, str) or not host:
            continue
        try:
            port = int(item.get("wss_port") or item.get("port") or 443)
        except (TypeError, ValueError):
            port = 443
        if 0 < port <= 65535:
            hosts.append(DanmakuHost(host=host, wss_port=port))

    if not hosts:
        raise DanmakuError("B站未返回可用的弹幕服务器节点。")
    redactor.add_secret(token)
    logger.info("获取弹幕服务器成功（%s 个节点）", len(hosts))
    return DanmuInfo(token=token, hosts=tuple(hosts))
