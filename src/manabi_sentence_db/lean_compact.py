"""Resize v6 and v9 source dictionaries for the blocks still using them after phrase coding."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from threading import local

import zstandard

from .compact_codec import BlockDecoder
from .serialization import DataError


def _resize(reader, table, column, level):
    dictionaries = {
        int(name.removeprefix(column + ".")): value
        for name, value in reader._models.items()
        if name.startswith(column + ".")
    }
    counts = Counter(
        tag[0] for (tag,) in reader.conn.execute(f"SELECT substr(zblob,1,1) FROM {table}")
    )
    # Large families still benefit from long matches. The smallest ones
    # can have fewer bytes of compressed records than dictionary bytes.
    targets = {}
    for tag, dictionary in dictionaries.items():
        if counts[tag] >= 100_000:
            continue
        size = 512 * 1024 if counts[tag] >= 40_000 else 128 * 1024
        if len(dictionary.as_bytes()) > size:
            targets[tag] = size

    samples = defaultdict(list)
    seen = Counter()
    decoder = BlockDecoder(reader._models, column)
    if targets:
        for (blob,) in reader.conn.execute(f"SELECT zblob FROM {table} ORDER BY block_id"):
            tag = blob[0]
            if tag in targets:
                if seen[tag] % max(1, counts[tag] // 2048) == 0:
                    samples[tag].append(decoder.decompress(blob))
                seen[tag] += 1

    changed = {}
    for tag, target in targets.items():
        parts = samples.pop(tag, [])
        if not parts:
            del dictionaries[tag]
            continue
        size = min(target, sum(map(len, parts)) // 8)
        if size < 8192 or len(parts) < 64:
            continue
        dictionary = zstandard.train_dictionary(size, parts, k=64, d=8, steps=1, threads=1)
        dictionary.precompute_compress(level)
        changed[tag] = dictionaries[tag] = dictionary
    return dictionaries, changed


def _rewrite(db, reader, table, column, workers, level):
    dictionaries, changed = _resize(reader, table, column, level)
    db.executemany(
        "INSERT INTO meta VALUES (?,?)",
        ((f"{column}.{tag}", value.as_bytes()) for tag, value in dictionaries.items()),
    )
    state = local()

    def convert(rows):
        if not hasattr(state, "decoder"):
            state.decoder = BlockDecoder(reader._models, column)
            state.encoders = {
                tag: zstandard.ZstdCompressor(level=level, dict_data=value, write_dict_id=False)
                for tag, value in changed.items()
            }
            state.check = {
                tag: zstandard.ZstdDecompressor(dict_data=value) for tag, value in changed.items()
            }
        out = []
        for key, blob in rows:
            tag = blob[0]
            if tag in changed:
                raw = state.decoder.decompress(blob)
                payload = state.encoders[tag].compress(raw)
                if state.check[tag].decompress(payload) != raw:
                    raise DataError(f"Failed to recompress {table} block {key}")
                blob = blob[:1] + payload
            out.append((key, blob))
        return out

    cursor = reader.conn.execute(f"SELECT * FROM {table} ORDER BY block_id")
    with ThreadPoolExecutor(workers) as pool:
        batches = iter(lambda: cursor.fetchmany(256), [])
        while wave := list(islice(batches, workers * 3)):
            for rows in pool.map(convert, wave):
                db.executemany(f"INSERT INTO {table} VALUES (?,?)", rows)
    db.commit()


def write_lean(db, reader, workers, level):
    for table, column in (("text_blocks", "zdict_text"), ("work_blocks", "zdict_work_blocks")):
        _rewrite(db, reader, table, column, workers, level)
    for table in ("occurrence_blocks", "translations", "term_blocks", "hot_postings"):
        db.execute(f"INSERT INTO {table} SELECT * FROM old.{table} ORDER BY rowid")
    db.commit()


def _plain_terms(reader, level):
    """Retire shared dictionaries used by only the few non-location blocks."""
    from .compact_terms import _HEADER

    encode = zstandard.ZstdCompressor(level=level).compress
    decoder = reader._dctx_terms
    for key, blob in reader.conn.execute("SELECT * FROM term_blocks ORDER BY rowid"):
        if blob[0] > 128:
            yield key, blob
            continue
        if blob[0]:
            count, size = _HEADER.unpack_from(blob)
            names = encode(decoder.keys.decompress(blob[3 : 3 + size]))
            if len(names) <= 65535:
                yield key, _HEADER.pack(count, len(names)) + names + blob[3 + size :]
                continue
        yield key, b"\0" + encode(decoder.decompress(blob))


def write_lean_local(db, reader, workers, level):
    from .grouped_index import write_fences

    _rewrite(db, reader, "text_blocks", "zdict_text", workers, level)
    db.executemany("INSERT INTO term_blocks VALUES (?,?)", _plain_terms(reader, level))
    write_fences(db)
    for table in ("work_blocks", "occurrence_blocks", "hot_postings", "translations"):
        db.execute(f"INSERT INTO {table} SELECT * FROM old.{table} ORDER BY rowid")
    db.commit()
