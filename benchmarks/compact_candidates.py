"""Screen alternative layouts against a v3 database, without writing a new database."""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import zstandard

from manabi_sentence_db.compact_codec import DENSE_VERSION
from manabi_sentence_db.compact_database import (
    CompactCorpusReader,
    _decode_varints,
    _parse_posting_index,
)
from manabi_sentence_db.compact_terms import pack_terms, unpack_terms
from manabi_sentence_db.refine_compact import _families


def _ef_bytes(sids):
    # Model the low bits plus monotone unary high sequence. The first SID
    # is already in the skip directory. Charge one byte for the bit width.
    n = len(sids)
    span = sids[-1] - sids[0] + 1
    low = max(0, (span // n).bit_length() - 1)
    bits = low * n + n + ((span - 1) >> low)
    return 1 + (bits + 7) // 8


def _partition_bytes(sids, size):
    return sum(_ef_bytes(sids[i : i + size]) + (4 if i else 0) for i in range(0, len(sids), size))


def hot(reader):
    rng = random.Random(146)
    stats = Counter()
    for (blob,) in reader.conn.execute("SELECT blob FROM hot_postings ORDER BY rowid"):
        for _, offset, length, compressed in _parse_posting_index(blob)[1]:
            if rng.randrange(48):
                continue
            raw = blob[offset : offset + length]
            if compressed:
                raw = reader._dctx_plain.decompress(raw)
            sids = _decode_varints(raw)
            full = _ef_bytes(sids)
            partitioned = min(full, _partition_bytes(sids, 128), _partition_bytes(sids, 512))
            bitmap = (sids[-1] - sids[0] + 8) // 8
            # Optimistic model only. No additional select/skip data included.
            stats.update(
                chunks=1,
                sids=len(sids),
                current=length,
                ef=full,
                partitioned=partitioned,
                adaptive=min(length, partitioned + 2, bitmap + 2),
            )
    return stats


def _score(train, test, size, level):
    dictionary = zstandard.train_dictionary(
        min(size, sum(map(len, train)) // 5), train, k=64, d=8, steps=1, threads=1
    )
    dictionary.precompute_compress(level)
    enc = zstandard.ZstdCompressor(level=level, dict_data=dictionary)
    dec = zstandard.ZstdDecompressor(dict_data=dictionary)
    total = 0
    for sample in test:
        blob = enc.compress(sample)
        if dec.decompress(blob) != sample:
            raise ValueError("Dictionary round trip failed")
        total += len(blob)
    return {"frames": total, "dictionary": len(dictionary.as_bytes())}


def cold(reader):
    rows = []
    for i, (key, blob) in enumerate(
        reader.conn.execute("SELECT first_term,zblob FROM term_blocks ORDER BY first_term")
    ):
        if i % 20 != 5:
            continue
        raw = reader._dctx_terms.decompress(blob)
        packed = pack_terms(key, raw)
        if unpack_terms(key, packed) != raw:
            raise ValueError("Cold block did not round trip")
        rows.append((len(blob), packed))
    random.Random(141).shuffle(rows)
    n = len(rows) // 6
    if len(rows) < 128:
        return {"skipped": "too few term blocks"}
    return {
        "held_out": n,
        "current": sum(x for x, _ in rows[:n]),
        "front_coded": _score([v for _, v in rows[n:]], [v for _, v in rows[:n]], 2 << 20, 15),
    }


def text(reader):
    rng = random.Random(146)
    groups = _families(reader, "text_blocks")
    samples = defaultdict(list)
    count = reader.conn.execute("SELECT count(*) FROM text_blocks").fetchone()[0]
    for i in sorted(rng.sample(range(count), min(count, 36000))):
        blob = reader.conn.execute(
            "SELECT zblob FROM text_blocks WHERE block_id=?", (i,)
        ).fetchone()[0]
        raw = reader._dctx_text.decompress(blob)
        samples[groups[raw[9]]].append((len(blob), raw))
    results = {}
    for family, rows in samples.items():
        if len(rows) < 128:
            continue
        rng.shuffle(rows)
        n = len(rows) // 10
        results[family] = {
            "held_out": n,
            "current": sum(x for x, _ in rows[:n]),
            **{
                str(size): _score([v for _, v in rows[n:]], [v for _, v in rows[:n]], size, 16)
                for size in (384 << 10, 2 << 20, 3 << 20)
            },
        }
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    args = parser.parse_args()
    with CompactCorpusReader(args.database) as reader:
        if reader.summary["schema_version"] != DENSE_VERSION:
            parser.error("expected a v3 file")
        print(
            json.dumps(
                {"hot_model": hot(reader), "cold": cold(reader), "text": text(reader)}, indent=2
            )
        )
