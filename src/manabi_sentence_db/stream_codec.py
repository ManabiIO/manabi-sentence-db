"""V6 compact sentence headers, rare posting lists and SQLite page packing."""

from __future__ import annotations

import struct
from bisect import bisect_right
from itertools import islice

import zstandard

from .compact_codec import DenseBlock
from .compact_terms import _HEADER, _suffix, lookup_term
from .phrase_codec import PhraseDecoder, store_group
from .serialization import DataError

STREAM_VERSION = "compact-serving-v6"


def _parts(raw):
    n, size = _HEADER.unpack_from(raw)
    pos = 3 + 3 * n
    return raw[pos : pos + size], raw[:1] + raw[3 : 3 + n] + raw[pos + size :]


def _train(reader):
    from .compact_database import _iter_varints

    freq = [[1] * 32 for _ in range(32)]
    keys = []
    for (blob,) in reader.conn.execute("SELECT zblob FROM term_blocks WHERE rowid%40=1"):
        words, lists = _parts(reader._dctx_terms.decompress(blob))
        keys.append(words)
        values = _iter_varints(lists[1 + lists[0] :])
        for df in lists[1 : 1 + lists[0]]:
            freq[16][df.bit_length() - 1] += 1
            ctx = 16 + df.bit_length()
            last = 0
            for i in range(df):
                sid = next(values)
                gap = sid - last
                freq[ctx + (7 if i else 0)][(gap + (not i)).bit_length() - 1] += 1
                last = sid
    for (blob,) in reader.conn.execute("SELECT zblob FROM text_blocks WHERE block_id%150=0"):
        b = DenseBlock(reader._dctx_text.decompress(blob))
        ctx = b.sources[0] % 4 * 4
        last = prev = flags = 0
        for i, ordinal in enumerate(b.ordinals):
            delta = b.works[i] - last
            if i and 0 <= delta < 2**32 - 1:
                freq[ctx][(1 + delta).bit_length() - 1] += 1
            diff = ordinal - (prev if i and not delta else 0)
            if 0 <= diff < 2**32 - 1:
                freq[ctx + 1 + int(not i or bool(delta))][(1 + diff).bit_length() - 1] += 1
            if b.flags[i] < 32:
                freq[ctx + 3][b.flags[i] ^ ((flags >> 1) & 1)] += 1
            last, prev, flags = b.works[i], ordinal, b.flags[i]
    from .pack_phrases import distribution

    dictionary = None
    size = min(1024**2, sum(map(len, keys)) // 8)
    if size >= 8192 and len(keys) >= 64:
        dictionary = zstandard.train_dictionary(size, keys, k=64, d=8, steps=1, threads=1)
    return distribution(freq), dictionary


def _packed_rows(rows):
    """Fill SQLite table leaves with large records paired with small ones.

    Use SQLite's table-leaf local payload formula. Only physical order depends
    on the estimate. Terms retain a UNIQUE index and incremental blob reads.
    """

    def width(x):
        return max(1, (x.bit_length() + 6) // 7)

    sizes = []
    for i, (term, df, blob) in enumerate(rows):
        length = len(term.encode())
        n = len(blob)
        payload = (
            1
            + width(13 + 2 * length)
            + 1
            + width(12 + 2 * n)
            + length
            + (2 if df < 32768 else 3 if df < 8388608 else 4)
            + n
        )
        local = payload
        if local > 32733:
            local = 4087 + (local - 4087) % 32764
            if local > 32733:
                local = 4087
            local += 4
        sizes.append((local + width(payload) + 5, i))
    sizes.sort()
    free = 32760
    used = set()
    for cost, i in reversed(tuple(sizes)):
        if i in used:
            continue
        if cost > free:
            free = 32760
        free -= cost
        yield rows[i]
        used.add(i)
        while free > 32:
            j = bisect_right(sizes, (free, len(rows))) - 1
            if j < 0 or sizes[j][1] in used:
                break
            x, n = sizes.pop(j)
            yield rows[n]
            used.add(n)
            free -= x


def write_common(db, reader, model, dictionary):
    import _manabi_phrases as codec

    db.execute("INSERT INTO meta SELECT * FROM old.meta WHERE k='zdict_term_blocks'")
    db.execute("INSERT INTO meta VALUES ('stream_model',?)", (model,))
    if dictionary:
        db.execute("INSERT INTO meta VALUES ('zdict_keys',?)", (dictionary.as_bytes(),))
    for table in ("work_blocks", "occurrence_blocks", "translations"):
        db.execute(f"INSERT INTO {table} SELECT * FROM old.{table}")
    db.executemany(
        "INSERT INTO hot_postings VALUES (?,?,?)",
        _packed_rows(reader.conn.execute("SELECT * FROM hot_postings ORDER BY rowid").fetchall()),
    )
    db.commit()
    book = codec.gap_load(model)
    z = zstandard.ZstdCompressor(level=14, dict_data=dictionary, write_dict_id=False)

    def convert(blob):
        words, lists = _parts(reader._dctx_terms.decompress(blob))
        keys = z.compress(words)
        packed = codec.pack_lists(book, lists)
        if len(keys) > 65535 or len(keys) + len(packed) + 3 >= len(blob):
            return b"\0" + blob
        return _HEADER.pack(lists[0], len(keys)) + keys + packed

    db.executemany(
        "INSERT INTO term_blocks VALUES (?,?)",
        (
            (key, convert(blob))
            for key, blob in reader.conn.execute("SELECT * FROM term_blocks ORDER BY first_term")
        ),
    )
    db.commit()


def _short_groups(groups):
    # Four 12-bit lengths and four 12-bit character counts replace the
    # 8-byte v5 directory and four 32-bit frame headers.
    offsets = (8, *(x + 8 for x in struct.unpack_from("<4H", groups)))
    ends = bytearray()
    data = bytearray()
    for i in range(4):
        start, end = offsets[i], offsets[i + 1]
        n = struct.unpack_from("<I", groups, start)[0]
        data.extend(groups[start + 4 : end])
        if n > 4095 or len(data) > 4095:
            return None
        ends.extend(((n << 12) + len(data)).to_bytes(3, "little"))
    return bytes(ends + data)


def write_text(db, reader, workers, model, codebook):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    import _manabi_phrases as codec

    from .compact_codec import BlockDecoder
    from .pack_phrases import split_block

    book = codec.gap_load(model)
    phrases = codec.load(codebook, True)
    db.execute("INSERT INTO meta VALUES ('stream_book',?)", (zstandard.compress(codebook, 15),))
    decoder = reader._dctx_text.book[1]
    dictionaries = {
        k: zstandard.ZstdCompressionDict(v)
        for k, v in reader.conn.execute(
            "SELECT * FROM meta WHERE k GLOB 'zdict_text.*' OR k='zdict_heads'"
        )
    }
    local = threading.local()

    def batch(rows):
        if not hasattr(local, "decoder"):
            local.decoder = BlockDecoder(dictionaries, "zdict_text")
            local.heads = zstandard.ZstdDecompressor(dict_data=dictionaries.get("zdict_heads"))
        out = []
        for key, blob in rows:
            if blob[0] == 255:
                size = struct.unpack_from("<H", blob, 1)[0] + 3
                head = local.heads.decompress(blob[3:size], max_output_size=1024)
                groups = blob[size:]
            else:
                if blob[0] == 254:
                    raise DataError("Reserved stream selector")
                head, text = split_block(local.decoder.decompress(blob))
                groups = None
            packed = codec.pack_header(book, head)
            if packed is not None and len(packed) < 252:
                if groups is not None:
                    offsets = (8, *(x + 8 for x in struct.unpack_from("<4H", groups)))
                    text = b"\n\0".join(
                        codec.decode(decoder, groups[a:b]) for a, b in zip(offsets, offsets[1:])
                    )
                short = _short_groups(codec.encode(phrases, text)) if len(text) <= 24000 else None
                if short and len(packed) + len(short) + 6 < len(blob):
                    blob = bytes([254, len(packed) + 4, head[9]]) + head[1:4] + packed + short
            out.append((key, blob))
        return out

    cursor = reader.conn.execute("SELECT * FROM text_blocks ORDER BY block_id")
    with ThreadPoolExecutor(workers) as pool:
        batches = iter(lambda: cursor.fetchmany(256), [])
        while wave := list(islice(batches, workers * 3)):
            for rows in pool.map(batch, wave):
                db.executemany("INSERT INTO text_blocks VALUES (?,?)", rows)
    db.commit()


def write_streams(db, reader, workers):
    model, dictionary = _train(reader)
    from .pack_phrases import train

    write_text(db, reader, workers, model, train(reader, workers, merge=True))
    write_common(db, reader, model, dictionary)


class StreamRows:
    __slots__ = ("book", "data", "rows", "read_lines")

    def __init__(self, book, data, read_lines=None):
        self.read_lines = read_lines
        self.book = book
        self.data = data
        self.rows = [None] * 32

    def __len__(self):
        return 32

    def __getitem__(self, index):
        value = self.rows[index]
        if value is None:
            if index < 0:
                index += 32
            group = index // 8
            decode, model = self.book
            start = group * 8
            if self.read_lines and index - start < 4 and self.rows[start] is None:
                count = index - start + 2
                lines = self.read_lines(model, self.data, group, count).split("\n")
                if len(lines) != count:
                    raise DataError("Invalid context prefix")
                self.rows[start : start + count] = lines
            else:
                store_group(self.rows, group, decode(model, self.data, group))
            value = self.rows[index]
        return value


class StreamDecoder(PhraseDecoder):
    def __init__(self, dictionaries):
        import _manabi_phrases as codec

        super().__init__(dictionaries)
        self.model = dictionaries["streams"]
        self.stream_book = dictionaries.get("stream_book", self.book)
        self.stream_books = dictionaries.get("source_books") or (self.stream_book,) * 256
        self.unpack = codec.unpack_header
        self.linked = dictionaries.get("linked")
        self.read_lines = dictionaries.get("read_lines")

    def _stream(self, blob):
        end = 2 + blob[1]
        # Original headers have an even length (four bytes plus a
        # sequence of 16-bit words). V10 adds one source-group byte.
        if blob[1] & 1 and self.linked:
            unpack, model = self.linked
            head = unpack(model, blob[2:end])
        elif blob[1]:
            head = self.unpack(self.model, blob[2:end])
        else:
            # Mixed-source blocks use the first row's book and a v5 header.
            end = 5 + int.from_bytes(blob[3:5], "little")
            head = self.headers.decompress(blob[5:end], max_output_size=1024)
            if len(head) < 10 or head[9] != blob[2]:
                raise DataError("Inconsistent source header")
        return head, StreamRows(self.stream_books[blob[2]], blob[end:], self.read_lines)

    def block(self, blob):
        if blob[0] == 254:
            return DenseBlock(*self._stream(blob))
        return super().block(blob)

    def decompress(self, blob):
        if blob[0] != 254:
            return super().decompress(blob)
        head, rows = self._stream(blob)
        rows.read_lines = None
        return head + "\n".join(rows).encode("utf-16le")


class RareDecoder:
    def __init__(self, dictionaries, legacy):
        import _manabi_phrases as codec

        self.legacy = legacy
        self.model = dictionaries["streams"]
        self.unpack = codec.unpack_lists
        self.keys = zstandard.ZstdDecompressor(dict_data=dictionaries.get("zdict_keys"))

    def lookup(self, first, blob, key):
        if not blob[0]:
            return lookup_term(first, self.legacy.decompress(blob[1:]), key)
        count, size = _HEADER.unpack_from(blob)
        index = 0
        if first.encode() != key:
            words = self.keys.decompress(blob[3 : 3 + size]).split(b"\0")
            try:
                index = words.index(_suffix(first.encode(), key))
            except ValueError:
                return None
        posting = self.unpack(self.model, bytes([count, index]) + blob[3 + size :])
        return posting[0], b"\0" + posting[1:]

    def decompress(self, blob):
        """Reconstruct the v4 block for the full audit."""
        if not blob[0]:
            return self.legacy.decompress(blob[1:])
        count, size = _HEADER.unpack_from(blob)
        words = self.keys.decompress(blob[3 : 3 + size])
        raw = self.unpack(self.model, bytes([count, 255]) + blob[3 + size :])
        pos = 0
        freq = bytearray()
        payloads = []
        for _ in range(count):
            df = raw[pos]
            freq.append(df)
            pos += 1
            start = pos
            while df:
                if raw[pos] < 128:
                    df -= 1
                pos += 1
            payloads.append(raw[start:pos])
        if pos != len(raw):
            raise DataError("Invalid rare posting block")
        return b"".join(
            (
                _HEADER.pack(count, len(words)),
                bytes(freq),
                struct.pack(f"<{count}H", *map(len, payloads)),
                words,
                *payloads,
            )
        )
