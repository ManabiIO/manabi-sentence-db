"""Lossless substitution of repeated JSON fragments in attributed work records."""

from __future__ import annotations

import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from threading import local
from urllib.parse import quote

import zstandard

from .serialization import DataError, canonical_json


def _wiki(row):
    title, revision = row[3:5]
    url = "https://ja.wikipedia.org"
    escaped = quote(title.replace(" ", "_"), safe=":/()")
    history = f"{url}/w/index.php?title={escaped}&action=history"
    return canonical_json(
        row
        + [
            f"{url}/wiki/{escaped}",
            f"{title} — Japanese Wikipedia contributors; see revision history",
            history,
            f"{url}/w/index.php?oldid={revision}",
            history,
        ]
    )


def talk_row(row):
    """Restore the oldid-only attribution used by the discussion archives."""
    title, revision = row[3:5]
    url = "https://ja.wikipedia.org"
    escaped = quote(title.replace(" ", "_"), safe=":/()")
    link = f"{url}/w/index.php?oldid={revision}"
    return row + [
        f"{url}/wiki/{escaped}",
        f"Wikipedia contributors, '{title}', Japanese Wikipedia (CC BY-SA 4.0)",
        link,
        link,
        "",
    ]


def restore(line: bytes, templates: tuple[bytes, ...]) -> bytes:
    if line.startswith(b"["):
        return line
    if line.startswith(b"T"):
        return canonical_json(talk_row(json.loads(line[1:])))
    if line.startswith(b"W"):
        return _wiki(json.loads(line[1:]))
    number, key, url = line.split(b"\t", 2)
    if not number.isdigit() or int(number) >= len(templates):
        raise DataError("Unknown compact work template")
    return templates[int(number)].replace(b"\3", key[:3]).replace(b"\2", key).replace(b"\1", url)


_ID = re.compile(r":(\d{9}|[a-f0-9-]{36})$")


def _parts(line, row):
    # Control bytes cannot occur unescaped in the source JSON. Substitute
    # the URL first because it may itself contain the work identifier.
    if row[3].startswith("KAKENHI-PROJECT-"):
        key = row[3][len("KAKENHI-PROJECT-") :].encode()
        url = b""
    elif match := _ID.search(row[2]):
        key = match[1].encode()
        url = canonical_json(row[8])[1:-1]
        if len(url) < 5:
            return None
        line = line.replace(url, b"\1")
    else:
        return None
    if len(key) < 5 or not key.isascii() or not re.fullmatch(rb"[a-zA-Z0-9_-]+", key):
        return None
    pattern = line.replace(key, b"\2").replace(b":" + key[:3] + b":\2", b":\3:\2")
    return pattern, key, url


def _pack(line, templates, ids):
    if len(line) < 100:
        return line
    row = json.loads(line)
    if len(row) != 13:
        return line
    if row[8].startswith("https://ja.wikipedia.org/wiki/"):
        packed = b"W" + canonical_json(row[:8])
    else:
        parts = _parts(line, row)
        if not parts or parts[0] not in ids:
            return line
        pattern, key, url = parts
        packed = b"\t".join((ids[pattern], key, url))
    return packed if len(packed) < len(line) and restore(packed, templates) == line else line


def write_works(db, reader, workers):
    from .compact_codec import BlockDecoder

    count = reader.conn.execute("SELECT count(*) FROM work_blocks").fetchone()[0]
    stride = max(1, count // 9000)
    samples = []
    patterns = Counter()
    for key in range(0, count, stride):
        blob = reader.conn.execute(
            "SELECT zblob FROM work_blocks WHERE block_id=?", (key,)
        ).fetchone()[0]
        raw = reader._dctx_work.decompress(blob)
        samples.append((blob[0], raw))
        for line in raw.split(b"\n"):
            if len(line) < 100:
                continue
            row = json.loads(line)
            if len(row) == 13 and (parts := _parts(line, row)):
                patterns[parts[0]] += 1
    templates = tuple(
        pattern for pattern, n in patterns.most_common(8000) if n >= 2 and len(pattern) < 2048
    )
    ids = {pattern: str(i).encode() for i, pattern in enumerate(templates)}
    db.execute(
        "INSERT INTO meta VALUES ('work_templates',?)",
        (zstandard.compress(b"\n".join(templates), 12),),
    )

    def pack(raw):
        return b"\n".join(_pack(line, templates, ids) for line in raw.split(b"\n"))

    by_family = {}
    for group, raw in samples:
        by_family.setdefault(group, []).append(pack(raw))
    dictionaries = {}
    for group, parts in by_family.items():
        size = min(2 * 1024**2, sum(map(len, parts)) // 8)
        if len(parts) >= 64 and size >= 8192:
            dictionary = zstandard.train_dictionary(size, parts, k=64, d=8, steps=1, threads=1)
            dictionaries[group] = dictionary
            db.execute(
                "INSERT INTO meta VALUES (?,?)",
                (f"zdict_work_blocks.{group + 128}", dictionary.as_bytes()),
            )
    original = {
        k: zstandard.ZstdCompressionDict(v)
        for k, v in reader.conn.execute("SELECT * FROM meta WHERE k GLOB 'zdict_work_blocks.*'")
    }
    state = local()

    def compress(rows):
        if not hasattr(state, "decoder"):
            state.decoder = BlockDecoder(original, "zdict_work_blocks")
            state.encoders = {}
        out = []
        for key, blob in rows:
            group = blob[0]
            if group >= 128:
                raise DataError("Reserved work dictionary selector")
            raw = state.decoder.decompress(blob)
            packed = pack(raw)
            if packed != raw and group in dictionaries:
                if group not in state.encoders:
                    state.encoders[group] = zstandard.ZstdCompressor(
                        level=15, dict_data=dictionaries[group]
                    )
                candidate = bytes([group + 128]) + state.encoders[group].compress(packed)
                if len(candidate) < len(blob):
                    blob = candidate
            out.append((key, blob))
        return out

    cursor = reader.conn.execute("SELECT * FROM work_blocks ORDER BY block_id")
    with ThreadPoolExecutor(workers) as pool:
        batches = iter(lambda: cursor.fetchmany(128), [])
        while wave := list(islice(batches, workers * 3)):
            for rows in pool.map(compress, wave):
                db.executemany("INSERT INTO work_blocks VALUES (?,?)", rows)
    db.commit()
