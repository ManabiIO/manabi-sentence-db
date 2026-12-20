"""Conditional prefix codes for v10, trained on the v9 phrase vocabulary."""

import struct
from collections import defaultdict

import zstandard

from . import linked_blocks
from .grouped_index import write_fences
from .local_phrases import _vocabulary, write_text
from .pack_phrases import code_lengths
from .phrase_codec import source_frames
from .phrase_pairs import _sample, _traces
from .serialization import DataError


def _family(c):
    if c == 10:
        return 0
    if c in (32, 0x3000):
        return 1
    if 48 <= c <= 57 or 0xFF10 <= c <= 0xFF19:
        return 2
    if 65 <= c <= 90 or 97 <= c <= 122:
        return 3
    if 0x30A0 <= c < 0x3100:
        return 4
    if 0x4E00 <= c <= 0x9FFF:
        return 5
    if c == 0x3001:
        return 6
    if c == 0x3002:
        return 7
    if 0x3040 <= c < 0x30A0:
        for i, chars in enumerate(("の", "がにをはと", "でて", "い", "たるす", "し"), 9):
            if chr(c) in chars:
                return i
        return 15
    return 8


def _book(book, traces, classes):
    words, bits = zip(*_vocabulary(book), strict=True)
    # Each context has a separate code for the top 512 symbols. The tail
    # shares codes within one initial character class and v9 code length.
    # Use kanji as the training prior for escapes and copy commands whose
    # actual output depends on the input. The codec uses the real last unit.
    buckets = defaultdict(list)
    ends = bytearray()
    for i, (w, depth) in enumerate(zip(words, bits, strict=True)):
        first = classes[int.from_bytes(w[:2], "little")] if len(w) >= 2 else 5
        ends.append(classes[int.from_bytes(w[-2:], "little")] if len(w) >= 2 else 5)
        buckets[i if i < 512 else (first, depth)].append(i)
    groups = []
    index = [0] * len(words)
    for ids in buckets.values():
        # The literal must occupy its own group. For a given depth
        # canonical ordering puts the empty expansion first.
        if not words[ids[0]] and len(ids) % 2 == 0:
            index[ids[0]] = len(groups)
            groups.append((0, [ids.pop(0)]))
        while ids:
            width = min(15, len(ids).bit_length() - 1)
            size = 1 << width
            chunk = ids[-size:]
            del ids[-size:]
            for i in chunk:
                index[i] = len(groups)
            groups.append((width, chunk))
    if len(words) > 1 << 20 or not 2 <= len(groups) <= 4096:
        raise DataError("Unsupported v10 vocabulary size")
    hist = [[0] * len(groups) for _ in range(16)]
    for ids in traces:
        prev = 0
        for i in ids:
            hist[prev][index[i]] += 1
            prev = ends[i]
    out = bytearray(b"\0C" + struct.pack("<H", len(groups)) + classes)
    totals = [sum(column) for column in zip(*hist, strict=True)]
    for row in hist:
        weight = sum(row) / max(1, sum(totals))
        weights = [a + 0.015 * b * weight for a, b in zip(row, totals, strict=True)]
        out.extend(code_lengths(weights, 17, 1.4))
    for width, ids in groups:
        out.append(width)
        for i in ids:
            phrase = words[i]
            if len(phrase) != 1:
                out.append(len(phrase) // 2)
            out.extend(phrase)
    return bytes(out)


def train(reader, workers):
    (blob,) = reader.conn.execute("SELECT v FROM meta WHERE k='stream_book'").fetchone()
    routing, frames = source_frames(blob)
    samples = _sample(reader, routing, len(frames))
    classes = bytes(map(_family, range(65536)))
    result = []
    for frame, texts in zip(frames, samples, strict=True):
        book = zstandard.decompress(frame)
        result.append(_book(book, _traces(book, texts, workers), classes))
        texts.clear()
    return routing, result


def write_context(db, reader, workers):
    import _manabi_phrases as codec

    if not hasattr(codec, "pack_linked"):
        raise DataError("Rebuild the native codec for compact-serving-v10")
    routing, books = train(reader, workers)
    groups, raw = linked_blocks.train_headers(reader)
    db.execute("INSERT INTO meta SELECT * FROM old.meta WHERE k='zdict_term_blocks'")
    db.execute("INSERT INTO meta VALUES ('linked_model', ?)", (raw,))
    write_text(
        db,
        reader,
        workers,
        routing,
        books,
        retire_legacy=True,
        linked=(groups, codec.gap_load(raw)),
    )
    for table in (
        "work_blocks",
        "occurrence_blocks",
        "hot_postings",
        "term_blocks",
        "translations",
    ):
        db.execute(f"INSERT INTO {table} SELECT * FROM old.{table} ORDER BY rowid")
    write_fences(db)
    db.commit()
