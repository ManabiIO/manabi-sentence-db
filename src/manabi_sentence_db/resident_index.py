"""Build a shared, memory-only index of frequent Japanese script runs."""

from __future__ import annotations

import os
import struct
import threading
from concurrent.futures import ThreadPoolExecutor
from itertools import islice

from .serialization import DataError
from .stream_codec import StreamDecoder

RESIDENT_VERSION = "compact-serving-v7"


def materialize(conn, dictionaries, sentences, terms, workers=None):
    """Build once per process and immutable generation. No sidecars or temp DBs."""
    import _manabi_phrases as codec

    from .pack_phrases import split_block

    if not hasattr(codec, "index_create"):
        raise DataError("Rebuild the native codec for compact-serving-v7")
    if not terms:
        return {}
    workers = workers or min(6, os.cpu_count() or 1)
    index = codec.index_create(tuple((key.encode("utf-16le"), df) for key, df in terms), sentences)
    local = threading.local()
    legacy = dictionaries["book"][1]
    paired = dictionaries["stream_book"][1]

    def scan(rows):
        if not hasattr(local, "decoder"):
            local.decoder = StreamDecoder(dictionaries)
        decoder = local.decoder
        blocks = []
        for bid, blob in rows:
            if blob[0] == 254:
                blocks.append(blob)
            elif blob[0] == 255:
                # These groups start with a v5 directory. Pass the actual
                # last block count even for a partially filled final block.
                end = 3 + struct.unpack_from("<H", blob, 1)[0]
                count = min(32, sentences - 32 * bid)
                blocks.append(bytes([255, count, 0, 0]) + blob[end:])
            else:
                _, text = split_block(decoder.decompress(blob))
                blocks.append(b"\0" + text)
        return codec.index_scan(index, legacy, paired, tuple(blocks))

    def finish(start):
        result = []
        for i in range(start, min(start + 256, len(terms))):
            key, df = terms[i]
            try:
                payload = codec.index_finish(index, dictionaries["gaps"], i, df)
            except ValueError as exc:
                raise DataError(f"Could not reproduce posting for {key!r}") from exc
            result.append((key, (df, payload)))
        return result

    cursor = conn.execute("SELECT block_id,zblob FROM text_blocks ORDER BY block_id")
    blocks = 0
    with ThreadPoolExecutor(workers) as pool:
        batches = iter(lambda: cursor.fetchmany(256), [])
        while wave := list(islice(batches, workers * 3)):
            for rows, hits in zip(wave, pool.map(scan, wave), strict=True):
                if rows[0][0] != blocks or rows[-1][0] != blocks + len(rows) - 1:
                    raise DataError("Noncontiguous text blocks in resident index")
                blocks += len(rows)
                if codec.index_append(index, hits) != min(blocks * 32, sentences):
                    raise DataError("Unexpected sentence count in resident index")
        if blocks != (sentences + 31) // 32:
            raise DataError("Missing text blocks in resident index")
        out = {}
        for group in pool.map(finish, range(0, len(terms), 256)):
            out.update(group)
        return out


def _digest(index):
    import hashlib

    # Include keys and frequencies as well as content. Iteration order is
    # the persisted rowid order, not thread completion order.
    check = hashlib.sha256()
    for key, (count, blob) in index.items():
        name = key.encode()
        check.update(struct.pack("<III", len(name), count, len(blob)))
        check.update(name)
        check.update(blob)
    return check.digest()


def _terms(conn):
    return list(
        conn.execute("SELECT term,df FROM hot_postings WHERE substr(term,1,1)!='_' ORDER BY rowid")
    )


_lock = threading.Lock()
_generation = None
_index = None


def shared(conn, key, dictionaries, sentences):
    """One immutable index per process. Older readers keep their generation alive."""
    global _generation, _index
    with _lock:
        if key is not None and key == _generation:
            return _index
        row = conn.execute("SELECT v FROM meta WHERE k='resident_sha256'").fetchone()
        if not row:
            raise DataError("Missing resident index digest")
        index = materialize(conn, dictionaries, sentences, _terms(conn))
        if _digest(index) != row[0]:
            raise DataError("Reconstructed resident postings do not match this generation")
        # Source filters, English terms and translation flags retain their
        # original postings. Their combined size here is only a few MB.
        for term, df, blob in conn.execute("SELECT * FROM hot_postings WHERE substr(term,1,1)='_'"):
            if not blob:
                raise DataError("Missing reserved posting")
            index[term] = (df, blob)
        if key is not None:
            _generation, _index = key, index
        return index


def verified_index(reader, workers):
    from .compact_database import _iter_posting_chunks

    terms = _terms(reader.conn)
    index = materialize(
        reader.conn, reader._models, reader.summary["counts"]["sentences"], terms, workers
    )
    for term, df, payload in reader.conn.execute(
        "SELECT * FROM hot_postings WHERE substr(term,1,1)!='_' ORDER BY rowid"
    ):
        count, reconstructed = index[term]
        if count != df:
            raise DataError(f"Unexpected posting frequency for {term!r}")
        if payload != reconstructed:
            original = _iter_posting_chunks(payload, reader._dctx_postings)
            derived = _iter_posting_chunks(reconstructed, reader._dctx_postings)
            for left, right in zip(original, derived, strict=True):
                if left != right:
                    raise DataError(f"Cannot regenerate posting for {term!r}")
    return index


def write_resident(db, reader, workers):
    index = verified_index(reader, workers)
    db.execute("INSERT INTO meta VALUES ('resident_sha256',?)", (_digest(index),))
    del index
    db.execute("INSERT INTO meta SELECT * FROM old.meta WHERE k='zdict_term_blocks'")
    for table in ("text_blocks", "work_blocks", "translations", "occurrence_blocks", "term_blocks"):
        db.execute(f"INSERT INTO {table} SELECT * FROM old.{table} ORDER BY rowid")
    db.execute(
        "INSERT INTO hot_postings SELECT term,df,"
        "CASE WHEN substr(term,1,1)='_' THEN blob ELSE X'' END "
        "FROM old.hot_postings ORDER BY rowid"
    )
    db.commit()
