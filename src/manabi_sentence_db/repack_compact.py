"""Repack an immutable zstd-postings bundle (v2 through v10)."""

from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import random
import sqlite3
import tempfile
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from itertools import islice
from pathlib import Path

import zstandard

from .compact_codec import (
    DENSE_VERSION,
    OCCURRENCE_BLOCK_SIZE,
    REFINED_VERSION,
    REFINED_WORK_SIZE,
    pack_block,
    pack_occurrences,
    pack_pairs,
)
from .compact_database import (
    FLAG_HAS_EN,
    FLAG_HAS_MULTI,
    SCHEMA_VERSION,
    TEXT_BLOCK_SIZE,
    CompactCorpusReader,
    _unpack_text_block,
    verify_compact_database,
)
from .grouped_index import CONTEXT_VERSION, GROUPED_VERSION, LOCAL_VERSION, write_grouped
from .phrase_codec import PHRASE_VERSION
from .resident_index import RESIDENT_VERSION, write_resident
from .serialization import DataError, canonical_json
from .stream_codec import STREAM_VERSION

_BATCH = 512
_DICT_BYTES = 4 * 1024**2


def _dictionary(reader: CompactCorpusReader, blocks: int) -> bytes:
    # Sample across all archives. The first few thousand rows of this corpus
    # are dialogue, unrepresentative of its long tail of scientific prose.
    if blocks < 64:
        return b""
    samples = []
    for bid in sorted(random.Random(0).sample(range(blocks), min(12000, blocks))):
        entries = reader._read_text_block(bid)
        samples.append("\n".join(row[3] for row in entries).encode("utf-16le"))
    size = min(_DICT_BYTES, sum(map(len, samples)) // 10)
    if size < 4096:
        return b""
    return zstandard.train_dictionary(size, samples, k=64, d=8, steps=1, threads=1).as_bytes()


def _identity(path: Path) -> tuple[int, ...]:
    st = path.stat()
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


class _Encoder:
    def __init__(self, path: Path, identity: tuple, dictionary: bytes, level: int):
        self.reader = CompactCorpusReader(path, text_cache_blocks=0)
        if _identity(path) != identity:
            raise DataError("Input changed while opening repack worker")
        zdict = zstandard.ZstdCompressionDict(dictionary) if dictionary else None
        if zdict:
            zdict.precompute_compress(level)
        self.occurrences = zstandard.ZstdCompressor(level=6)
        self.compressor = zstandard.ZstdCompressor(level=level, dict_data=zdict)

    def encode(self, span: tuple[int, int]):
        first, end = span
        lo, hi = first * TEXT_BLOCK_SIZE, end * TEXT_BLOCK_SIZE
        sql = self.reader.conn.execute
        work = sql(
            "SELECT work_num FROM work_starts WHERE start_sid <= ? ORDER BY start_sid DESC LIMIT 1",
            (lo,),
        ).fetchone()
        if work is None:
            raise DataError(f"No primary work for sentence {lo}")
        work_num = work[0]
        starts = dict(
            sql(
                "SELECT start_sid,work_num FROM work_starts WHERE start_sid > ? AND start_sid < ?",
                (lo, hi),
            )
        )
        translated = {
            r[0] for r in sql("SELECT sid FROM translations WHERE sid >= ? AND sid < ?", (lo, hi))
        }
        extra = {
            sid: pack_pairs(json.loads(self.reader._dctx_plain.decompress(blob)))
            for sid, blob in sql(
                "SELECT sid,zblob FROM multi_occurrences WHERE sid >= ? AND sid < ? ORDER BY sid",
                (lo, hi),
            )
        }
        blocks = []
        count = self.reader.summary["counts"]["sentences"]
        for bid, blob in sql(
            "SELECT block_id,zblob FROM text_blocks WHERE block_id >= ? AND block_id < ? "
            "ORDER BY block_id",
            span,
        ):
            entries = _unpack_text_block(self.reader._dctx_text.decompress(blob))
            if len(entries) != min(TEXT_BLOCK_SIZE, count - bid * TEXT_BLOCK_SIZE):
                raise DataError(f"Bad sentence count in block {bid}")
            works = []
            for i, (source, flags, ordinal, text) in enumerate(entries):
                sid = bid * TEXT_BLOCK_SIZE + i
                work_num = starts.get(sid, work_num)
                works.append(work_num)
                flags &= ~(FLAG_HAS_EN | FLAG_HAS_MULTI)
                if sid in extra:
                    flags |= FLAG_HAS_MULTI
                if sid in translated:
                    flags |= FLAG_HAS_EN
                entries[i] = source, flags, ordinal, text
            blocks.append((bid, self.compressor.compress(pack_block(entries, works))))
        if len(blocks) != end - first:
            raise DataError("Missing input text block")
        return blocks, [
            (bid, self.occurrences.compress(raw)) for bid, raw in pack_occurrences(extra)
        ]


def _init_worker(*args):
    global _worker
    _worker = _Encoder(*args)


def _encode(span):
    return _worker.encode(span)


def _payload_dict(reader, table, key):
    # Sample at most 24 MiB across the table in its natural key order.
    count = reader.conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    if count < 128:
        return b""
    stride = max(1, count // (1400 if table == "work_blocks" else 12000))
    samples = []
    total = 0
    for i, (blob,) in enumerate(reader.conn.execute(f"SELECT zblob FROM {table} ORDER BY {key}")):
        if i % stride:
            continue
        raw = reader._dctx_plain.decompress(blob)
        if len(raw) > 65536:
            raw = raw[:65536]
        samples.append(raw)
        total += len(raw)
        if total >= 24 * 1024**2:
            break
    if total < 40960 or len(samples) < 64:
        return b""
    return zstandard.train_dictionary(
        min(total // 10, 2 * 1024**2), samples, k=64, d=8, steps=1, threads=1
    ).as_bytes()


def _init_payload(dictionary):
    global _decode, _compress
    di = zstandard.ZstdCompressionDict(dictionary)
    di.precompute_compress(12)
    _decode = zstandard.ZstdDecompressor().decompress
    _compress = zstandard.ZstdCompressor(level=12, dict_data=di).compress


def _recompress(rows):
    return [(key, _compress(_decode(blob))) for key, blob in rows]


def _copy_payloads(db, reader, workers):
    for table, key in (("work_blocks", "block_id"), ("term_blocks", "first_term")):
        insert = f"INSERT INTO {table} VALUES (?,?)"
        dictionary = _payload_dict(reader, table, key)
        if not dictionary:
            db.execute(f"INSERT INTO {table} SELECT * FROM old.{table}")
            continue
        db.execute("INSERT INTO meta VALUES (?,?)", ("zdict_" + table, dictionary))
        cursor = reader.conn.execute(f"SELECT {key}, zblob FROM {table} ORDER BY {key}")
        with ProcessPoolExecutor(
            workers,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=_init_payload,
            initargs=(dictionary,),
        ) as pool:
            batches = iter(lambda: cursor.fetchmany(256), [])
            while wave := list(islice(batches, workers * 3)):
                for batch in pool.map(_recompress, wave):
                    db.executemany(insert, batch)


def _prepare_output(db, reader, version, *, lean=False):
    refined = version in (
        REFINED_VERSION,
        PHRASE_VERSION,
        STREAM_VERSION,
        RESIDENT_VERSION,
        GROUPED_VERSION,
        LOCAL_VERSION,
        CONTEXT_VERSION,
    )
    user_version = {
        DENSE_VERSION: 103,
        REFINED_VERSION: 104,
        PHRASE_VERSION: 105,
        STREAM_VERSION: 106,
        RESIDENT_VERSION: 107,
        GROUPED_VERSION: 108,
        LOCAL_VERSION: 109,
        CONTEXT_VERSION: 110,
    }[version]
    db.executescript(f"""
        PRAGMA page_size=32768;
        PRAGMA user_version={user_version};
        PRAGMA journal_mode=OFF;
        PRAGMA synchronous=OFF;
        CREATE TABLE meta(k TEXT PRIMARY KEY,v BLOB NOT NULL) WITHOUT ROWID;
        CREATE TABLE text_blocks(block_id INTEGER PRIMARY KEY,zblob BLOB NOT NULL);
        CREATE TABLE occurrence_blocks(block_id INTEGER PRIMARY KEY,zblob BLOB NOT NULL);
        CREATE TABLE work_blocks(block_id INTEGER PRIMARY KEY,zblob BLOB NOT NULL);
        CREATE TABLE translations(sid INTEGER PRIMARY KEY,zblob BLOB NOT NULL);
        CREATE TABLE hot_postings(term TEXT UNIQUE NOT NULL,df INTEGER NOT NULL,blob BLOB NOT NULL);
        CREATE TABLE term_blocks(first_term TEXT {"NOT NULL" if version in (GROUPED_VERSION, LOCAL_VERSION, CONTEXT_VERSION) else "PRIMARY KEY"},zblob BLOB NOT NULL)
            {"" if refined else "WITHOUT ROWID"};
    """)
    db.execute("ATTACH DATABASE ? AS old", (reader.path.as_uri() + "?mode=ro&immutable=1",))
    db.execute("CREATE TABLE licenses AS SELECT * FROM old.licenses")
    db.execute("CREATE TABLE sources AS SELECT * FROM old.sources")
    if lean and version == LOCAL_VERSION:
        db.execute(
            "INSERT INTO meta SELECT * FROM old.meta WHERE k NOT GLOB 'zdict_text.*' "
            "AND k NOT IN ('zdict_keys','zdict_term_blocks')"
        )
    elif lean:
        db.execute(
            "INSERT INTO meta SELECT * FROM old.meta WHERE k NOT GLOB 'zdict_text.*' "
            "AND k NOT GLOB 'zdict_work_blocks.*'"
        )
    else:
        db.execute(
            "INSERT INTO meta SELECT * FROM old.meta WHERE k NOT IN "
            "('zdict_text', 'zdict_work_blocks', 'zdict_term_blocks')"
        )
    summary = dict(reader.summary, schema_version=version)
    if refined:
        summary["work_block_size"] = REFINED_WORK_SIZE
    db.executemany(
        "INSERT OR REPLACE INTO meta VALUES (?,?)",
        [
            ("schema_version", version.encode()),
            ("summary_json", canonical_json(summary)),
            ("flag_has_en_exact", b"1"),
        ],
    )


def _write(db, reader, identity, workers, level):
    summary = reader.summary
    if (
        summary["schema_version"] != SCHEMA_VERSION
        or summary["fts_mode"] != "zstd-postings"
        or summary["text_block_size"] != TEXT_BLOCK_SIZE
    ):
        raise DataError("Expected compact-serving-v2 with zstd-postings")
    count = summary["counts"]["sentences"]
    blocks = (count + TEXT_BLOCK_SIZE - 1) // TEXT_BLOCK_SIZE
    dictionary = _dictionary(reader, blocks)
    _prepare_output(db, reader, DENSE_VERSION)
    db.execute("INSERT INTO meta VALUES ('zdict_text',?)", (dictionary,))
    assert _BATCH * TEXT_BLOCK_SIZE % OCCURRENCE_BLOCK_SIZE == 0
    spans = ((b, min(blocks, b + _BATCH)) for b in range(0, blocks, _BATCH))
    args = reader.path, identity, dictionary, level
    # Submit bounded waves. An ordered imap alone can buffer the entire
    # corpus behind a slow batch containing very common sentences.
    with ProcessPoolExecutor(
        workers,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=_init_worker,
        initargs=args,
    ) as pool:
        while wave := list(islice(spans, workers * 3)):
            for text, extra in pool.map(_encode, wave):
                db.executemany("INSERT INTO text_blocks VALUES (?,?)", text)
                db.executemany("INSERT INTO occurrence_blocks VALUES (?,?)", extra)
    _copy_payloads(db, reader, workers)
    for table in ("translations", "hot_postings"):
        db.execute(f"INSERT INTO {table} SELECT * FROM old.{table}")
    db.commit()


def repack(
    source: Path,
    output: Path,
    *,
    workers: int = 2,
    level: int = 13,
    refine: bool = False,
    phrases: bool = False,
    streams: bool = False,
    resident: bool = False,
    lean: bool = False,
    grouped: bool = False,
    local_phrases: bool = False,
    phrase_pairs: bool = False,
    context_phrases: bool = False,
) -> dict:
    if (
        sum(
            (
                refine,
                phrases,
                streams,
                resident,
                lean,
                grouped,
                local_phrases,
                phrase_pairs,
                context_phrases,
            )
        )
        > 1
    ):
        raise DataError("Choose one conversion per invocation")
    if workers < 1 or not 1 <= level <= 19:
        raise DataError("Expected positive worker count and compression level 1–19")
    source = source.resolve(strict=True)
    output = output.parent.resolve(strict=True) / output.name
    if output.is_symlink() or output.exists():
        raise FileExistsError(output)
    identity = _identity(source)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".repack-") as directory:
        stage = Path(directory) / "candidate.sqlite3"
        with (
            CompactCorpusReader(source, preload_index=False) as reader,
            closing(sqlite3.connect(stage.as_uri(), uri=True)) as db,
        ):
            if context_phrases:
                if reader.summary.get("schema_version") != LOCAL_VERSION:
                    raise DataError("Context conversion requires compact-serving-v9")
                from .context_phrases import write_context

                _prepare_output(db, reader, CONTEXT_VERSION)
                write_context(db, reader, workers)
            elif phrase_pairs:
                if reader.summary.get("schema_version") != LOCAL_VERSION:
                    raise DataError("Pair training requires compact-serving-v9")
                from .phrase_pairs import write_pairs

                _prepare_output(db, reader, LOCAL_VERSION)
                write_pairs(db, reader, workers)
            elif local_phrases:
                if reader.summary.get("schema_version") != GROUPED_VERSION:
                    raise DataError("Local phrase conversion requires compact-serving-v8")
                from .local_phrases import write_local

                _prepare_output(db, reader, LOCAL_VERSION)
                write_local(db, reader, workers)
            elif grouped:
                if reader.summary.get("schema_version") != STREAM_VERSION:
                    raise DataError("Grouped conversion requires compact-serving-v6")
                _prepare_output(db, reader, GROUPED_VERSION)
                write_grouped(db, reader, workers)
            elif lean and reader.summary.get("schema_version") == LOCAL_VERSION:
                from .lean_compact import write_lean_local

                _prepare_output(db, reader, LOCAL_VERSION, lean=True)
                write_lean_local(db, reader, workers, level)
            elif lean:
                if reader.summary.get("schema_version") != STREAM_VERSION:
                    raise DataError("Lean conversion requires compact-serving-v6")
                from .lean_compact import write_lean

                _prepare_output(db, reader, STREAM_VERSION, lean=True)
                write_lean(db, reader, workers, level)
            elif resident:
                if reader.summary.get("schema_version") != STREAM_VERSION:
                    raise DataError("Resident conversion requires compact-serving-v6")
                _prepare_output(db, reader, RESIDENT_VERSION)
                write_resident(db, reader, workers)
            elif streams:
                if reader.summary.get("schema_version") != PHRASE_VERSION:
                    raise DataError("Stream conversion requires compact-serving-v5")
                from .stream_codec import write_streams

                _prepare_output(db, reader, STREAM_VERSION)
                write_streams(db, reader, workers)
            elif phrases:
                if reader.summary.get("schema_version") != REFINED_VERSION:
                    raise DataError("Phrase conversion requires compact-serving-v4")
                from .pack_phrases import write_phrases

                _prepare_output(db, reader, PHRASE_VERSION)
                write_phrases(db, reader, workers)
            elif refine:
                if reader.summary.get("schema_version") != DENSE_VERSION:
                    raise DataError("Refinement requires compact-serving-v3")
                from .refine_compact import write_refined

                _prepare_output(db, reader, REFINED_VERSION)
                write_refined(db, reader, workers, level)
            else:
                _write(db, reader, identity, workers, level)
        if _identity(source) != identity:
            raise DataError("Input changed during repack")
        receipt = verify_compact_database(stage, sample_count=256)
        os.chmod(stage, 0o644)
        os.link(stage, output)
    return dict(receipt, path=str(output), original_bytes=identity[2])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--level", type=int, default=13)
    parser.add_argument(
        "--refine", action="store_true", help="Convert v3 to v4 instead of v2 to v3"
    )
    parser.add_argument(
        "--phrases", action="store_true", help="Convert v4 to v5 using the native codec"
    )
    parser.add_argument(
        "--streams", action="store_true", help="Convert v5 to v6 using the native codec"
    )
    parser.add_argument(
        "--resident", action="store_true", help="Convert v6 to v7 with in-memory frequent postings"
    )
    parser.add_argument(
        "--lean", action="store_true", help="Resize v6 or v9 dictionaries and keep search on disk"
    )
    parser.add_argument(
        "--grouped", action="store_true", help="Convert v6 to disk-backed v8 group postings"
    )
    parser.add_argument("--local-phrases", action="store_true", help="Convert v8 to disk-backed v9")
    parser.add_argument(
        "--phrase-pairs", action="store_true", help="Mine source-specific phrase pairs in v9"
    )
    parser.add_argument(
        "--context-phrases", action="store_true", help="Convert v9 to context-coded v10"
    )
    args = parser.parse_args()
    print(json.dumps(repack(**vars(args)), indent=2))


if __name__ == "__main__":
    main()
