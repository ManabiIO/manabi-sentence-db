"""Block codecs for the immutable compact-serving-v3 reader."""

from __future__ import annotations

import struct
from itertools import groupby

from .serialization import DataError

DENSE_VERSION = "compact-serving-v3"


def _column(values: list[int]) -> bytes:
    # Small ordinals and work deltas cost one byte. Escape wide values
    # for the whole column so both formats have constant-time indexing.
    if max(values) < 256:
        return b"\x00" + bytes(values)
    return b"\x01" + struct.pack(f"<{len(values)}Q", *values)


def pack_block(entries: list[tuple[int, int, int, str]], works: list[int]) -> bytes:
    base = min(works)
    return b"".join(
        (
            struct.pack("<BQ", len(entries), base),
            bytes(e[0] for e in entries),
            bytes(e[1] for e in entries),
            _column([e[2] for e in entries]),
            _column([work - base for work in works]),
            "\n".join(e[3] for e in entries).encode("utf-16le"),
        )
    )


class DenseBlock:
    """Keep metadata columnar. Materialize only the requested sentence tuples."""

    __slots__ = ("sources", "flags", "ordinals", "base", "works", "texts")

    def __init__(self, raw: bytes) -> None:
        n, self.base = struct.unpack_from("<BQ", raw)
        self.sources = raw[9 : 9 + n]
        self.flags = raw[9 + n : 9 + 2 * n]
        pos = 9 + 2 * n
        if raw[pos]:
            self.ordinals = struct.unpack_from(f"<{n}Q", raw, pos + 1)
            pos += 1 + 8 * n
        else:
            self.ordinals = raw[pos + 1 : pos + 1 + n]
            pos += 1 + n
        if raw[pos]:
            self.works = struct.unpack_from(f"<{n}Q", raw, pos + 1)
            pos += 1 + 8 * n
        else:
            self.works = raw[pos + 1 : pos + 1 + n]
            pos += 1 + n
        self.texts = raw[pos:].decode("utf-16le").split("\n")
        if len(self.texts) != n:
            raise DataError("Invalid compact text block length")

    def __len__(self) -> int:
        return len(self.texts)

    def __getitem__(self, offset: int) -> tuple[int, int, int, str]:
        return self.sources[offset], self.flags[offset], self.ordinals[offset], self.texts[offset]

    def work_num(self, offset: int) -> int:
        return self.base + self.works[offset]


def pack_pairs(pairs: list[list[int]]) -> bytes:
    """Unsigned LEB128 pairs with monotonically assigned work numbers."""
    raw = bytearray()
    last = 0
    for work, ordinal in pairs:
        if work < last or ordinal < 0:
            raise DataError("Invalid occurrence order or ordinal")
        for value in (work - last, ordinal):
            while value >= 128:
                raw.append(128 | (value & 127))
                value >>= 7
            raw.append(value)
        last = work
    return bytes(raw)


def unpack_pairs(blob: bytes) -> list[tuple[int, int]]:
    work = value = shift = 0
    is_ordinal = False
    pairs = []
    for b in blob:
        value |= (b & 127) << shift
        if b & 128:
            shift += 7
            continue
        if is_ordinal:
            pairs.append((work, value))
        else:
            work += value
        is_ordinal = not is_ordinal
        value = shift = 0
    if shift or is_ordinal or not pairs:
        raise DataError("Invalid compact occurrence payload")
    return pairs


OCCURRENCE_BLOCK_SIZE = 128
_LENGTHS = struct.Struct(f"<{OCCURRENCE_BLOCK_SIZE}I")


def pack_occurrences(rows: dict[int, bytes]):
    """Pack a sorted, block-aligned span without padding the entire SID range."""
    for bid, group in groupby(rows, key=lambda sid: sid // OCCURRENCE_BLOCK_SIZE):
        values = [b""] * OCCURRENCE_BLOCK_SIZE
        for sid in group:
            values[sid % OCCURRENCE_BLOCK_SIZE] = rows[sid]
        yield bid, _LENGTHS.pack(*map(len, values)) + b"".join(values)


def occurrence_pairs(raw: bytes, slot: int) -> list[tuple[int, int]]:
    lengths = _LENGTHS.unpack_from(raw)
    start = _LENGTHS.size + sum(lengths[:slot])
    return unpack_pairs(raw[start : start + lengths[slot]])
