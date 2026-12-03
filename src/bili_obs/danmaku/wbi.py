from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass
from urllib.parse import urlencode

from ..bilibili.client import BiliClient
from .errors import DanmakuError

logger = logging.getLogger(__name__)

NAV_URL = "https://api.bilibili.com/x/web-interface/nav"
MIXIN_KEY_ENC_TAB = [
    46,
    47,
    18,
    2,
    53,
    8,
    23,
    32,
    15,
    50,
    10,
    31,
    58,
    3,
    45,
    35,
    27,
    43,
    5,
    49,
    33,
    9,
    42,
    19,
    29,
    28,
    14,
    39,
    12,
    38,
    41,
    13,
    37,
    48,
    7,
    16,
    24,
    55,
    40,
    61,
    26,
    17,
    0,
    1,
    60,
    51,
    30,
    4,
    22,
    25,
    54,
    21,
    56,
    59,
    6,
    63,
    57,
    62,
    11,
    36,
    20,
    34,
    44,
    52,
]


@dataclass(frozen=True, slots=True)
class WbiKeys:
    img_key: str
    sub_key: str


def mixin_key(img_key: str, sub_key: str) -> str:
    raw = img_key + sub_key
    return "".join(raw[index] for index in MIXIN_KEY_ENC_TAB)[:32]


def _key_from_url(url: object) -> str:
    text = str(url or "")
    if not text:
        return ""
    return text.rsplit("/", 1)[-1].split(".", 1)[0]


def fetch_wbi_keys(client: BiliClient) -> WbiKeys:
    data = client.get_json(NAV_URL)
    payload = data.get("data")
    if not isinstance(payload, dict):
        raise DanmakuError("无法获取 WBI 签名密钥，请检查登录状态。")
    wbi = payload.get("wbi_img")
    if not isinstance(wbi, dict):
        raise DanmakuError("无法获取 WBI 签名密钥，请稍后重试。")
    img_key = _key_from_url(wbi.get("img_url"))
    sub_key = _key_from_url(wbi.get("sub_url"))
    if not img_key or not sub_key:
        raise DanmakuError("B站返回的 WBI 密钥不完整，请稍后重试。")
    logger.debug("WBI 密钥已更新")
    return WbiKeys(img_key=img_key, sub_key=sub_key)


def sign_params(
    params: dict[str, object],
    keys: WbiKeys,
    *,
    timestamp: int | None = None,
) -> dict[str, str]:
    signed = {str(key): str(value) for key, value in params.items()}
    signed["wts"] = str(int(time.time()) if timestamp is None else timestamp)
    signed = dict(sorted(signed.items()))
    filtered = {
        key: "".join(char for char in value if char not in "!'()*") for key, value in signed.items()
    }
    query = urlencode(filtered)
    filtered["w_rid"] = hashlib.md5(
        (query + mixin_key(keys.img_key, keys.sub_key)).encode()
    ).hexdigest()
    return filtered


class WbiSigner:
    def __init__(self, client: BiliClient, ttl_seconds: int = 3600) -> None:
        self.client = client
        self.ttl_seconds = ttl_seconds
        self._keys: WbiKeys | None = None
        self._fetched_at = 0.0

    def keys(self, force: bool = False) -> WbiKeys:
        now = time.monotonic()
        if force or self._keys is None or now - self._fetched_at > self.ttl_seconds:
            self._keys = fetch_wbi_keys(self.client)
            self._fetched_at = now
        return self._keys

    def sign(self, params: dict[str, object]) -> dict[str, str]:
        return sign_params(params, self.keys())
