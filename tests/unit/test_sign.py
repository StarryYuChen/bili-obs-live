from __future__ import annotations

import hashlib
from urllib.parse import urlencode

from bili_obs.bilibili.sign import APP_KEY, app_sign, live_version_params, start_live_params


def test_live_version_signature_is_stable() -> None:
    signed = live_version_params(1700000000)
    assert signed["appkey"] == APP_KEY
    assert signed["sign"] == "a98e8814240417bed555873f3892c131"


def test_start_live_payload_contains_required_fields() -> None:
    signed = start_live_params(
        room_id=123,
        area_id=235,
        csrf="csrf-token",
        ts=1700000000,
        version="8.17.1.11402",
        build=11402,
    )
    assert signed["room_id"] == "123"
    assert signed["area_v2"] == "235"
    assert signed["platform"] == "pc_link"
    assert signed["type"] == "2"
    assert signed["backup_stream"] == "0"
    assert signed["sign"] == "05d39376938f5f1b3db2dad4bb9ba8e9"


def test_signature_is_md5_of_sorted_query_plus_secret() -> None:
    params = {"b": "2", "a": "1"}
    signed = app_sign(params)
    preimage = urlencode({"a": "1", "appkey": APP_KEY, "b": "2"})
    expected = hashlib.md5((preimage + "af125a0d5279fd576c1b4418a3e8276d").encode()).hexdigest()
    assert signed["sign"] == expected
