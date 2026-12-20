"""Offline conversion of a v4 serving database to v5."""

from __future__ import annotations

import random
import struct
import threading
from concurrent.futures import ThreadPoolExecutor
from itertools import islice

import zstandard

from .compact_codec import BlockDecoder
from .serialization import DataError


def split_block(raw):
    count = raw[0]
    pos = 9 + 2 * count
    for _ in range(2):
        pos += 1 + count * (8 if raw[pos] else 1)
    return raw[:pos], raw[pos:]


def samples(reader, limit):
    blocks = reader.conn.execute("SELECT count(*) FROM text_blocks").fetchone()[0]
    for i in sorted(random.Random(899).sample(range(blocks), min(blocks, limit))):
        blob = reader.conn.execute(
            "SELECT zblob FROM text_blocks WHERE block_id=?", (i,)
        ).fetchone()[0]
        yield split_block(reader._dctx_text.decompress(blob))


def write_text(db, reader, workers, codebook):
    import _manabi_phrases as codec

    book = codec.load(codebook, True)
    db.execute("INSERT INTO meta VALUES ('phrase_book',?)", (zstandard.compress(codebook, 15),))
    heads = [head for head, _ in samples(reader, 36000)]
    dictionary = None
    if len(heads) >= 1024:
        dictionary = zstandard.train_dictionary(
            min(262144, sum(map(len, heads)) // 8), heads, k=64, d=8, steps=1, threads=1
        )
        db.execute("INSERT INTO meta VALUES ('zdict_heads',?)", (dictionary.as_bytes(),))
    dictionaries = {
        k: zstandard.ZstdCompressionDict(v)
        for k, v in reader.conn.execute("SELECT * FROM meta WHERE k GLOB 'zdict_text.*'")
    }
    local = threading.local()

    def batch(rows):
        if not hasattr(local, "decoder"):
            local.decoder = BlockDecoder(dictionaries, "zdict_text")
            local.packer = zstandard.ZstdCompressor(
                level=9, dict_data=dictionary, write_content_size=False, write_dict_id=False
            )
        out = []
        for key, original in rows:
            head, text = split_block(local.decoder.decompress(original))
            if not 1 <= head[0] <= 32:
                raise DataError("Unexpected sentence count")
            # A v4 selector never uses 255. Keep the smaller original when
            # phrases are a poor fit, including unusually large blocks.
            if original[0] == 255:
                raise DataError("Reserved dictionary selector")
            blob = original
            if len(text) <= 24000:
                groups = codec.encode(book, text)
                meta = local.packer.compress(head)
                if 3 + len(groups) + len(meta) < len(original):
                    blob = b"\xff" + struct.pack("<H", len(meta)) + meta + groups
            out.append((key, blob))
        return out

    cursor = reader.conn.execute("SELECT * FROM text_blocks ORDER BY block_id")
    with ThreadPoolExecutor(workers) as pool:
        batches = iter(lambda: cursor.fetchmany(128), [])
        while wave := list(islice(batches, workers * 3)):
            for rows in pool.map(batch, wave):
                db.executemany("INSERT INTO text_blocks VALUES (?,?)", rows)
    db.commit()


def gap_model(reader):
    from .compact_database import _iter_posting_chunks

    counts = [[0] * 32 for _ in range(32)]
    # Bound the sample from megabyte-scale lists.
    for (blob,) in reader.conn.execute("SELECT blob FROM hot_postings WHERE rowid%31=1"):
        for chunk in islice(_iter_posting_chunks(blob, reader._dctx_plain), 6):
            if len(chunk) < 2:
                continue
            avg = 16 * ((chunk[-1] - chunk[0]) // (len(chunk) - 1))
            for a, b in zip(chunk, chunk[1:]):
                gap = b - a
                counts[avg.bit_length() - 5][gap.bit_length() - 1] += 1
                avg += gap - (avg >> 4)
    return distribution(counts)


def distribution(counts):
    raw = bytearray()
    for row in counts:
        n = sum(row)
        running = 0
        for i, count in enumerate(row, 1):
            running += count
            end = i + 4064 * running // n if n else i * 128
            raw.extend(struct.pack("<H", end))
    return bytes(raw)


def write_postings(db, reader):
    import _manabi_phrases as codec

    from .compact_database import _parse_posting_index

    model = gap_model(reader)
    db.execute("INSERT INTO meta VALUES ('gap_model',?)", (model,))
    book = codec.gap_load(model)

    def convert(blob):
        chunked, index = _parse_posting_index(blob)
        if not chunked:
            return blob
        out = bytearray(blob[:3])
        chunks = []
        for first, off, length, zstd in index:
            data = blob[off : off + length]
            if length > 16:
                raw = reader._dctx_plain.decompress(data) if zstd else data
                packed = codec.encode_gaps(book, raw)
                if len(packed) + 1 < len(data):
                    data = b"\xa5" + packed
                    zstd = True
            out.extend(struct.pack("<II", first, len(data) * 2 + zstd))
            chunks.append(data)
        return bytes(out) + b"".join(chunks)

    db.executemany(
        "INSERT INTO hot_postings VALUES (?,?,?)",
        (
            (key, df, convert(blob))
            for key, df, blob in reader.conn.execute(
                "SELECT term,df,blob FROM hot_postings ORDER BY rowid"
            )
        ),
    )
    db.commit()


def code_lengths(weights, limit, step):
    """Raise the weight floor until all Huffman codes fit within the limit."""
    import heapq

    count = len(weights)
    floor = 1
    while True:
        tree = [(max(floor, weight), i) for i, weight in enumerate(weights)]
        heapq.heapify(tree)
        parents = []
        while len(tree) > 1:
            a, i = heapq.heappop(tree)
            b, j = heapq.heappop(tree)
            heapq.heappush(tree, (a + b, count + len(parents)))
            parents.append((i, j))
        depths = [0] * (len(parents) + count)
        for k, (i, j) in reversed(list(enumerate(parents))):
            depths[i] = depths[j] = depths[k + count] + 1
        if max(depths) <= limit:
            return depths[:count]
        floor *= step


def codes(freq):
    words = sorted(freq)
    depths = code_lengths([freq[w] for w in words], 23, 2)
    pairs = sorted(zip(depths[: len(words)], words, strict=True))
    return b"".join(
        bytes((bits, w[0]))
        if len(w) == 1 and 128 <= w[0] <= 138
        else bytes((bits, len(w) // 2)) + w
        for bits, w in pairs
    )


def train(reader, workers, *, merge=False):
    """Train a phrase vocabulary from the source. Only the resulting canonical
    codes ship in the database. SentencePiece is an offline dependency.
    """
    from collections import Counter

    texts = [text for _, text in samples(reader, 65000)]
    if len(texts) < 1000:
        # Small fixtures do not have enough text for a useful unigram model.
        freq = Counter(bytes(text[i : i + 2]) for text in texts for i in range(0, len(text), 2))
        freq[b""] = 1
        freq[b"\n\0"] += 1
        return codes(freq)
    import io

    import sentencepiece as sp

    def lines(blocks):
        for text in blocks:
            yield from text.decode("utf-16le").split("\n")

    train = [text for i, text in enumerate(texts) if i % 10]
    stream = io.BytesIO()
    sp.SentencePieceTrainer.train(
        sentence_iterator=lines(train[:22000]),
        model_writer=stream,
        vocab_size=220000,
        normalization_rule_name="identity",
        add_dummy_prefix=False,
        remove_extra_whitespaces=False,
        character_coverage=1.0,
        split_by_unicode_script=False,
        split_by_whitespace=False,
        split_by_number=False,
        seed_sentencepiece_size=2500000,
        num_threads=workers,
        hard_vocab_limit=False,
    )
    model = sp.SentencePieceProcessor(model_proto=stream.getvalue())
    if merge:
        return _merge_frequent_pairs(model, train, workers)
    counts = Counter()
    for i in range(0, min(30000, len(train)), 1000):
        for ids in model.encode(list(lines(train[i : i + 1000])), num_threads=workers):
            counts.update(ids)
    freq = {
        model.id_to_piece(i).replace("▁", " ").encode("utf-16le"): n
        for i, n in counts.items()
        if i > 2
    }
    freq[b""] = 2000
    freq[b"\n\0"] = min(30000, len(train)) * 32
    return codes(freq)


def write_phrases(db, reader, workers):
    from .work_templates import write_works

    db.execute("INSERT INTO meta SELECT * FROM old.meta WHERE k='zdict_term_blocks'")
    write_text(db, reader, workers, train(reader, workers))
    write_works(db, reader, workers)
    for table in ("term_blocks", "occurrence_blocks", "translations"):
        db.execute(f"INSERT INTO {table} SELECT * FROM old.{table}")
    write_postings(db, reader)


def _merge_frequent_pairs(model, blocks, workers):
    """Rank phrase pairs by how many bits a joint code could save.

    Use NumPy only at build time to count pairs without a Python dictionary
    of millions of tuples. The actual encoder still uses minimum-bit parsing
    and may select either individual phrase, the merged phrase or literals.
    """
    from collections import Counter

    import numpy as np

    vocab = [
        model.id_to_piece(i).replace("▁", " ").encode("utf-16le")
        for i in range(model.get_piece_size())
    ]
    chunks = []
    for i in range(0, len(blocks), 500):
        lines = [text.decode("utf-16le") for text in blocks[i : i + 500]]
        ids = model.encode(lines, num_threads=workers)
        chunks.append(np.array([n for row in ids for n in (*row, 0)], dtype=np.uint32))
    ids = np.concatenate(chunks)
    counts = np.bincount(ids, minlength=len(vocab))
    before, after = ids[:-1], ids[1:]
    valid = (before >= 3) & (after >= 3)
    pairs = (before[valid].astype(np.uint64) << 32) | after[valid]
    unique, n = np.unique(pairs, return_counts=True)
    mask = n >= 3
    keys, n = unique[mask], n[mask]
    first = keys >> 32
    second = keys & 0xFFFFFFFF
    gain = np.log2(n.astype(float) * len(pairs) / (counts[first] * counts[second]))
    order = np.lexsort((keys, n * (gain - 1.5)))[::-1]
    freq = Counter({vocab[i]: int(counts[i]) for i in range(3, len(vocab)) if counts[i]})
    merged = 0
    for index in order:
        if gain[index] <= 2:
            continue
        merged += 1
        if merged > 200000:
            break
        x, y = vocab[first[index]], vocab[second[index]]
        if x + y in freq:
            continue
        weight = min(freq[x] * 0.6, freq[y] * 0.6, int(n[index]))
        if weight > 1:
            amount = int(weight)
            freq[x + y] = amount
            freq[x] -= amount
            freq[y] -= amount
    freq[b""] = 2000
    freq[b"\n\0"] = len(blocks) * 32
    return codes(freq)
