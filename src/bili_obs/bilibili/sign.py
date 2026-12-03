from __future__ import annotations

import hashlib
from collections.abc import Mapping
from urllib.parse import urlencode

APP_KEY = "aae92bc66f3edfab"
APP_SECRET = "af125a0d5279fd576c1b4418a3e8276d"


def app_sign(params: Mapping[str, object]) -> dict[str, str]:
    """Sign params using the LiveHime pc_link app key scheme.

    The canonical preimage is the urlencoded form of all values sorted by key,
    with appkey included, followed by the app secret. No secret value is ever
    logged here.
    """
    signed = {str(key): str(value) for key, value in params.items()}
    signed["appkey"] = APP_KEY
    signed = dict(sorted(signed.items()))
    preimage = urlencode(signed)
    signed["sign"] = hashlib.md5((preimage + APP_SECRET).encode("utf-8")).hexdigest()
    return signed


def live_version_params(ts: int | str) -> dict[str, str]:
    return app_sign({"system_version": "2", "ts": str(ts)})


def start_live_params(
    *,
    room_id: str | int,
    area_id: str | int,
    csrf: str,
    ts: int | str,
    version: str,
    build: int | str,
) -> dict[str, str]:
    return app_sign(
        {
            "access_key": "",
            "area_v2": str(area_id),
            "backup_stream": "0",
            "build": str(build),
            "csrf": csrf,
            "csrf_token": csrf,
            "platform": "pc_link",
            "room_id": str(room_id),
            "ts": str(ts),
            "type": "2",
            "version": version,
        }
    )
