"""Offline v9 training and verified text conversion from grouped v8."""

import struct
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from threading import local

import zstandard

from .pack_phrases import split_block
from .serialization import DataError
from .stream_codec import StreamDecoder, _short_groups


def write_text(db, reader, workers, routing, books, *, retire_legacy=False, linked=None):
    import _manabi_phrases as codec

    from .linked_blocks import rewrite

    # Store each decoder separately to avoid inflating all codebooks at
    # once when a serving process first opens the immutable generation.
    if linked:
        encoded = b"\0MC" + routing
        db.executemany(
            "INSERT INTO meta VALUES (?,?)",
            ((f"context_book.{i}", zstandard.compress(book, 15)) for i, book in enumerate(books)),
        )
    else:
        encoded = bytearray(b"\0M9" + routing)
        for book in books:
            blob = zstandard.compress(book, 15)
            encoded.extend(struct.pack("<I", len(blob)))
            encoded.extend(blob)
    db.execute("UPDATE meta SET v=? WHERE k='stream_book'", (encoded,))
    encoders = [codec.load(book, True) for book in books]
    state = local()

    def batch(rows):
        if not hasattr(state, "old"):
            state.old = StreamDecoder(reader._models)
            state.heads = zstandard.ZstdCompressor(
                level=9,
                dict_data=reader._models.get("zdict_heads"),
                write_content_size=False,
                write_dict_id=False,
            )
        out = []
        for key, original in rows:
            raw = state.old.decompress(original)
            head, text = split_block(raw)
            result = original
            if head[0] == 32 and len(text) <= 24000:
                book = encoders[routing[head[9]]]
                short = _short_groups(codec.encode(book, text))
                if short:
                    if original[0] == 254:
                        end = (
                            2 + original[1]
                            if original[1]
                            else 5 + int.from_bytes(original[3:5], "little")
                        )
                        prefix = original[:end]
                    else:
                        packed = codec.pack_header(state.old.model, head)
                        if packed is not None and len(packed) < 252:
                            prefix = bytes([254, len(packed) + 4, head[9]]) + head[1:4] + packed
                        else:
                            meta = state.heads.compress(head)
                            prefix = struct.pack("<BBBH", 254, 0, head[9], len(meta)) + meta
                    if original[0] == 254 or len(prefix) + len(short) < len(original):
                        decoded = b"\n\0".join(codec.decode(book, short, i) for i in range(4))
                        if decoded != text:
                            raise DataError(f"Text mismatch in block {key}")
                        result = prefix + short
            # A full old stream can exceed the 12-bit restart directory
            # under a new book. Never interpret it using the wrong decoder.
            if result is original and (
                original[0] == 254 or (retire_legacy and original[0] == 255)
            ):
                result = b"\0" + zstandard.compress(raw, 12)
            if linked:
                result = rewrite(state.old, result, *linked)
            out.append((key, result))
        return out

    cursor = reader.conn.execute("SELECT * FROM text_blocks ORDER BY block_id")
    with ThreadPoolExecutor(workers) as pool:
        batches = iter(lambda: cursor.fetchmany(256), [])
        while wave := list(islice(batches, workers * 3)):
            for rows in pool.map(batch, wave):
                db.executemany("INSERT INTO text_blocks VALUES (?,?)", rows)
    if retire_legacy:
        # No v5 frames remain. Keep a minimal valid book for older v9 readers.
        from .pack_phrases import codes

        minimal = codes({b"": 1, b"\n\0": 1})
        db.execute("UPDATE meta SET v=? WHERE k='phrase_book'", (zstandard.compress(minimal),))
    db.commit()


def write_citations(db, reader):
    import _manabi_phrases as codec

    from .pack_phrases import distribution

    freq = [[0] * 32 for _ in range(32)]
    for (blob,) in reader.conn.execute("SELECT zblob FROM occurrence_blocks WHERE block_id%67=3"):
        raw = reader._dctx_plain.decompress(blob)
        try:
            events = codec.citation_events(reader._models["streams"], raw)
        except ValueError:
            continue
        if events:
            for context, symbol in struct.iter_unpack("BB", events):
                freq[context][symbol] += 1
    data = distribution(freq)
    model = codec.gap_load(data)
    db.execute("INSERT INTO meta VALUES ('citation_model',?)", (data,))

    def convert(blob):
        raw = reader._dctx_plain.decompress(blob)
        try:
            packed = codec.pack_citations(model, raw)
        except ValueError:
            # Legacy work IDs and ordinals may exceed the 31-bit predictors.
            return blob
        if not packed or len(packed) + 1 >= len(blob):
            return blob
        if codec.unpack_citations(model, packed) != raw:
            raise DataError("Additional citation roundtrip failed")
        return b"\x09" + packed

    db.executemany(
        "INSERT INTO occurrence_blocks VALUES (?,?)",
        (
            (i, convert(blob))
            for i, blob in reader.conn.execute("SELECT * FROM occurrence_blocks ORDER BY block_id")
        ),
    )
    db.commit()


def write_works(db, reader):
    import json

    from .serialization import canonical_json
    from .work_templates import restore

    dictionary = reader._models.get("zdict_work_blocks.130")
    encoder = zstandard.ZstdCompressor(level=15, dict_data=dictionary)
    templates = reader._models["templates"]

    def convert(line):
        if not line.startswith(b"[") or b"Wikipedia contributors, '" not in line:
            return line
        row = json.loads(line)
        if len(row) == 13:
            short = b"T" + canonical_json(row[:8])
            if restore(short, templates) == line:
                return short
        return line

    def work(blob):
        if blob[0] not in (2, 130) or dictionary is None:
            return blob
        raw = reader._dctx_work.decompress(blob)
        if b"Wikipedia contributors, '" not in raw:
            return blob
        data = b"\n".join(map(convert, raw.split(b"\n")))
        if data != raw:
            packed = b"\x82" + encoder.compress(data)
            if len(packed) < len(blob):
                return packed
        return blob

    db.executemany(
        "INSERT INTO work_blocks VALUES (?,?)",
        (
            (i, work(blob))
            for i, blob in reader.conn.execute("SELECT * FROM work_blocks ORDER BY block_id")
        ),
    )
    db.commit()


def write_postings(db, reader):
    """Refit the gap model to group numbers, leaving the skip ranges unchanged."""
    import _manabi_phrases as codec

    from .compact_database import _encode_varints, _iter_posting_chunks, _parse_posting_index
    from .grouped_index import _HEADER, split
    from .pack_phrases import distribution
    from .stream_codec import _packed_rows

    old = reader._dctx_postings
    counts = [[0] * 32 for _ in range(32)]
    for (blob,) in reader.conn.execute(
        "SELECT blob FROM hot_postings WHERE rowid%163=3 AND substr(term,1,1)!='_'"
    ):
        for part in split(blob)[:2]:
            if not part:
                continue
            for chunk in _iter_posting_chunks(part, old):
                if len(chunk) < 2:
                    continue
                avg = 16 * ((chunk[-1] - chunk[0]) // (len(chunk) - 1))
                for a, b in zip(chunk, chunk[1:]):
                    gap = b - a
                    counts[avg.bit_length() - 5][gap.bit_length() - 1] += 1
                    avg += gap - (avg >> 4)
    data = distribution(counts)
    model = codec.gap_load(data)
    db.execute("UPDATE meta SET v=? WHERE k='gap_model'", (data,))

    def transcode(blob):
        chunked, offsets = _parse_posting_index(blob)
        if not chunked:
            return blob
        directory = bytearray(blob[:3])
        out = bytearray()
        for first, pos, n, compressed in offsets:
            frame = blob[pos : pos + n]
            if compressed and frame[0] == 0xA5:
                ids = codec.decode_gaps(old.book, frame[1:], first, 4096)
                frame = b"\xa5" + codec.encode_gaps(model, _encode_varints(ids))
                if codec.decode_gaps(model, frame[1:], first, 4096) != ids:
                    raise DataError("Grouped posting roundtrip failed")
            directory.extend(struct.pack("<II", first, 2 * len(frame) + compressed))
            out.extend(frame)
        return bytes(directory + out)

    def convert(blob):
        head, tail, shift, cut = split(blob)
        head = transcode(head)
        if not tail:
            return head
        return _HEADER.pack(2, shift, cut, len(head)) + head + transcode(tail)

    rows = [
        (k, df, convert(blob))
        for k, df, blob in reader.conn.execute("SELECT * FROM hot_postings ORDER BY rowid")
    ]
    db.executemany("INSERT INTO hot_postings VALUES (?,?,?)", _packed_rows(rows))
    db.commit()


def _vocabulary(book):
    pos = 0
    while pos < len(book):
        if pos + 2 > len(book):
            raise DataError("Truncated phrase table")
        bits, size = book[pos : pos + 2]
        pos += 2
        if size >= 128:
            yield bytes([size]), bits
        else:
            end = pos + 2 * size
            if end > len(book):
                raise DataError("Truncated phrase")
            yield book[pos:end], bits
            pos = end


def train(reader, workers):
    """Fit the code lengths on a deterministic sample of v8 blocks."""
    import random
    from collections import Counter, defaultdict

    import _manabi_phrases as codec

    from .pack_phrases import codes

    if not hasattr(codec, "unpack_citations"):
        raise DataError("Rebuild the native codec for compact-serving-v9")
    # The one-byte keys name copy lengths. Ordinary UTF-16LE phrases
    # always have even byte counts. The seed gives copies about 5% mass.
    original = reader.conn.execute("SELECT v FROM meta WHERE k='stream_book'").fetchone()[0]
    weights = {key: 1 << (23 - bits) for key, bits in _vocabulary(zstandard.decompress(original))}
    for i, weight in enumerate(
        (140000, 95000, 65000, 40000, 28000, 20000, 14000, 11000, 25000, 10000, 2000)
    ):
        weights[bytes([128 + i])] = weight
    seed = codes(weights)
    del weights
    model = codec.load(seed, True)
    words = [key for key, bits in _vocabulary(seed)]
    families = {"kokkai-giji-ja": 1, "kaken-ja": 2, "wikipedia-ja": 3}
    routing = bytes(families.get(reader.source_id_by_num.get(i), 0) for i in range(256))
    total = reader.conn.execute("SELECT count(*) FROM text_blocks").fetchone()[0]
    keys = sorted(random.Random(512).sample(range(total), min(105000, total)))
    local_state = local()

    def samples():
        for i, key in enumerate(keys):
            if i % 10 == 0 and total >= 1000:
                continue  # hold out one in ten for size experiments
            yield reader.conn.execute(
                "SELECT zblob FROM text_blocks WHERE block_id=?", (key,)
            ).fetchone()[0]

    def gather(batch):
        if not hasattr(local_state, "decoder"):
            local_state.decoder = StreamDecoder(reader._models)
        found = defaultdict(Counter)
        for blob in batch:
            head, text = split_block(local_state.decoder.decompress(blob))
            if len(text) <= 24000:
                tokens = codec.phrase_tokens(model, text)
                found[routing[head[9]]].update(memoryview(tokens).cast("I"))
        return found

    counts = defaultdict(Counter)
    with ThreadPoolExecutor(workers) as pool:
        seq = samples()
        batches = iter(lambda: list(islice(seq, 256)), [])
        while wave := list(islice(batches, workers * 3)):
            for parts in pool.map(gather, wave):
                for family, histogram in parts.items():
                    counts[family].update(histogram)
    books = []
    # Always include literal, copy and single-unit symbols. Discard rare
    # longer phrases to bound the size of the serving tables.
    for family in range(max(routing) + 1):
        histogram = counts[family]
        freq = {words[i]: n for i, n in histogram.items() if n >= 3 or len(words[i]) <= 2}
        for word in words:
            if len(word) <= 2:
                freq.setdefault(word, 1)
        books.append(codes(freq))
    return routing, books


def write_local(db, reader, workers):
    from .grouped_index import write_fences

    db.execute("INSERT INTO meta SELECT * FROM old.meta WHERE k='zdict_term_blocks'")
    write_text(db, reader, workers, *train(reader, workers))
    write_works(db, reader)
    write_citations(db, reader)
    write_postings(db, reader)
    for table in ("term_blocks", "translations"):
        db.execute(f"INSERT INTO {table} SELECT * FROM old.{table} ORDER BY rowid")
    write_fences(db)
    db.commit()
