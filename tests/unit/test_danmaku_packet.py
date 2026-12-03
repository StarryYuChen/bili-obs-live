from __future__ import annotations

import json
import struct
import zlib

import brotli
import pytest

from bili_obs.danmaku.errors import DanmakuPacketError
from bili_obs.danmaku.packet import HEADER, decode_packets, encode_packet


def compressed_packet(body: bytes, protover: int) -> bytes:
    payload = zlib.compress(body) if protover == 2 else brotli.compress(body)
    return HEADER.pack(len(payload) + 16, 16, protover, 5, 1) + payload


def test_decode_plain_packet() -> None:
    raw = encode_packet(5, '{"cmd":"TEST"}', sequence=7)
    packets = list(decode_packets(raw))
    assert len(packets) == 1
    assert packets[0].operation == 5
    assert packets[0].sequence == 7
    assert packets[0].body == b'{"cmd":"TEST"}'


@pytest.mark.parametrize("protover", [2, 3])
def test_decode_zlib_and_brotli(protover: int) -> None:
    body = json.dumps({"cmd": "DANMU_MSG", "info": []}).encode()
    inner = encode_packet(5, body)
    raw = compressed_packet(inner, protover)
    packets = list(decode_packets(raw))
    assert len(packets) == 1
    assert packets[0].body == body


def test_decode_nested_multiple_packets() -> None:
    first = encode_packet(5, b'{"cmd":"A"}')
    second = encode_packet(5, b'{"cmd":"B"}')
    raw = compressed_packet(first + second, 2)
    packets = list(decode_packets(raw))
    assert [packet.body for packet in packets] == [b'{"cmd":"A"}', b'{"cmd":"B"}']


def test_decode_rejects_truncated_packet() -> None:
    raw = encode_packet(5, b"{}")
    with pytest.raises(DanmakuPacketError):
        list(decode_packets(raw[:-1]))


def test_decode_rejects_bad_zlib() -> None:
    raw = struct.pack("!IHHII", 20, 16, 2, 5, 1) + b"bad!"
    with pytest.raises(DanmakuPacketError):
        list(decode_packets(raw))


def test_encode_packet_header() -> None:
    raw = encode_packet(2, b"", sequence=3)
    length, header, protover, operation, sequence = struct.unpack("!IHHII", raw)
    assert length == 16
    assert header == 16
    assert protover == 1
    assert operation == 2
    assert sequence == 3
