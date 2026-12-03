from __future__ import annotations

import struct
import zlib
from collections.abc import Iterator
from dataclasses import dataclass

import brotli

from .errors import DanmakuPacketError

HEADER_SIZE = 16
HEADER = struct.Struct("!IHHII")
MAX_FRAME_SIZE = 8 * 1024 * 1024
MAX_DECOMPRESSED_SIZE = 16 * 1024 * 1024
MAX_DEPTH = 6


@dataclass(frozen=True, slots=True)
class BiliPacket:
    operation: int
    protover: int
    sequence: int
    body: bytes


def encode_packet(
    operation: int,
    body: bytes | str = b"",
    *,
    sequence: int = 1,
    protover: int = 1,
) -> bytes:
    payload = body.encode("utf-8") if isinstance(body, str) else bytes(body)
    if len(payload) + HEADER_SIZE > MAX_FRAME_SIZE:
        raise DanmakuPacketError("发送的弹幕数据包过大。")
    header = HEADER.pack(len(payload) + HEADER_SIZE, HEADER_SIZE, protover, operation, sequence)
    return header + payload


def _decompress_zlib(body: bytes) -> bytes:
    try:
        decompressor = zlib.decompressobj()
        result = decompressor.decompress(body, MAX_DECOMPRESSED_SIZE)
        if decompressor.unconsumed_tail:
            raise DanmakuPacketError("弹幕 zlib 数据超过大小限制。")
        result += decompressor.flush()
    except zlib.error as exc:
        raise DanmakuPacketError("弹幕 zlib 数据解压失败。") from exc
    if len(result) > MAX_DECOMPRESSED_SIZE:
        raise DanmakuPacketError("弹幕 zlib 解压后数据过大。")
    return result


def _decompress_brotli(body: bytes) -> bytes:
    try:
        result = brotli.decompress(body)
    except Exception as exc:
        raise DanmakuPacketError("弹幕 Brotli 数据解压失败。") from exc
    if len(result) > MAX_DECOMPRESSED_SIZE:
        raise DanmakuPacketError("弹幕 Brotli 解压后数据过大。")
    return result


def decode_packets(data: bytes, depth: int = 0) -> Iterator[BiliPacket]:
    if depth > MAX_DEPTH:
        raise DanmakuPacketError("弹幕数据包嵌套层级过深。")
    if not data:
        return
    if len(data) > MAX_FRAME_SIZE:
        raise DanmakuPacketError("弹幕数据包过大。")

    offset = 0
    while offset < len(data):
        if len(data) - offset < HEADER_SIZE:
            raise DanmakuPacketError("弹幕数据包头部不完整。")
        packet_len, header_len, protover, operation, sequence = HEADER.unpack_from(data, offset)
        if packet_len < HEADER_SIZE or header_len < HEADER_SIZE:
            raise DanmakuPacketError("弹幕数据包长度无效。")
        if offset + packet_len > len(data):
            raise DanmakuPacketError("弹幕数据包长度与内容不匹配。")
        body = data[offset + header_len : offset + packet_len]
        if protover == 2:
            yield from decode_packets(_decompress_zlib(body), depth + 1)
        elif protover == 3:
            yield from decode_packets(_decompress_brotli(body), depth + 1)
        else:
            yield BiliPacket(
                operation=operation,
                protover=protover,
                sequence=sequence,
                body=body,
            )
        offset += packet_len
