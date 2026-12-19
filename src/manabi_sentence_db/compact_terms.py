"""Independently searchable cold-term blocks for compact-serving-v4."""

from __future__ import annotations

import struct

from .serialization import DataError

_HEADER = struct.Struct("<BH")
_OLD_ENTRY = struct.Struct("<HII")


def _suffix(base: bytes, key: bytes) -> bytes:
    # UTF-8 byte prefixes may end inside a code point. Never decode a suffix.
    prefix = 0
    for a, b in zip(base, key):
        if a != b or prefix == 254:
            break
        prefix += 1
    return bytes([prefix + 1]) + key[prefix:]


def pack_terms(first: str, raw: bytes) -> bytes:
    """Use the SQLite fence key as the shared prefix reference for all terms."""
    base = first.encode("utf-8")
    words, frequencies, postings = [], [], []
    pos = 0
    while pos < len(raw):
        size, df, length = _OLD_ENTRY.unpack_from(raw, pos)
        pos += _OLD_ENTRY.size
        key = raw[pos : pos + size]
        pos += size
        payload = raw[pos : pos + length]
        pos += length
        if (
            not key
            or b"\x00" in key
            or not 0 < df <= 128
            or len(payload) != length
            or not payload.startswith(b"\x00")
            or (not words and key != base)
        ):
            raise DataError("Invalid v3 cold-term entry")
        words.append(_suffix(base, key))
        frequencies.append(df)
        postings.append(payload[1:])
    keys = b"\x00".join(words)
    count = len(words)
    if not 1 <= count <= 64 or len(keys) > 65535:
        raise DataError("Invalid v3 cold-term block")
    return b"".join(
        (
            _HEADER.pack(count, len(keys)),
            bytes(frequencies),
            struct.pack(f"<{count}H", *map(len, postings)),
            keys,
            *postings,
        )
    )


def lookup_term(first: str, raw: bytes, key: bytes) -> tuple[int, bytes] | None:
    count, size = _HEADER.unpack_from(raw)
    start = _HEADER.size + count * 3
    if first.encode("utf-8") == key:
        length = struct.unpack_from("<H", raw, _HEADER.size + count)[0]
        return raw[_HEADER.size], b"\x00" + raw[start + size : start + size + length]
    words = raw[start : start + size].split(b"\x00")
    try:
        index = words.index(_suffix(first.encode("utf-8"), key))
    except ValueError:
        return None
    lengths = struct.unpack_from(f"<{count}H", raw, _HEADER.size + count)
    offset = start + size + sum(lengths[:index])
    return raw[_HEADER.size + index], b"\x00" + raw[offset : offset + lengths[index]]


def unpack_terms(first: str, raw: bytes) -> bytes:
    """Recover the v3 representation for an exhaustive, byte-for-byte audit."""
    count, size = _HEADER.unpack_from(raw)
    base = first.encode("utf-8")
    start = _HEADER.size + count * 3
    pos = start + size
    words = raw[start:pos].split(b"\x00")
    lengths = struct.unpack_from(f"<{count}H", raw, _HEADER.size + count)
    out = bytearray()
    for i, (word, length) in enumerate(zip(words, lengths, strict=True)):
        if not word or word[0] - 1 > len(base):
            raise DataError("Invalid prefix length")
        key = base[: word[0] - 1] + word[1:]
        out.extend(_OLD_ENTRY.pack(len(key), raw[_HEADER.size + i], length + 1))
        out.extend(key)
        out.append(0)
        out.extend(raw[pos : pos + length])
        pos += length
    if pos != len(raw):
        raise DataError("Invalid cold-term directory")
    return bytes(out)
