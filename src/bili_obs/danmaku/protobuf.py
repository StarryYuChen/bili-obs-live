from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Field:
    number: int
    wire_type: int
    value: int | bytes


def parse_fields(data: bytes) -> dict[int, list[Field]]:
    fields: dict[int, list[Field]] = {}
    offset = 0

    def read_varint() -> int:
        nonlocal offset
        value = 0
        shift = 0
        while offset < len(data):
            byte = data[offset]
            offset += 1
            value |= (byte & 0x7F) << shift
            if not byte & 0x80:
                return value
            shift += 7
        raise ValueError("truncated varint")

    while offset < len(data):
        tag = read_varint()
        number = tag >> 3
        wire_type = tag & 7
        if number <= 0:
            break
        if wire_type == 0:
            value: int | bytes = read_varint()
        elif wire_type == 1:
            value = data[offset : offset + 8]
            offset += 8
        elif wire_type == 2:
            length = read_varint()
            if offset + length > len(data):
                raise ValueError("truncated bytes")
            value = data[offset : offset + length]
            offset += length
        elif wire_type == 5:
            value = data[offset : offset + 4]
            offset += 4
        else:
            break
        fields.setdefault(number, []).append(Field(number, wire_type, value))
    return fields


def first_int(fields: dict[int, list[Field]], number: int, default: int = 0) -> int:
    for field in fields.get(number, []):
        if isinstance(field.value, int):
            return field.value
    return default


def first_bytes(fields: dict[int, list[Field]], number: int) -> bytes:
    for field in fields.get(number, []):
        if isinstance(field.value, bytes):
            return field.value
    return b""


def first_text(fields: dict[int, list[Field]], number: int) -> str:
    try:
        return first_bytes(fields, number).decode("utf-8", errors="replace").strip()
    except Exception:
        return ""
