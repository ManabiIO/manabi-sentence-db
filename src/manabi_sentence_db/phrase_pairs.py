"""Offline v9-to-v9 phrase mining. The serving format and restart sizes stay fixed."""

import math
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import islice, pairwise

import zstandard

from .grouped_index import write_fences
from .local_phrases import _vocabulary, write_text
from .pack_phrases import codes, split_block
from .phrase_codec import source_frames


def _sample(reader, routing, families):
    total = reader.conn.execute("SELECT count(*) FROM text_blocks").fetchone()[0]
    ids = sorted(random.Random(512).sample(range(total), min(105000, total)))
    texts = [[] for _ in range(families)]
    for i, key in enumerate(ids):
        if i % 10 == 0 and total >= 1000:
            continue  # Keep the v9 evaluation set out of both training passes.
        (blob,) = reader.conn.execute(
            "SELECT zblob FROM text_blocks WHERE block_id=?", (key,)
        ).fetchone()
        head, text = split_block(reader._dctx_text.decompress(blob))
        if len(text) <= 24000:
            texts[routing[head[9]]].append(text)
    return texts


def _traces(book, texts, workers):
    import _manabi_phrases as codec

    encoder = codec.load(book, True)

    def parse(text):
        return codec.phrase_tokens(encoder, text)

    with ThreadPoolExecutor(workers) as pool:
        it = iter(texts)
        while batch := list(islice(it, 512)):
            for data in pool.map(parse, batch):
                yield memoryview(data).cast("I")


def _expand(book, texts, workers):
    words = [word for word, _ in _vocabulary(book)]
    counts = Counter()
    # Screen out the millions of singletons before allocating Python
    # counters. Hash collisions only admit more pairs to the exact pass.
    traces = list(_traces(book, texts, workers))
    mask = (1 << 25) - 1
    buckets = bytearray(mask + 1)
    for ids in traces:
        counts.update(ids)
        for a, b in pairwise(ids):
            slot = ((a * 2654435761) ^ b) & mask
            if buckets[slot] < 5:
                buckets[slot] += 1
    pairs = Counter()
    for ids in traces:
        # Token IDs fit in 23 bits. Avoid a Python tuple per distinct pair.
        pairs.update(
            (a << 24) | b for a, b in pairwise(ids) if buckets[((a * 2654435761) ^ b) & mask] >= 5
        )
    del traces, buckets
    total = counts.total()
    freq = {w: max(1, counts[i]) for i, w in enumerate(words)}
    candidates = {}
    for key, n in pairs.items():
        if n < 5:
            continue
        i, j = key >> 24, key & 0xFFFFFF
        if len(words[i]) <= 1 or len(words[j]) <= 1:
            continue  # Literal escapes and copy commands carry variable payloads.
        # Approximate the bit saving over independent codes, allowing for
        # the cost of changing both marginal distributions after a merge.
        score = n * (math.log2(total * n / (counts[i] * counts[j])) - 1.5)
        if score < 4:
            continue
        word = words[i] + words[j]
        if len(word) <= 254 and word not in freq:
            candidates[word] = score, n
    del pairs
    freq = {w: n for w, n in freq.items() if n >= 3 or len(w) <= 2}
    for w in sorted(candidates, key=lambda w: -candidates[w][0])[:300000]:
        freq[w] = candidates[w][1]
    return codes(freq)


def _refit(book, texts, workers):
    if not texts:
        return book
    expanded = _expand(book, texts, workers)
    # The candidate pass can count overlapping pairs or pairs across an
    # eight-row restart. Only actual minimum-cost parses earn final weight.
    counts = Counter()
    for ids in _traces(expanded, texts, workers):
        counts.update(ids)
    return codes(
        {
            w: max(1, counts[i])
            for i, (w, _) in enumerate(_vocabulary(expanded))
            if counts[i] >= 3 or len(w) <= 2
        }
    )


def train_pairs(reader, workers):
    (data,) = reader.conn.execute("SELECT v FROM meta WHERE k='stream_book'").fetchone()
    routing, frames = source_frames(data)
    books = [zstandard.decompress(frame) for frame in frames]
    del data, frames
    samples = _sample(reader, routing, len(books))
    for i, book in enumerate(books):
        books[i] = _refit(book, samples[i], workers)
        samples[i].clear()
    return routing, books


def write_pairs(db, reader, workers):
    routing, books = train_pairs(reader, workers)
    db.execute("INSERT INTO meta SELECT * FROM old.meta WHERE k='zdict_term_blocks'")
    write_text(db, reader, workers, routing, books, retire_legacy=True)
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
