"""Offline v3 to v4 refinement. All dictionary choices are local to the output."""

from __future__ import annotations

import multiprocessing
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import islice

import zstandard

from .compact_codec import REFINED_WORK_SIZE
from .compact_terms import pack_terms
from .serialization import DataError


def _families(reader, table):
    # Group related archives even if their numeric source IDs change on rebuild.
    groups = {}
    for num, source in reader.source_id_by_num.items():
        if source.startswith("warp-gov-pdf"):
            groups[num] = 1
        elif table == "work_blocks":
            groups[num] = 2 if source.startswith("wikipedia-") else 0
        else:
            groups[num] = {
                "wikipedia-ja": 2,
                "wikipedia-talk-ja": 3,
                "kokkai-giji-ja": 4,
                "kaken-ja": 5,
            }.get(source, 0)
    return groups


def _transform(table, key, raw, groups):
    if table == "term_blocks":
        return 0, pack_terms(key, raw)
    if table == "text_blocks":
        # Source of slot zero follows the count and the 64-bit work base.
        return groups[raw[9]], raw
    # v3 work records are JSON arrays beginning with a numeric source ID.
    return groups[int(raw[1 : raw.index(b",")])], raw


def _train(conn, table, key, groups, decoder):
    count = conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    target = {"term_blocks": 16000, "work_blocks": 6000, "text_blocks": 60000}[table]
    stride = max(1, count // target)
    samples = defaultdict(list)
    sizes = defaultdict(int)
    if key == "block_id":
        rows = (
            (i, conn.execute(f"SELECT zblob FROM {table} WHERE block_id=?", (i,)).fetchone()[0])
            for i in range(0, count, stride)
        )
    else:
        rows = islice(
            conn.execute(f"SELECT {key},zblob FROM {table} ORDER BY {key}"), 0, None, stride
        )
    for row_key, blob in rows:
        family, sample = _transform(table, row_key, decoder.decompress(blob), groups)
        if sizes[family] < 64 * 1024**2:
            samples[family].append(sample[:65536])
            sizes[family] += len(samples[family][-1])
    limit = (3 if table == "text_blocks" else 2) * 1024**2
    return {
        family: zstandard.train_dictionary(
            min(limit, sizes[family] // 8), parts, k=64, d=8, steps=1, threads=1
        ).as_bytes()
        for family, parts in samples.items()
        if len(parts) >= 64 and sizes[family] >= 65536
    }


class _Transcoder:
    def __init__(self, table, groups, original, dictionaries, level):
        self.table = table
        self.groups = groups
        self.decoder = zstandard.ZstdDecompressor(
            dict_data=zstandard.ZstdCompressionDict(original) if original else None
        )
        self.dictionaries = dictionaries
        self.compressors = {}
        self.level = level

    def encode(self, key, raw):
        group, raw = _transform(self.table, key, raw, self.groups)
        if group not in self.dictionaries:
            group = 0
        if group not in self.compressors:
            dictionary = None
            if group in self.dictionaries:
                dictionary = zstandard.ZstdCompressionDict(self.dictionaries[group])
                dictionary.precompute_compress(self.level)
            self.compressors[group] = zstandard.ZstdCompressor(
                level=self.level, dict_data=dictionary
            )
        packed = self.compressors[group].compress(raw)
        if self.table != "term_blocks":
            packed = bytes([group]) + packed
        return key, packed


def _init_worker(*args):
    global _worker
    _worker = _Transcoder(*args)


def _batch(rows):
    output = []
    for key, blob in rows:
        raw = _worker.decoder.decompress(blob)
        if _worker.table == "work_blocks":
            # One SQLite lookup per citation. Only inflate the half containing it.
            lines = raw.split(b"\n", REFINED_WORK_SIZE)
            output.append(_worker.encode(2 * key, b"\n".join(lines[:REFINED_WORK_SIZE])))
            if len(lines) > REFINED_WORK_SIZE:
                output.append(_worker.encode(2 * key + 1, lines[-1]))
        else:
            output.append(_worker.encode(key, raw))
    return output


def _encode_table(db, reader, workers, level, table, name, decoder):
    key = "first_term" if table == "term_blocks" else "block_id"
    groups = _families(reader, table)
    dictionaries = _train(reader.conn, table, key, groups, decoder)
    for tag, raw in dictionaries.items():
        k = name if key == "first_term" else f"{name}.{tag}"
        db.execute("INSERT INTO meta VALUES (?,?)", (k, raw))
    row = reader.conn.execute("SELECT v FROM meta WHERE k=?", (name,)).fetchone()
    compression = level if table == "text_blocks" else 15
    args = table, groups, row[0] if row else None, dictionaries, compression
    cursor = reader.conn.execute(f"SELECT {key},zblob FROM {table} ORDER BY {key}")
    with ProcessPoolExecutor(
        workers,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=_init_worker,
        initargs=args,
    ) as pool:
        batches = iter(lambda: cursor.fetchmany(256), [])
        while wave := list(islice(batches, workers * 4)):
            for batch in pool.map(_batch, wave):
                db.executemany(f"INSERT INTO {table} VALUES (?,?)", batch)


def write_refined(db, reader, workers, level):
    if (
        reader.summary["fts_mode"] != "zstd-postings"
        or reader.summary["work_block_size"] != 2 * REFINED_WORK_SIZE
    ):
        raise DataError("Expected a v3 zstd-postings bundle")
    for table, name, decoder in (
        ("text_blocks", "zdict_text", reader._dctx_text),
        ("work_blocks", "zdict_work_blocks", reader._dctx_work),
        ("term_blocks", "zdict_term_blocks", reader._dctx_terms),
    ):
        _encode_table(db, reader, workers, level, table, name, decoder)
    for table in ("occurrence_blocks", "translations", "hot_postings"):
        db.execute(f"INSERT INTO {table} SELECT * FROM old.{table}")
    db.commit()
