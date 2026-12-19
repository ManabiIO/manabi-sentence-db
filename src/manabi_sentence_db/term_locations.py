"""V8 rare keys stored as exact slices of their first matching sentence."""

import struct
from zlib import crc32

from .compact_terms import _HEADER
from .serialization import DataError

_REQUEST = struct.Struct("<IHB")
_SPAN = 8192


def _tag(key, length):
    # The low nibble specifies the exact length. The other bits only
    # eliminate candidates. Always compare the original text on a hit.
    return (crc32(key) & 240) | (length - 1)


def _requests(reader):
    from .compact_database import _iter_varints

    buckets = {}
    for row, (first, blob) in enumerate(
        reader.conn.execute("SELECT * FROM term_blocks ORDER BY first_term")
    ):
        if not blob[0]:
            continue
        raw = reader._dctx_terms.decompress(blob)
        n, size = _HEADER.unpack_from(raw)
        start = 3 + 3 * n
        words = raw[start : start + size].split(b"\0")
        pos = start + size
        base = first.encode()
        for i, suffix in enumerate(words):
            length = struct.unpack_from("<H", raw, 3 + n + 2 * i)[0]
            if i:
                word = base[: suffix[0] - 1] + suffix[1:]
                sid = next(_iter_varints(raw[pos : pos + length]))
                if len(word) <= 64:
                    bucket, off = divmod(sid, _SPAN)
                    if bucket not in buckets:
                        buckets[bucket] = bytearray()
                    dest = 2 * (64 * row + i)
                    buckets[bucket].extend(_REQUEST.pack(dest, off, len(word)))
                    buckets[bucket].extend(word)
            pos += length
    return buckets


def locate(reader):
    """Visit sentence blocks in SID order instead of doing millions of random reads."""
    count = reader.conn.execute("SELECT count(*) FROM term_blocks").fetchone()[0]
    positions = bytearray(b"\0\xff") * (64 * count)
    buckets = _requests(reader)
    for bucket in sorted(buckets):
        data = buckets.pop(bucket)
        first = bucket * (_SPAN // 32)
        blocks = [
            reader._dctx_text.block(blob)
            for (blob,) in reader.conn.execute(
                "SELECT zblob FROM text_blocks WHERE block_id>=? AND block_id<? ORDER BY block_id",
                (first, first + _SPAN // 32),
            )
        ]
        pos = 0
        while pos < len(data):
            dest, off, size = _REQUEST.unpack_from(data, pos)
            pos += _REQUEST.size
            key = data[pos : pos + size]
            pos += size
            word = key.decode()
            if 1 <= len(word) <= 16:
                text = blocks[off // 32].texts[off % 32]
                index = text.find(word)
                if 0 <= index < 255:
                    positions[dest] = _tag(key, len(word))
                    positions[dest + 1] = index
    return positions


def encode(row, blob, positions):
    # A block with an English key, custom tokenizer output or a long
    # sentence can always retain its complete v6 dictionary.
    if not blob[0]:
        return blob
    n, size = _HEADER.unpack_from(blob)
    start = row * 128
    refs = positions[start + 2 : start + n * 2]
    if 255 in refs[1::2] or len(refs) >= 2 + size:
        return blob
    return bytes([128 + n]) + refs[::2] + refs[1::2] + blob[3 + size :]


def lookup(reader, first, blob, term, key):
    from .compact_database import _iter_varints

    count = blob[0] - 128
    if not 1 <= count <= 64:
        raise DataError("Invalid rare key count")
    decoder = reader._dctx_terms
    payload = blob[2 * count - 1 :]
    if term == first:
        data = decoder.unpack(decoder.model, bytes([count, 0]) + payload)
        return data[0], b"\0" + data[1:]
    if not 1 <= len(term) <= 16:
        return None
    tag = bytes([_tag(key, len(term))])
    index = blob.find(tag, 1, count)
    while index != -1:
        data = decoder.unpack(decoder.model, bytes([count, index]) + payload)
        sid = next(_iter_varints(data[1:]))
        text = reader._read_text_block(sid // 32).texts[sid % 32]
        if text.startswith(term, blob[count - 1 + index]):
            return data[0], b"\0" + data[1:]
        index = blob.find(tag, index + 1, count)
    return None
