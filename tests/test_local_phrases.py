"""Coverage for source-specific phrase books and compressed extra citations."""

import struct

import pytest
from test_compact_database import _sample_archives
from test_compact_database import phrase_codec as phrase_codec

from manabi_sentence_db.compact_codec import pack_occurrences, pack_pairs
from manabi_sentence_db.compact_database import CompactCorpusReader, build_compact_database
from manabi_sentence_db.local_phrases import _vocabulary
from manabi_sentence_db.pack_phrases import codes
from manabi_sentence_db.phrase_codec import _load_source_books
from manabi_sentence_db.repack_compact import repack
from manabi_sentence_db.serialization import DataError, canonical_json
from manabi_sentence_db.stream_codec import _short_groups
from manabi_sentence_db.work_templates import restore, talk_row


def test_overlap_copies_and_independent_restarts(phrase_codec):
    c = phrase_codec
    weights = {bytes([k]): 100 for k in range(128, 139)}
    weights[b""] = 2
    table = codes(weights)
    words = [w for w, _ in _vocabulary(table)]
    encoder = c.load(table, True)
    decoder = c.load(table)
    texts = [("京" * 310 + "🍵" * 18 + str(i)) for i in range(32)]
    raw = "\n".join(texts).encode("utf-16le")
    ids = memoryview(c.phrase_tokens(encoder, raw)).cast("I")
    assert bytes([138]) in {words[i] for i in ids}
    data = _short_groups(c.encode(encoder, raw))
    for group in (3, 1, 0, 2):
        expected = "\n".join(texts[group * 8 : group * 8 + 8])
        assert c.decode(decoder, data, group).decode("utf-16le") == expected
    with pytest.raises(ValueError):
        c.decode(decoder, data[:-1], 3)
    # Make the shortest code a copy, then put it at the very start of a frame.
    weights[bytes([128])] = 10000
    book = c.load(codes(weights))
    with pytest.raises(ValueError):
        c.decode(book, struct.pack("<I", 2) + b"\x00")
    with pytest.raises(ValueError):
        c.load(bytes([1, 128, 1, 0]))
    for bad in (b"\0M9", b"\0M9" + bytes(256), b"\0M9" + bytes(256) + b"\x01"):
        with pytest.raises(DataError):
            _load_source_books(c, bad)


def test_citation_order_and_limits(phrase_codec):
    c = phrase_codec
    model = c.gap_load(struct.pack("<32H", *range(128, 4097, 128)) * 32)
    rows = {
        0: pack_pairs([[2500, 4], [2500, 1], [2509, 2]]),
        1: pack_pairs([[2500, 5], [2500, 2], [2509, 1]]),
        65: pack_pairs([[2, 9]]),
        127: pack_pairs([[2, 9], [3, 2**31 - 1]]),
    }
    _, raw = next(pack_occurrences(rows))
    payload = c.pack_citations(model, raw)
    assert c.unpack_citations(model, payload) == raw
    with pytest.raises(ValueError):
        c.unpack_citations(model, payload[:-2])
    with pytest.raises(ValueError):
        c.pack_citations(model, raw[:-1])
    _, wide = next(pack_occurrences({3: pack_pairs([[2**35, 4]])}))
    with pytest.raises(ValueError):
        c.pack_citations(model, wide)


def test_talk_template_preserves_urls_and_attribution():
    fields = [35, 1, "442903", "利用者‐会話:Something (町)", "4492121", "", 1, 1]
    row = talk_row(fields)
    assert row[8].endswith(":Something_(%E7%94%BA)")
    assert row[10] == row[11] == "https://ja.wikipedia.org/w/index.php?oldid=4492121"
    assert restore(b"T" + canonical_json(fields), ()) == canonical_json(row)


def test_v9_roundtrip(tmp_path, phrase_codec):
    paths = {n: tmp_path / f"v{n}" for n in (2, 3, 4, 5, 6, 8, 9)}
    build_compact_database(_sample_archives(tmp_path), paths[2], fts_mode="zstd-postings")
    with pytest.raises(DataError, match="compact-serving-v8"):
        repack(paths[2], paths[9], local_phrases=True)
    for a, b, opts in (
        (2, 3, {}),
        (3, 4, {"refine": True}),
        (4, 5, {"phrases": True}),
        (5, 6, {"streams": True}),
        (6, 8, {"grouped": True}),
        (8, 9, {"local_phrases": True}),
    ):
        repack(paths[a], paths[b], workers=1, **opts)
    with CompactCorpusReader(paths[8]) as old, CompactCorpusReader(paths[9]) as new:
        assert new.conn.execute("PRAGMA user_version").fetchone() == (109,)
        assert not new._resident
        for sid in range(old.summary["counts"]["sentences"]):
            assert new.get_sentence(sid) == old.get_sentence(sid)
        for query in ("パン", "パン en:bread", "新しい", "パン -メロンパン", "星雲"):
            assert new.search_with_meta(query) == old.search_with_meta(query)

    paired = tmp_path / "v9-pairs"
    lean = tmp_path / "v9-lean"
    with pytest.raises(DataError, match="compact-serving-v9"):
        repack(paths[8], paired, phrase_pairs=True)
    repack(paths[9], paired, workers=2, phrase_pairs=True)
    repack(paired, lean, workers=2, lean=True)
    with CompactCorpusReader(paths[9]) as old, CompactCorpusReader(lean) as new:
        assert old.summary == new.summary
        assert "zdict_keys" not in new._models
        assert "zdict_term_blocks" not in new._models
        assert not new.conn.execute(
            "SELECT 1 FROM text_blocks WHERE substr(zblob,1,1)=x'FF'"
        ).fetchone()
        for sid in range(old.summary["counts"]["sentences"]):
            assert new.get_sentence(sid) == old.get_sentence(sid)
        for query in ("パン", "パン en:bread", "新しい", "パン -メロンパン", "星雲"):
            assert new.search_with_meta(query) == old.search_with_meta(query)

    v10 = tmp_path / "v10"
    with pytest.raises(DataError, match="compact-serving-v9"):
        repack(paths[8], v10, context_phrases=True)
    repack(lean, v10, workers=2, context_phrases=True)
    with CompactCorpusReader(lean) as old, CompactCorpusReader(v10) as new:
        assert new.conn.execute("PRAGMA user_version").fetchone() == (110,)
        assert not new._resident and new._grouped
        for sid in range(old.summary["counts"]["sentences"]):
            assert new.get_sentence(sid) == old.get_sentence(sid)
        for query in ("パン", "パン en:bread", "新しい", "パン -メロンパン", "星雲"):
            assert new.search_with_meta(query) == old.search_with_meta(query)


def test_pair_training_reparses_and_keeps_literals(phrase_codec):
    from manabi_sentence_db.phrase_pairs import _refit

    symbols = {ch.encode("utf-16le"): 10 for ch in "東京大阪京都神戸横浜福岡"}
    original = codes({**symbols, b"": 1})
    texts = [
        word.encode("utf-16le") for word in ("東京", "大阪", "京都", "神戸", "横浜", "福岡")
    ] * 12
    fitted = _refit(original, texts, 2)
    assert fitted == _refit(original, texts, 1)
    vocabulary = dict(_vocabulary(fitted))
    assert "東京".encode("utf-16le") in vocabulary
    assert symbols.keys() <= vocabulary.keys()
    assert b"" in vocabulary
    assert _refit(original, [], 1) == original


def test_pooled_phrases_and_short_tails(phrase_codec):
    words = ["四字熟語", "ひらがなです", "日本語の長い文例", "もっと長い文例です"]
    phrases = [w.encode("utf-16le") for w in words]
    book = codes({**dict.fromkeys(phrases, 100), b"": 1})
    encoder, decoder = phrase_codec.load(book, True), phrase_codec.load(book)
    for word in phrases:
        for tail in (b"", b"x\0", phrases[-1]):
            raw = word + tail
            data = phrase_codec.encode(encoder, raw)[2:]
            assert phrase_codec.decode(decoder, data) == raw
            with pytest.raises(ValueError):
                phrase_codec.decode(decoder, data[:-1])


def test_context_ranks_copies_and_invalid_books(phrase_codec):
    from manabi_sentence_db.context_phrases import _book, _family

    weights = {bytes([k]): 100 for k in range(128, 139)}
    weights[b""] = 2
    weights.update({chr(i).encode("utf-16le"): 5 for i in range(0x4E00, 0x5400)})
    table = _book(codes(weights), [], bytes(map(_family, range(65536))))
    encoder, decoder = phrase_codec.load(table, True), phrase_codec.load(table)
    rows = [("京" * (i + 1) + "🍵" * 20 + "京都" + chr(0x5300 + i)) for i in range(32)]
    data = _short_groups(phrase_codec.encode(encoder, "\n".join(rows).encode("utf-16le")))
    for group in (2, 0, 3, 1):
        expected = "\n".join(rows[group * 8 : group * 8 + 8]).encode("utf-16le")
        assert phrase_codec.decode(decoder, data, group) == expected
        for count in range(1, 8):
            assert phrase_codec.read_lines(decoder, data, group, count) == "\n".join(
                rows[group * 8 : group * 8 + count]
            )
    for group, count in ((-1, 1), (4, 1), (0, 0), (0, 8)):
        with pytest.raises(ValueError):
            phrase_codec.read_lines(decoder, data, group, count)
    with pytest.raises(ValueError):
        phrase_codec.decode(decoder, data[:-1], 3)
    for bad in (
        table[:-1],
        table[:4],
        table[:4] + b"\xff" + table[5:],
        table[:65540] + b"\0" + table[65541:],
    ):
        with pytest.raises(ValueError):
            phrase_codec.load(bad)


def test_linked_header_source_changes_and_fallback(phrase_codec):
    from manabi_sentence_db.compact_codec import pack_block
    from manabi_sentence_db.pack_phrases import split_block

    model = phrase_codec.gap_load(struct.pack("<32H", *range(128, 4097, 128)) * 32)
    rows = [
        (42 if i < 16 else 35, 2 if i % 2 == 0 else 1, 400 + i * 2 - i % 2, "京") for i in range(32)
    ]
    works = [100 if i < 16 else 102 for i in range(32)]
    head, _ = split_block(pack_block(rows, works))
    packed = phrase_codec.pack_linked(model, b"\x05" + head)
    encoded = head[9:10] + head[1:4] + b"\x05" + packed
    assert phrase_codec.unpack_linked(model, encoded) == head
    with pytest.raises(ValueError):
        phrase_codec.unpack_linked(model, encoded[:-2])
    rows[1] = (42, 1, 430, "京")
    head, _ = split_block(pack_block(rows, works))
    assert phrase_codec.pack_linked(model, b"\x05" + head) is None


def test_linked_short_block_falls_back(phrase_codec):
    from manabi_sentence_db.compact_codec import pack_block
    from manabi_sentence_db.pack_phrases import split_block

    model = phrase_codec.gap_load(struct.pack("<32H", *range(128, 4097, 128)) * 32)
    head, _ = split_block(pack_block([(0, 0, 1, "本")], [10]))
    for encode in (phrase_codec.pack_linked, phrase_codec.header_events):
        assert encode(model, b"\0" + head) is None
        with pytest.raises(ValueError):
            encode(model, b"\0\x20")


@pytest.mark.parametrize(("field", "low_byte"), [("ordinal", 11), ("work", 13)])
def test_linked_gap_stops_before_reserved_value(phrase_codec, field, low_byte):
    from manabi_sentence_db.compact_codec import pack_block
    from manabi_sentence_db.pack_phrases import split_block

    model = phrase_codec.gap_load(struct.pack("<32H", *range(128, 4097, 128)) * 32)
    rows = [(0, 0, i if field == "ordinal" else 0, "本") for i in range(32)]
    works = [0] * 32 if field == "ordinal" else list(range(32))
    if field == "ordinal":
        rows[-1] = (0, 0, 2**32 - 2, "本")
    else:
        works[-1] = 2**32 - 2
    head, _ = split_block(pack_block(rows, works))
    frame = bytes(5) + phrase_codec.pack_linked(model, b"\0" + head)
    assert phrase_codec.unpack_linked(model, frame) == head
    # With uniform probabilities, this is the low bit of the last gap.
    # Raising it by one would reconstruct the wide-column sentinel.
    bad = bytearray(frame)
    bad[low_byte] ^= 1
    with pytest.raises(ValueError):
        phrase_codec.unpack_linked(model, bytes(bad))


def test_exact_intersections_cache_partial_pages_and_survive_eviction(monkeypatch):
    from collections import OrderedDict
    from itertools import islice
    from types import SimpleNamespace

    import zstandard

    from manabi_sentence_db import grouped_index
    from manabi_sentence_db.compact_database import _pack_posting_blob

    reader = SimpleNamespace(
        summary={"counts": {"sentences": 24000}},
        _group_hits=OrderedDict(),
        _dctx_postings=zstandard.ZstdDecompressor(),
    )
    even, third = [
        _pack_posting_blob(list(range(0, 24000, step)), zstandard.ZstdCompressor())
        for step in (2, 3)
    ]
    scans = []
    original = grouped_index.intersect

    def scan(rows, decoder, low, high, limit):
        scans.append(low)
        yield from original(rows, decoder, low, high, limit)

    monkeypatch.setattr(grouped_index, "intersect", scan)

    def matches(term):
        rows = [(8000, term, third), (12000, "日本", even)]
        return grouped_index.matching_ids(reader, rows, 3)

    expected = list(range(0, 24000, 6))
    first = matches("東京")
    assert list(islice(first, 3)) == expected[:3]
    assert list(islice(matches("東京"), 3)) == expected[:3]
    assert scans == [0]
    assert list(islice(matches("東京"), 8)) == expected[:8]
    assert scans == [0, 13]
    assert list(first) == expected[3:]
    assert list(matches("東京")) == expected
    assert scans[-1] == expected[1023] + 1
    assert len(next(iter(reader._group_hits.values()))[0]) == 1024

    # Finishing a suspended, evicted scan must not grow the cache.
    short = [(1, "京都", b"\0\x06"), (12000, "日本", even)]
    suspended = grouped_index.matching_ids(reader, short, 3)
    assert next(suspended) == 6
    for i in range(16):
        assert next(matches(str(i))) == 0
    assert list(suspended) == []
    assert len(reader._group_hits) == 16
