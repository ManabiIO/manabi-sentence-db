"""Check every served record in a compact v3 through v7 repack against its v2 input."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from manabi_sentence_db.compact_codec import (
    DENSE_VERSION,
    OCCURRENCE_BLOCK_SIZE,
    REFINED_VERSION,
    REFINED_WORK_SIZE,
    DenseBlock,
    occurrence_pairs,
)
from manabi_sentence_db.compact_database import (
    FLAG_HAS_MULTI,
    SCHEMA_VERSION,
    TEXT_BLOCK_SIZE,
    CompactCorpusReader,
    _iter_posting_chunks,
    _unpack_text_block,
)
from manabi_sentence_db.compact_terms import unpack_terms
from manabi_sentence_db.phrase_codec import PHRASE_VERSION
from manabi_sentence_db.resident_index import RESIDENT_VERSION
from manabi_sentence_db.serialization import DataError
from manabi_sentence_db.stream_codec import STREAM_VERSION
from manabi_sentence_db.work_templates import restore


def _check_span(args):
    before, after, lo, hi = args
    first, end = lo * TEXT_BLOCK_SIZE, hi * TEXT_BLOCK_SIZE
    with CompactCorpusReader(before) as a, CompactCorpusReader(after, preload_index=False) as b:
        sql = a.conn.execute
        starts = iter(
            sql(
                "SELECT start_sid,work_num FROM work_starts WHERE start_sid>=? AND start_sid<? "
                "ORDER BY start_sid",
                (first, end),
            )
        )
        next_start, next_work = next(starts, (end, None))
        active = None
        if next_start > first:
            active = sql(
                "SELECT work_num FROM work_starts WHERE start_sid<? "
                "ORDER BY start_sid DESC LIMIT 1",
                (first,),
            ).fetchone()[0]
        extras = iter(
            sql(
                "SELECT sid,zblob FROM multi_occurrences WHERE sid>=? AND sid<? ORDER BY sid",
                (first, end),
            )
        )
        next_extra, payload = next(extras, (end, None))
        statement = (
            "SELECT block_id,zblob FROM text_blocks WHERE block_id>=? AND block_id<? "
            "ORDER BY block_id"
        )
        rows_a = sql(statement, (lo, hi))
        rows_b = b.conn.execute(statement, (lo, hi))
        raw = b""
        current = None
        count = extra_count = 0
        for expected, (bid, old), (new_bid, new) in zip(range(lo, hi), rows_a, rows_b, strict=True):
            if expected != bid or new_bid != bid:
                raise DataError(f"Block identity mismatch at {expected}")
            original = _unpack_text_block(a._dctx_text.decompress(old))
            dense = DenseBlock(b._dctx_text.decompress(new))
            if len(original) != len(dense):
                raise DataError(f"Block length mismatch at {bid}")
            count += len(original)
            for slot, (source, flags, ordinal, text) in enumerate(original):
                sid = bid * TEXT_BLOCK_SIZE + slot
                if sid == next_start:
                    active = next_work
                    next_start, next_work = next(starts, (end, None))
                flags &= ~FLAG_HAS_MULTI
                if sid == next_extra:
                    flags |= FLAG_HAS_MULTI
                    block, offset = divmod(sid, OCCURRENCE_BLOCK_SIZE)
                    if block != current:
                        row = b.conn.execute(
                            "SELECT zblob FROM occurrence_blocks WHERE block_id=?", (block,)
                        ).fetchone()
                        raw = b._dctx_plain.decompress(row[0])
                        current = block
                    pairs = occurrence_pairs(raw, offset)
                    if [list(p) for p in pairs] != json.loads(a._dctx_plain.decompress(payload)):
                        raise DataError(f"Extra citations differ at {sid}")
                    extra_count += len(pairs)
                    next_extra, payload = next(extras, (end, None))
                if dense[slot] != (source, flags, ordinal, text) or dense.work_num(slot) != active:
                    raise DataError(f"Sentence or work differs at {sid}")
        if next_extra != end or next_start != end:
            raise DataError("Trailing citation in input")
        return count, extra_count


def _work_rows(rows, reader):
    def expand(blob):
        raw = reader._dctx_work.decompress(blob)
        if reader._phrases and blob[0] >= 128:
            return b"\n".join(restore(line, reader._templates) for line in raw.split(b"\n"))
        return raw

    # Reconstruct the v2 groups of 64 from consecutive v4 groups of 32.
    it = iter(rows)
    for expected, (key, blob) in enumerate(it):
        if key != 2 * expected:
            raise DataError("Missing first half of work block")
        first = expand(blob)
        second = next(it, None)
        if second is not None:
            if second[0] != key + 1 or first.count(b"\n") != REFINED_WORK_SIZE - 1:
                raise DataError("Incorrect work block boundary")
            first += b"\n" + expand(second[1])
        yield expected, first


def _compare_tables(a, b):
    for table, key, decoder in (
        ("licenses", "license_num", None),
        ("sources", "source_num", None),
        ("translations", "sid", "_dctx_tr"),
        ("work_blocks", "block_id", "_dctx_work"),
        ("term_blocks", "first_term", "_dctx_terms"),
        ("hot_postings", "term", None),
    ):
        statement = f"SELECT * FROM {table} ORDER BY {key}"
        rows = 0
        paired_works = b._refined and table == "work_blocks"
        candidate = b.conn.execute(statement)
        if paired_works:
            candidate = _work_rows(candidate, b)
        for left, right in zip(a.conn.execute(statement), candidate, strict=True):
            if decoder:
                left = left[0], getattr(a, decoder).decompress(left[1])
                if not paired_works:
                    right = right[0], getattr(b, decoder).decompress(right[1])
                if table == "term_blocks" and b._refined:
                    right = right[0], unpack_terms(*right)
            if table == "hot_postings" and b._phrases and left[:2] == right[:2]:
                original = _iter_posting_chunks(left[2], a._dctx_postings)
                if b._resident:
                    count, payload = b._hot[right[0]]
                    if count != right[1]:
                        raise DataError(f"Rebuilt term frequency differs at {left[0]!r}")
                else:
                    payload = right[2]
                converted = _iter_posting_chunks(payload, b._dctx_postings)
                for old, new in zip(original, converted, strict=True):
                    if old != new:
                        raise DataError(f"Posting mismatch at {left[0]!r}")
                rows += 1
                continue
            if left != right:
                raise DataError(f"Mismatch in {table} at {left[0]!r}")
            rows += 1
        print(f"{table}: {rows:,} rows match", flush=True)


def verify(before, after, workers):
    with CompactCorpusReader(before) as a, CompactCorpusReader(after) as b:
        version = b.summary.get("schema_version")
        expected = dict(a.summary, schema_version=version)
        if b._refined:
            expected["work_block_size"] = REFINED_WORK_SIZE
        if (
            a.summary["schema_version"] != SCHEMA_VERSION
            or version not in (DENSE_VERSION, REFINED_VERSION, PHRASE_VERSION, STREAM_VERSION, RESIDENT_VERSION)
            or b.summary != expected
        ):
            raise DataError("Unexpected versions or corpus metadata")
        counts = a.summary["counts"]
        blocks = (counts["sentences"] + TEXT_BLOCK_SIZE - 1) // TEXT_BLOCK_SIZE
        span = (blocks + workers - 1) // workers
        tasks = [(before, after, lo, min(lo + span, blocks)) for lo in range(0, blocks, span)]
        with ProcessPoolExecutor(workers) as pool:
            totals = list(pool.map(_check_span, tasks))
        if (
            sum(n for n, _ in totals) != counts["sentences"]
            or sum(n for _, n in totals) != counts["multi_occurrences"]
        ):
            raise DataError("Sentence or citation counts differ")
        print(
            f"{counts['sentences']:,} sentences and {counts['multi_occurrences']:,} "
            "extra occurrences match",
            flush=True,
        )
        _compare_tables(a, b)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--workers", type=int, default=2)
    verify(**vars(parser.parse_args()))
