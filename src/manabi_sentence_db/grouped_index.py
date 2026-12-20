"""Disk-backed v8 index. Keep early IDs and verify later group hits against text."""

import struct
from array import array

from . import term_locations
from .pack_phrases import split_block
from .phrase_codec import store_group
from .serialization import DataError

GROUPED_VERSION = "compact-serving-v8"
LOCAL_VERSION = "compact-serving-v9"
CONTEXT_VERSION = "compact-serving-v10"
_HEADER = struct.Struct("<BBII")
_PREFIX = 1 << 21
FENCE_STRIDE = 16


def require_codec():
    try:
        import _manabi_phrases as codec
    except ImportError as exc:
        raise DataError("Build the native codec first (see docs/compact-storage.md)") from exc
    if not hasattr(codec, "row_mask"):
        raise DataError("Rebuild the native codec for compact-serving-v8")


def write_fences(db):
    # The immutable table is inserted in lexicographic order. A sparse
    # directory narrows a search to at most 16 adjacent SQLite records.
    db.execute(
        "CREATE TABLE term_fences(first_term TEXT PRIMARY KEY, start_id INTEGER NOT NULL) "
        "WITHOUT ROWID"
    )
    db.execute(
        "INSERT INTO term_fences SELECT first_term,rowid FROM term_blocks "
        "WHERE (rowid-1)%?=0 ORDER BY rowid",
        (FENCE_STRIDE,),
    )


def rare_block(conn, term):
    fence = conn.execute(
        "SELECT start_id FROM term_fences WHERE first_term<=? ORDER BY first_term DESC LIMIT 1",
        (term,),
    ).fetchone()
    if fence is None:
        return None
    return conn.execute(
        "SELECT zblob,first_term FROM term_blocks WHERE rowid BETWEEN ? AND ? "
        "AND first_term<=? ORDER BY rowid DESC LIMIT 1",
        (fence[0], fence[0] + FENCE_STRIDE - 1, term),
    ).fetchone()


def _shift(df):
    # Common terms need finer resolution for intersections. Sparse terms
    # can share a wider group before false matches become common.
    if df >= 100_000:
        return 3
    if df >= 10_000:
        return 5
    return 7


def convert(reader, term, df, blob):
    import _manabi_phrases as codec

    from .compact_database import _parse_posting_index

    if term.startswith("_") or df <= 128:
        return blob
    chunked, offsets = _parse_posting_index(blob)
    if not chunked:
        return blob
    chunks = tuple(
        reader._dctx_postings.packed(blob[pos : pos + size], compressed, first).obj
        for first, pos, size, compressed in offsets
    )
    result = codec.group_posting(reader._models["gaps"], chunks, _shift(df), _PREFIX)
    return result if len(result) < len(blob) else blob


def write_grouped(db, reader, workers):
    from .resident_index import verified_index

    # Only the offline builder needs to certify the script-run tokenizer.
    # A custom index that cannot be reconstructed must stay exact.
    require_codec()
    verified_index(reader, workers)
    _copy_grouped(db, reader, term_locations.locate(reader))


def _copy_grouped(db, reader, positions):
    from .stream_codec import _packed_rows

    db.execute("INSERT INTO meta SELECT * FROM old.meta WHERE k='zdict_term_blocks'")
    for table in ("text_blocks", "work_blocks", "translations", "occurrence_blocks"):
        db.execute(f"INSERT INTO {table} SELECT * FROM old.{table} ORDER BY rowid")
    cursor = reader.conn.execute("SELECT * FROM term_blocks ORDER BY first_term")
    db.executemany(
        "INSERT INTO term_blocks VALUES (?,?)",
        ((key, term_locations.encode(i, blob, positions)) for i, (key, blob) in enumerate(cursor)),
    )
    write_fences(db)
    db.commit()
    rows = [
        (term, df, convert(reader, term, df, blob))
        for term, df, blob in reader.conn.execute("SELECT * FROM hot_postings ORDER BY rowid")
    ]
    db.executemany("INSERT INTO hot_postings VALUES (?,?,?)", _packed_rows(rows))
    db.commit()


class _Slice:
    """A read-only window into an open sqlite3.Blob. Never copy the whole tail."""

    def __init__(self, data, start, end):
        self.data = data
        self.start = start
        self.size = end - start

    def __len__(self):
        return self.size

    def __getitem__(self, key):
        if isinstance(key, slice):
            start, stop, step = key.indices(self.size)
            return self.data[self.start + start : self.start + stop : step]
        if not 0 <= key < self.size:
            raise IndexError(key)
        return self.data[self.start + key]


def split(blob):
    if not blob or blob[0] > 2:
        raise DataError("Invalid posting type")
    if blob[0] != 2:
        return blob, None, 0, 0
    if len(blob) <= _HEADER.size:
        raise DataError("Truncated group directory")
    _, shift, cut, n = _HEADER.unpack(blob[: _HEADER.size])
    end = _HEADER.size + n
    if not 1 <= shift <= 8 or not cut or cut % (1 << shift) or not n or end >= len(blob):
        raise DataError("Invalid group directory")
    if isinstance(blob, bytes):
        return blob[_HEADER.size : end], blob[end:], shift, cut
    return _Slice(blob, _HEADER.size, end), _Slice(blob, end, len(blob)), shift, cut


def _membership(blob, decoder):
    from .compact_database import _ChunkedPostingMembership

    if isinstance(blob, _ChunkedPostingMembership):
        return blob
    return _ChunkedPostingMembership(blob, decoder)


def intersect(rows, decoder, low, high, limit):
    """Intersect lists of the same resolution in the inclusive skip range."""
    from .compact_database import _iter_posting_chunks

    testers = [_membership(blob, decoder) for blob in rows[1:]]
    for tester in testers:
        low = max(low, tester.first_sid())
        high = min(high, tester.last_sid())
    if low > high:
        return
    for chunk in _iter_posting_chunks(
        rows[0],
        decoder,
        min_sid=low,
        max_sid=high if testers or low else None,
        stream=not testers,
        prefix_limit=limit if not testers else 4096,
    ):
        candidates = testers[0].matching(chunk) if testers else chunk
        for sid in candidates:
            if sid < low:
                continue
            if sid > high:
                return
            if len(testers) < 2 or all(sid in t for t in testers[1:]):
                yield sid


def _groups(reader, blob, base, begin, end):
    """Yield UTF-16 text for just the restart groups touched by the range."""
    decoder = reader._dctx_text
    groups = range(begin // 8, (end + 7) // 8)
    if blob[0] == 254:
        decode, book = decoder.stream_books[blob[2]]
        start = 2 + blob[1] if blob[1] else 5 + int.from_bytes(blob[3:5], "little")
        data = blob[start:]
        for i in groups:
            yield i, decode(book, data, i), None
    elif blob[0] == 255:
        decode, book = decoder.book
        data = blob[3 + int.from_bytes(blob[1:3], "little") :]
        count = min(32, reader.summary["counts"]["sentences"] - base)
        offset = 2 * ((count + 7) // 8)
        for i in groups:
            a = struct.unpack_from("<H", data, i * 2 - 2)[0] if i else 0
            b = struct.unpack_from("<H", data, i * 2)[0]
            yield i, decode(book, data[offset + a : offset + b]), None
    else:
        # A legacy Zstandard frame contains the whole block, including its header.
        full = decoder.decompress(blob)
        yield 0, split_block(full)[1], full


def _rows(reader, terms, low, high, exact, block_cache):
    """Confirm script boundaries before ranking or counting a candidate."""
    import _manabi_phrases as codec

    for bid in range(low >> 5, (high >> 5) + 1):
        base = bid << 5
        begin = max(0, low - base)
        end = min(32, high + 1 - base)
        row = reader.conn.execute(
            "SELECT zblob FROM text_blocks WHERE block_id=?", (bid,)
        ).fetchone()
        if not row or not row[0]:
            raise DataError("Missing grouped text block")
        blob = row[0]
        allowed = (1 << end) - (1 << begin)
        block = None
        for i, raw, full in _groups(reader, blob, base, begin, end):
            mask = (codec.row_mask(terms, raw) << (8 * i)) & allowed
            promote = block_cache is not None
            while mask:
                sid = base + (mask & -mask).bit_length() - 1
                mask &= mask - 1
                if exact and not all(sid in tester for tester in exact):
                    continue
                # Only promote confirmed hits, once per restart group. Keep
                # previously materialized groups in the same 32-row block.
                if promote:
                    if block is None:
                        block = reader._read_text_block(bid, block_cache, verified=(blob, full))
                    if full is None:
                        store_group(block.texts.rows, i, raw)
                    promote = False
                yield sid


def _later(reader, rows, low, high, block_cache):
    decoder = reader._dctx_postings
    width = rows[0][2]
    same = [blob for _, blob, shift in rows if shift == width]
    terms = tuple(term.encode("utf-16le") for term, _, shift in rows if shift)
    other = []
    exact = []
    for _, blob, shift in rows:
        if shift == width:
            continue
        tester = _membership(blob, decoder)
        low = max(low, tester.first_sid() << shift)
        high = min(high, ((tester.last_sid() + 1) << shift) - 1)
        if shift:
            other.append((shift, tester))
        else:
            exact.append(tester)
    if low > high:
        return
    step = width
    narrow = None
    if other:
        other.sort(key=lambda pair: pair[0])
        if other[0][0] < width:
            step, narrow = other.pop(0)
    for key in intersect(same, decoder, low >> width, high >> width, 4096):
        # Every group is power-of-two aligned. Resolve to the smallest
        # matching group before decompressing any text.
        left = max(low, key << width)
        right = min(high, ((key + 1) << width) - 1)
        subs = narrow.within(left >> step, right >> step) if narrow else (key,)
        for sub in subs:
            if other and any(sub >> (s - step) not in t for s, t in other):
                continue
            a = max(left, sub << step)
            b = min(right, ((sub + 1) << step) - 1)
            yield from _rows(reader, terms, a, b, exact, block_cache)


def _confirmed(reader, rows, low, high, block_cache=None):
    # Cache only confirmed, ordered intersections. Do not cache the much
    # larger set of rejected groups. Ranking, exclusions and length checks
    # are still applied on each call. A partially consumed page can resume
    # inside its last group at exactly the next SID.
    cache = reader._group_hits
    key = (low, high, tuple(term for term, _, _ in rows))
    exact = low == 0
    if key in cache:
        hits, complete = cache[key]
        cache.move_to_end(key)
        yield from hits
        if complete:
            return
        if hits:
            low = hits[-1] + 1
    else:
        if len(cache) >= 16:
            cache.popitem(last=False)
        hits = array("I")
        cache[key] = (hits, False)
    if exact:
        # The initial range contains exact postings for every term. Always
        # decode full driver chunks on resume, even for a short first page.
        ids = intersect([row[1] for row in rows], reader._dctx_postings, low, high, 4096)
    else:
        ids = _later(reader, rows, low, high, block_cache)
    for sid in ids:
        if len(hits) < 1024 and (not hits or sid > hits[-1]):
            hits.append(sid)
        yield sid
    # Another iterator may have evicted this entry while it was suspended.
    if len(hits) < 1024 and key in cache and cache[key][0] is hits:
        cache[key] = (hits, True)


def matching_ids(reader, looked_up, limit, block_cache=None):
    # Partition at each term's transition so that every SID is visited
    # once, including when a phrase mixes exact and grouped postings.
    rows = [(term, *split(blob)) for _, term, blob in looked_up]
    stop = reader.summary["counts"]["sentences"]
    cuts = sorted({cut for _, _, _, _, cut in rows if 0 < cut < stop})
    if cuts:
        # Reuse exact filters across the head/tail transition. A large
        # source directory can have thousands of skip entries.
        for i in range(1, len(rows)):
            term, head, tail, shift, cut = rows[i]
            if not shift:
                rows[i] = (term, _membership(head, reader._dctx_postings), tail, shift, cut)
    low = 0
    for end in (*cuts, stop):
        if low == 0 and len(rows) == 1:
            # Single terms can stop decoding inside a posting chunk.
            yield from intersect([rows[0][1]], reader._dctx_postings, low, end - 1, limit)
        else:
            active = [
                (term, tail, shift) if tail is not None and low >= cut else (term, head, 0)
                for term, head, tail, shift, cut in rows
            ]
            yield from _confirmed(reader, active, low, end - 1, block_cache)
        low = end
