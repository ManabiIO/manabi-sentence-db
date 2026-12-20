"""Readers for the optional compact-serving-v5 binary codecs."""

from __future__ import annotations

import json
import struct
from codecs import utf_16_le_decode

import zstandard

from .compact_codec import BlockDecoder, DenseBlock
from .serialization import DataError
from .work_templates import restore, talk_row

PHRASE_VERSION = "compact-serving-v5"


def source_frames(data):
    if len(data) < 259 or not data.startswith(b"\0M9"):
        raise DataError("Truncated source directory")
    routing = data[3:259]
    pos = 259
    books = []
    while pos < len(data):
        if pos + 4 > len(data) or len(books) >= 4:
            raise DataError("Invalid source book directory")
        n = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        if not n or pos + n > len(data):
            raise DataError("Truncated source book")
        books.append(data[pos : pos + n])
        pos += n
    if max(routing) >= len(books):
        raise DataError("Unknown source book")
    return routing, books


def _load_source_books(codec, data):
    if not hasattr(codec, "unpack_citations"):
        raise DataError("Rebuild the native codec for compact-serving-v9")
    routing, frames = source_frames(data)
    del data
    # Inflate the largest frames first, freeing each compressed input before
    # allocating its lookup table. Routing still uses the original indices.
    books = [None] * len(frames)
    for i in sorted(range(len(frames)), key=lambda j: len(frames[j]), reverse=True):
        raw = zstandard.decompress(frames[i])
        frames[i] = None
        books[i] = (codec.decode, codec.load(raw))
        del raw
    return tuple(books[i] for i in routing)


def _context_books(conn, codec, directory):
    if len(directory) != 259 or max(directory[3:]) >= 4:
        raise DataError("Invalid context book routing")
    # Keep only one compressed BLOB and one training table in flight.
    # Read length separately so SQLite does not sort the payloads.
    keys = conn.execute(
        "SELECT k FROM meta WHERE k GLOB 'context_book.[0-3]' ORDER BY length(v) DESC"
    ).fetchall()
    books = {}
    for (key,) in keys:
        row = conn.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
        raw = zstandard.decompress(row[0])
        del row
        if not raw.startswith(b"\0C"):
            raise DataError("Invalid context book")
        books[int(key[-1])] = (codec.decode, codec.load(raw))
        del raw
    if not set(directory[3:]) <= books.keys():
        raise DataError("Missing context book")
    return tuple(books[i] for i in directory[3:])


def load_models(conn, dictionaries):
    try:
        import _manabi_phrases as codec
    except ImportError as exc:
        raise DataError("Build the native codec first (see docs/compact-storage.md)") from exc
    models = dict(
        conn.execute(
            "SELECT k,v FROM meta WHERE k IN ('phrase_book','gap_model','work_templates','stream_model','stream_book')"
        )
    )
    # Decode the larger book first, releasing its input before constructing
    # the fallback table. Only the native decoder tables need to survive.
    for key, target in (("stream_book", "stream_book"), ("phrase_book", "book")):
        if key == "stream_book" and key not in models:
            continue
        if key == "stream_book" and models[key].startswith((b"\0M9", b"\0MC")):
            if models[key].startswith(b"\0MC"):
                if not hasattr(codec, "read_lines"):
                    raise DataError("Rebuild the native codec for compact-serving-v10")
                linked = conn.execute("SELECT v FROM meta WHERE k='linked_model'").fetchone()
                if not linked:
                    raise DataError("Missing v10 header model")
                dictionaries["read_lines"] = codec.read_lines
                dictionaries["linked"] = (codec.unpack_linked, codec.gap_load(linked[0]))
                dictionaries["source_books"] = _context_books(conn, codec, models.pop(key))
            else:
                dictionaries["source_books"] = _load_source_books(codec, models.pop(key))
            model = conn.execute("SELECT v FROM meta WHERE k='citation_model'").fetchone()
            if model is None:
                raise DataError("Missing citation model")
            dictionaries["citations"] = (codec.unpack_citations, codec.gap_load(model[0]))
            continue
        raw = zstandard.decompress(models.pop(key))
        dictionaries[target] = (codec.decode, codec.load(raw))
        del raw
    if "stream_model" in models:
        if not hasattr(codec, "unpack_header"):
            raise DataError("Rebuild the native codec for compact-serving-v6")
        dictionaries["streams"] = codec.gap_load(models["stream_model"])
    dictionaries["gaps"] = codec.gap_load(models["gap_model"])
    dictionaries["templates"] = tuple(zstandard.decompress(models["work_templates"]).split(b"\n"))


def store_group(rows, group, raw):
    """Materialize one restart group, including a short final group."""
    start = 8 * group
    lines = utf_16_le_decode(raw, "strict", True)[0].split("\n")
    if len(lines) != min(8, len(rows) - start):
        raise DataError("Invalid phrase group")
    rows[start : start + 8] = lines


class PhraseRows:
    __slots__ = ("book", "data", "offsets", "rows")

    def __init__(self, book, data, count):
        if not 1 <= count <= 32:
            raise DataError("Invalid phrase row count")
        self.book = book
        groups = (count + 7) // 8
        self.offsets = (0, *struct.unpack_from(f"<{groups}H", data))
        self.data = data[2 * groups :]
        if self.offsets[-1] != len(self.data):
            raise DataError("Invalid phrase directory")
        self.rows = [None] * count

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        value = self.rows[index]
        if value is None:
            if index < 0:
                index += len(self.rows)
            group = index // 8
            frame = self.data[self.offsets[group] : self.offsets[group + 1]]
            decode, model = self.book
            store_group(self.rows, group, decode(model, frame))
            value = self.rows[index]
        return value


class PhraseDecoder(BlockDecoder):
    def __init__(self, dictionaries):
        super().__init__(dictionaries, "zdict_text")
        self.book = dictionaries["book"]
        self.headers = zstandard.ZstdDecompressor(dict_data=dictionaries.get("zdict_heads"))

    def _split(self, blob):
        size = struct.unpack_from("<H", blob, 1)[0]
        header = self.headers.decompress(blob[3 : 3 + size], max_output_size=1024)
        return header, PhraseRows(self.book, blob[3 + size :], header[0])

    def block(self, blob):
        if blob[0] != 255:
            return DenseBlock(super().decompress(blob))
        return DenseBlock(*self._split(blob))

    def decompress(self, blob):
        if blob[0] != 255:
            return super().decompress(blob)
        header, rows = self._split(blob)
        return header + "\n".join(rows).encode("utf-16le")


class PostingDecoder:
    def __init__(self, plain, book):
        import _manabi_phrases as codec

        self.decompress = plain.decompress
        self.book = book
        self.decode_varints = getattr(codec, "decode_varints", None)
        self.match = getattr(codec, "match_posting", None)

    def packed(self, raw, compressed, first):
        import _manabi_phrases as codec

        if compressed and raw[0] == 0xA5:
            data = codec.decode_gaps(self.book, raw[1:], first, 4096, True)
        else:
            data = self.decode_varints(self.decompress(raw) if compressed else raw, True)
        return memoryview(data).cast("I")

    def gaps(self, data, first, limit, stream):
        import _manabi_phrases as codec

        if stream and limit > 256:
            return self._prefix(codec, data[1:], first, min(limit, 4096))
        return codec.decode_gaps(self.book, data[1:], first, min(limit, 4096))

    def _prefix(self, codec, data, first, limit):
        yield from codec.decode_gaps(self.book, data, first, 256)
        if struct.unpack_from("<H", data)[0] > 256:
            yield from codec.decode_gaps(self.book, data, first, limit)[256:]


class PhraseWorks:
    __slots__ = ("raw", "templates", "parsed")

    def __init__(self, raw, templates):
        self.raw = raw
        self.templates = templates
        self.parsed = {}

    def __getitem__(self, index):
        if index not in self.parsed:
            import _manabi_phrases as codec

            line = codec.work_line(self.raw, index)
            if self.templates is not None and line.startswith(b"T"):
                self.parsed[index] = talk_row(json.loads(line[1:]))
                return self.parsed[index]
            if self.templates is not None:
                line = restore(line, self.templates)
            self.parsed[index] = json.loads(line.decode("utf-8"))
        return self.parsed[index]
