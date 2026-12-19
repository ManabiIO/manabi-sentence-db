"""Tests for immutable super-compact SQLite compilation, provenance, and search."""

from __future__ import annotations

import hashlib
import random
import sqlite3
import zipfile
from pathlib import Path

import pytest
import zstandard

from manabi_sentence_db.compact_database import (
    FLAG_HAS_EN,
    TEXT_BLOCK_SIZE,
    CompactCorpusReader,
    _pack_text_block,
    _rerank_sids,
    _unpack_text_block,
    build_compact_database,
    verify_compact_database,
)
from manabi_sentence_db.serialization import DataError, canonical_json


def _make_normalized_zip(path: Path, works: list[dict], sentences: list[dict], occs: list[dict], trs: list[dict]) -> Path:
    def lines(rows):
        return b"".join(canonical_json(r) + b"\n" for r in rows)

    blobs = {
        "works.jsonl": lines(works),
        "sentences.jsonl": lines(sentences),
        "occurrences.jsonl": lines(occs),
        "translations.jsonl": lines(trs),
        "references.jsonl": b"",
    }
    manifest = {
        "schema_version": 2,
        "kind": "normalized-corpus",
        "build_id": "build_test",
        "scope": "sample",
        "source_id": None,
        "counts": {
            "works": len(works),
            "sentences": len(sentences),
            "occurrences": len(occs),
            "translations": len(trs),
            "references": 0,
        },
        "identity": "sha256(canonical_json([language,NFC_text]))",
        "members": {k: hashlib.sha256(v).hexdigest() for k, v in blobs.items()},
    }
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in blobs.items():
            zf.writestr(name, data)
        zf.writestr("manifest.json", canonical_json(manifest))
    return path


def _sample_archives(tmp_path: Path) -> list[Path]:
    def sent(sid: str, text: str) -> dict:
        return {
            "id": sid,
            "language": "ja",
            "text": text,
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        }

    # Archive 1: everyday dialogue + EN translation
    w1 = {
        "id": "doc_1",
        "source_id": "tatoeba-ja",
        "native_id": "100",
        "language": "ja",
        "title": "Tatoeba #100",
        "url": "https://tatoeba.org/en/sentences/show/100",
        "license": {"id": "CC-BY-2.0-FR", "url": "https://creativecommons.org/licenses/by/2.0/fr/"},
        "attribution": {"text": "Tatoeba contributor", "url": "https://tatoeba.org/en/sentences/show/100"},
        "revision": {"id": "100", "url": "https://tatoeba.org/en/sentences/show/100"},
        "language_origin": "original_japanese",
        "authorship": "human",
    }
    s1 = sent("s_1", "毎朝公園で新しいパンを食べます。")
    s2 = sent("s_2", "駅の近くで友達と映画を見ました。")
    z1 = _make_normalized_zip(
        tmp_path / "everyday.normalized.zip",
        [w1],
        [s1, s2],
        [
            {"id": "occ_1", "sentence_id": "s_1", "work_id": "doc_1", "ordinal": 0},
            {"id": "occ_2", "sentence_id": "s_2", "work_id": "doc_1", "ordinal": 2},  # gap at 1!
        ],
        [
            {
                "id": "tr_1",
                "sentence_id": "s_1",
                "occurrence_id": "occ_1",
                "language": "en",
                "text": "I eat fresh bread at the park every morning.",
                "license": w1["license"],
                "attribution": w1["attribution"],
                "source_url": w1["url"],
                "alignment": "human",
            }
        ],
    )

    # Archive 2: Wikipedia article (template-elided URL + rev + multi-occurrence of s1 + consecutive context)
    title = "日本のパン文化"
    w2 = {
        "id": "doc_2",
        "source_id": "wikipedia-ja",
        "native_id": "999",
        "language": "ja",
        "title": title,
        "url": "https://ja.wikipedia.org/wiki/%E6%97%A5%E6%9C%AC%E3%81%AE%E3%83%91%E3%83%B3%E6%96%87%E5%8C%96",
        "license": {"id": "CC-BY-SA-4.0", "url": "https://creativecommons.org/licenses/by-sa/4.0/"},
        "attribution": {
            "text": f"{title} — Japanese Wikipedia contributors; see revision history",
            "url": "https://ja.wikipedia.org/w/index.php?title=%E6%97%A5%E6%9C%AC%E3%81%AE%E3%83%91%E3%83%B3%E6%96%87%E5%8C%96&action=history",
        },
        "revision": {
            "id": "123456",
            "url": "https://ja.wikipedia.org/w/index.php?oldid=123456",
            "history_url": "https://ja.wikipedia.org/w/index.php?title=%E6%97%A5%E6%9C%AC%E3%81%AE%E3%83%91%E3%83%B3%E6%96%87%E5%8C%96&action=history",
            "timestamp": "2026-10-01T00:00:00Z",
        },
        "language_origin": "unknown",
        "authorship": "unknown",
    }
    s3 = sent("s_3", "日本では明治時代から独自のパン文化が発展した。")
    s4 = sent("s_4", "あんパンやメロンパンは代表的な菓子パンである。")
    z2 = _make_normalized_zip(
        tmp_path / "wiki.normalized.zip",
        [w2],
        [s1, s3, s4],
        [
            {"id": "occ_3", "sentence_id": "s_1", "work_id": "doc_2", "ordinal": 0},  # duplicate of s1!
            {"id": "occ_4", "sentence_id": "s_3", "work_id": "doc_2", "ordinal": 512},  # >255 lossless ordinal!
            {"id": "occ_5", "sentence_id": "s_4", "work_id": "doc_2", "ordinal": 513},
        ],
        [],
    )
    return [z1, z2]


@pytest.mark.parametrize("fts_mode", ["zstd-postings", "full", "basic"])
def test_compact_database_lossless_provenance_gaps_dedup_and_search(tmp_path, fts_mode):
    archives = _sample_archives(tmp_path)
    out_db = tmp_path / f"corpus_{fts_mode}.compact.sqlite3"
    build_compact_database(archives, out_db, fts_mode=fts_mode)

    with CompactCorpusReader(out_db) as reader:
        assert reader.summary["counts"]["sentences"] == 4
        assert reader.summary["counts"]["occurrences"] == 5
        assert reader.summary["counts"]["multi_occurrences"] == 1
        assert reader.summary["counts"]["translations"] == 1

        # Verify gap preservation on everyday work (ordinal 0 -> 2 has NO next_text!)
        hit0 = reader.get_sentence(0)
        assert hit0["text"] == "毎朝公園で新しいパンを食べます。"
        assert hit0["ordinal"] == 0
        assert hit0["previous_text"] is None
        assert hit0["next_text"] is None
        assert len(hit0["translations"]) == 1
        assert hit0["translations"][0]["text"] == "I eat fresh bread at the park every morning."
        assert len(hit0["extra_works"]) == 1
        assert hit0["extra_works"][0]["work"]["source_id"] == "wikipedia-ja"
        assert hit0["extra_works"][0]["work"]["revision"]["id"] == "123456"

        # Verify consecutive context, lossless >255 ordinal & exact Wikipedia template reconstruction
        hit2 = reader.get_sentence(2)
        assert hit2["text"] == "日本では明治時代から独自のパン文化が発展した。"
        assert hit2["ordinal"] == 512
        assert hit2["previous_text"] is None
        assert hit2["next_text"] == "あんパンやメロンパンは代表的な菓子パンである。"
        assert hit2["work"]["url"] == "https://ja.wikipedia.org/wiki/%E6%97%A5%E6%9C%AC%E3%81%AE%E3%83%91%E3%83%B3%E6%96%87%E5%8C%96"
        assert hit2["work"]["revision"]["url"] == "https://ja.wikipedia.org/w/index.php?oldid=123456"

        # Verify search + register ordering (everyday appears before Wikipedia!)
        hits = reader.search("パン", limit=10)
        assert [h["sid"] for h in hits] == [0, 2, 3]
        assert reader.search("パン", has_en=True)[0]["sid"] == 0
        assert [h["sid"] for h in reader.search("パン", source_id="wikipedia-ja")] == [2, 3]
        assert reader.search("食べます")[0]["sid"] == 0
        assert reader.search("新しい")[0]["sid"] == 0


def test_compact_database_vocab_pruning_keeps_all_non_wiki_and_caps_wiki(tmp_path):
    archives = _sample_archives(tmp_path)
    out_db = tmp_path / "pruned.compact.sqlite3"
    build_compact_database(archives, out_db, fts_mode="zstd-postings", max_wiki_per_token=1)
    with CompactCorpusReader(out_db) as reader:
        # Non-wiki sentences (2) always kept; both wiki sentences have unique tokens so kept here
        assert reader.summary["counts"]["sentences"] == 4


@pytest.mark.parametrize("fts_mode", ["zstd-postings", "basic"])
def test_compact_database_single_char_okurigana_and_learner_ranking(tmp_path, fts_mode):
    def sent(sid: str, text: str) -> dict:
        return {
            "id": sid,
            "language": "ja",
            "text": text,
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        }

    lic = {"id": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}
    w_news = {
        "id": "doc_news",
        "source_id": "alt-parallel-ja",
        "native_id": "n1",
        "language": "ja",
        "title": "News",
        "url": "https://example.org/news",
        "license": lic,
        "attribution": {"text": "ALT", "url": "https://example.org/news"},
        "revision": {"id": "1"},
        "language_origin": "human_translation",
        "authorship": "human",
    }
    w_daily = {
        "id": "doc_daily",
        "source_id": "tatoeba-ja",
        "native_id": "d1",
        "language": "ja",
        "title": "Daily",
        "url": "https://example.org/daily",
        "license": lic,
        "attribution": {"text": "Tatoeba", "url": "https://example.org/daily"},
        "revision": {"id": "1"},
        "language_origin": "original_japanese",
        "authorship": "human",
    }
    s_news_long = sent(
        "s_news",
        "この報告書では経済動向に関する様々な意見を検討した上で将来の見通しを見る必要がある。",
    )
    s_past = sent("s_past", "昨日友達と一緒に映画を見ました。")
    s_present = sent("s_pres", "週末は家でゆっくり映画を見る。")
    s_opinion = sent("s_op", "会議で自分の意見を話しました。")

    # Archive 1: news listed before daily (same archive) AND s_present has NO translation yet
    z1 = _make_normalized_zip(
        tmp_path / "mixed.normalized.zip",
        [w_news, w_daily],
        [s_news_long, s_past, s_present, s_opinion],
        [
            {"id": "o1", "sentence_id": "s_news", "work_id": "doc_news", "ordinal": 0},
            {"id": "o2", "sentence_id": "s_past", "work_id": "doc_daily", "ordinal": 0},
            {"id": "o3", "sentence_id": "s_pres", "work_id": "doc_daily", "ordinal": 1},
            {"id": "o4", "sentence_id": "s_op", "work_id": "doc_daily", "ordinal": 2},
        ],
        [],
    )
    # Archive 2: late-arriving EN translation for duplicate s_present!
    w_tr = {**w_daily, "id": "doc_tr", "native_id": "d2"}
    z2 = _make_normalized_zip(
        tmp_path / "late_tr.normalized.zip",
        [w_tr],
        [s_present],
        [{"id": "o5", "sentence_id": "s_pres", "work_id": "doc_tr", "ordinal": 0}],
        [
            {
                "id": "tr_late",
                "sentence_id": "s_pres",
                "occurrence_id": "o5",
                "language": "en",
                "text": "I watch movies leisurely at home on weekends.",
                "license": lic,
                "attribution": w_tr["attribution"],
                "source_url": w_tr["url"],
                "alignment": "human",
            }
        ],
    )

    out_db = tmp_path / f"rank_{fts_mode}.compact.sqlite3"
    build_compact_database([z1, z2], out_db, fts_mode=fts_mode)
    with CompactCorpusReader(out_db) as reader:
        # "見る" must match s_present and s_news_long, NOT s_past ("見ました") or s_opinion ("意見")!
        hits = reader.search("見る", limit=10)
        texts = [h["text"] for h in hits]
        assert texts == [s_present["text"], s_news_long["text"]]
        # Learner-first tiering puts Tier-0 Tatoeba ahead of Tier-2 alt-parallel-ja!
        assert hits[0]["source_id"] == "tatoeba-ja"
        assert hits[0]["translations"][0]["text"] == "I watch movies leisurely at home on weekends."
        # Late-arriving EN translation must be searchable via has_en=True in zstd-postings!
        if fts_mode == "zstd-postings":
            en_hits = reader.search("見る", has_en=True, limit=10)
            assert [h["text"] for h in en_hits] == [s_present["text"]]


def test_compact_database_learner_prune_limits_uncommon_names_and_keeps_vocab(tmp_path):
    def sent(sid: str, text: str) -> dict:
        return {
            "id": sid,
            "language": "ja",
            "text": text,
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        }

    lic = {"id": "CC-BY-SA-4.0", "url": "https://creativecommons.org/licenses/by-sa/4.0/"}
    w_tatoeba = {
        "id": "doc_t",
        "source_id": "tatoeba-ja",
        "native_id": "1",
        "language": "ja",
        "title": "Tatoeba",
        "url": "https://tatoeba.org/1",
        "license": lic,
        "attribution": {"text": "Tatoeba", "url": "https://tatoeba.org/1"},
        "revision": {"id": "1"},
        "language_origin": "original_japanese",
        "authorship": "human",
    }
    w_wiki = {
        "id": "doc_w",
        "source_id": "wikipedia-ja",
        "native_id": "2",
        "language": "ja",
        "title": "平石貴樹",
        "url": "https://ja.wikipedia.org/wiki/test",
        "license": lic,
        "attribution": {"text": "Wikipedia", "url": "https://ja.wikipedia.org/wiki/test"},
        "revision": {"id": "2"},
        "language_origin": "unknown",
        "authorship": "unknown",
    }
    s_non_wiki = sent("sn1", "ジョン・スミスとメアリー・ブラウンは東京の図書館へ行った。")
    s_bio = sent("sw1", "平石 貴樹（ひらいし たかき、1948年10月28日 - ）は、日本のアメリカ文学者、小説家、翻訳家。")
    s_multi_kata = sent("sw2", "主な提唱者としてはアーサー・ベントリーやグレーアム・ウォーラスが挙げられる。")
    s_years = sent("sw3", "1902年に開業し、1915年に延伸され、1923年に再建された。")
    s_clean1 = sent("sw4", "近代史は、18世紀後半以降の大きな社会変化を扱う。")
    s_clean_rare = sent("sw5", "彼の主張は牽強付会としか言いようがない。")

    z_non_wiki = _make_normalized_zip(
        tmp_path / "non_wiki.normalized.zip",
        [w_tatoeba],
        [s_non_wiki],
        [{"id": "on1", "sentence_id": "sn1", "work_id": "doc_t", "ordinal": 0}],
        [],
    )
    z_wiki = _make_normalized_zip(
        tmp_path / "wiki.normalized.zip",
        [w_wiki],
        [s_bio, s_multi_kata, s_years, s_clean1, s_clean_rare],
        [
            {"id": "ow1", "sentence_id": "sw1", "work_id": "doc_w", "ordinal": 0},
            {"id": "ow2", "sentence_id": "sw2", "work_id": "doc_w", "ordinal": 1},
            {"id": "ow3", "sentence_id": "sw3", "work_id": "doc_w", "ordinal": 2},
            {"id": "ow4", "sentence_id": "sw4", "work_id": "doc_w", "ordinal": 3},
            {"id": "ow5", "sentence_id": "sw5", "work_id": "doc_w", "ordinal": 4},
        ],
        [],
    )

    out_db = tmp_path / "learner.compact.sqlite3"
    build_compact_database([z_non_wiki, z_wiki], out_db, learner_prune=True, max_wiki_per_token=50)
    with CompactCorpusReader(out_db) as reader:
        assert reader.summary["learner_prune"] is True
        assert reader.summary["counts"]["pruned_wiki_uncommon_name_or_long"] == 3
        kept_texts = {reader.get_sentence(sid)["text"] for sid in range(reader.summary["counts"]["sentences"])}
        assert s_non_wiki["text"] in kept_texts
        assert s_clean1["text"] in kept_texts
        assert s_clean_rare["text"] in kept_texts
        assert s_bio["text"] not in kept_texts
        assert s_multi_kata["text"] not in kept_texts
        assert s_years["text"] not in kept_texts


def test_compact_database_massif_and_nadeshiko_search_parity(tmp_path):
    from manabi_sentence_db.compact_database import parse_search_query

    parsed = parse_search_query('写真 "写真を撮る" -撮らない -"古い写真" source:tatoeba-ja -source:kaken-ja has:en')
    assert parsed == {
        "must_terms": ["写真"],
        "must_phrases": ["写真を撮る"],
        "exclude_terms": ["撮らない"],
        "exclude_phrases": ["古い写真"],
        "en_terms": [],
        "en_phrases": [],
        "exclude_en": [],
        "sources": ["tatoeba-ja"],
        "exclude_sources": ["kaken-ja"],
        "has_en": True,
    }

    def sent(sid: str, text: str) -> dict:
        return {
            "id": sid,
            "language": "ja",
            "text": text,
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        }

    lic = {"id": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}
    w1 = {
        "id": "d1", "source_id": "tatoeba-ja", "native_id": "1", "language": "ja",
        "title": "T1", "url": "https://tatoeba.org/1", "license": lic,
        "attribution": {"text": "T", "url": "https://tatoeba.org/1"}, "revision": {"id": "1"},
        "language_origin": "original_japanese", "authorship": "human",
    }
    w2 = {**w1, "id": "d2", "source_id": "wikipedia-ja", "native_id": "2", "title": "W2"}
    s1 = sent("s1", "公園で写真を撮る。")
    s2 = sent("s2", "古い写真はあまり撮らない。")
    s3 = sent("s3", "昨日は友達と一緒に美味しいパンを食べた。")
    s4 = sent("s4", "毎朝パンを食べる。")
    z = _make_normalized_zip(
        tmp_path / "parity.normalized.zip",
        [w1, w2],
        [s1, s2, s3, s4],
        [
            {"id": "o1", "sentence_id": "s1", "work_id": "d1", "ordinal": 0},
            {"id": "o2", "sentence_id": "s2", "work_id": "d1", "ordinal": 1},
            {"id": "o3", "sentence_id": "s3", "work_id": "d2", "ordinal": 0},
            {"id": "o4", "sentence_id": "s4", "work_id": "d1", "ordinal": 2},
        ],
        [],
    )
    out_db = tmp_path / "parity.compact.sqlite3"
    build_compact_database([z], out_db, fts_mode="zstd-postings")

    with CompactCorpusReader(out_db) as r:
        # Negative exclusion + exact phrase + match_spans
        hits = r.search('写真 -撮らない', limit=10)
        assert [h["text"] for h in hits] == [s1["text"]]
        assert hits[0]["match_spans"] == [[3, 5]]
        assert s1["text"][3:5] == "写真"

        # Inflection matching vs quoted exact match (Massif parity!)
        inf_hits = r.search("食べる", match_inflections=True, limit=10)
        assert {h["text"] for h in inf_hits} == {s3["text"], s4["text"]}
        exact_hits = r.search('"食べる"', match_inflections=True, limit=10)
        assert [h["text"] for h in exact_hits] == [s4["text"]]

        # Length filter + sort=shortest / longest + offset + exclude_sources
        short_hits = r.search("パン", sort="shortest", limit=10)
        assert [h["text"] for h in short_hits] == [s4["text"], s3["text"]]
        long_hits = r.search("パン", sort="longest", limit=10)
        assert [h["text"] for h in long_hits] == [s3["text"], s4["text"]]
        page2 = r.search_with_meta("パン", sort="shortest", limit=1, offset=1)
        assert page2["total_estimate"] == 2
        assert [h["text"] for h in page2["results"]] == [s3["text"]]
        assert [h["text"] for h in r.search("パン", max_len=12)] == [s4["text"]]
        assert [h["text"] for h in r.search("パン", exclude_sources=["wikipedia-ja"])] == [s4["text"]]

        # Simultaneous batch lookup (Nadeshiko parity!)
        batch = r.search_many(["写真 -撮らない", '"食べる"'], limit=5)
        assert len(batch["写真 -撮らない"]) == 1
        assert len(batch['"食べる"']) == 1


def test_compact_database_english_query_indexing(tmp_path):
    archives = _sample_archives(tmp_path)
    out_db = tmp_path / "en_search.compact.sqlite3"
    build_compact_database(archives, out_db, fts_mode="zstd-postings")
    with CompactCorpusReader(out_db) as r:
        assert r.search("fresh bread", lang="en")[0]["text"] == "毎朝公園で新しいパンを食べます。"
        assert r.search('en:"fresh bread"')[0]["text"] == "毎朝公園で新しいパンを食べます。"
        assert r.search("en:bread -en:fresh") == []


def test_verify_compact_database_valid_and_corrupt(tmp_path: Path):
    out_db = tmp_path / "verify.compact.sqlite3"
    build_compact_database(_sample_archives(tmp_path), out_db, fts_mode="zstd-postings")
    digest = hashlib.sha256(out_db.read_bytes()).hexdigest()

    receipt = verify_compact_database(out_db, sample_count=10, expected_sha256=digest.upper())
    assert receipt["ok"] is True
    assert receipt["sha256"] == digest
    assert receipt["schema_version"] == "compact-serving-v2"
    assert receipt["integrity_check"] == "integrity_check"
    assert receipt["sampled_ok"] == 4
    assert receipt["counts"]["sentences"] == 4

    quick_receipt = verify_compact_database(out_db, sample_count=2, quick=True)
    assert quick_receipt["integrity_check"] == "quick_check"
    assert quick_receipt["sampled_ok"] == 2

    # Reader with PRAGMA query_only + mmap_bytes opens and queries cleanly.
    with CompactCorpusReader(out_db, mmap_bytes=16 * 1024 * 1024) as r:
        assert r.conn.execute("PRAGMA query_only").fetchone()[0] == 1
        assert len(r.search("パン")) == 3

    # SHA-256 mismatch
    with pytest.raises(DataError, match="SHA-256 mismatch"):
        verify_compact_database(out_db, expected_sha256="0" * 64)

    # Missing file
    with pytest.raises(DataError, match="not found"):
        verify_compact_database(tmp_path / "missing.sqlite3")

    # Corrupted bytes
    bad_db = tmp_path / "corrupt.compact.sqlite3"
    bad_db.write_bytes(b"not a valid sqlite database at all")
    with pytest.raises(DataError):
        verify_compact_database(bad_db)

    # Missing required table
    drop_db = tmp_path / "missing_table.compact.sqlite3"
    drop_db.write_bytes(out_db.read_bytes())
    conn = sqlite3.connect(drop_db)
    conn.execute("DROP TABLE hot_postings")
    conn.commit()
    conn.close()
    with pytest.raises(DataError, match="hot_postings"):
        verify_compact_database(drop_db)

    # build_compact_database writes world-readable 0644 files for non-root containers.
    assert (out_db.stat().st_mode & 0o777) == 0o644

    # Bounded LRU cache respects cap and handles repeated lookups.
    with CompactCorpusReader(out_db, text_cache_blocks=1, work_cache_blocks=1) as r:
        assert r.get_sentence(0)["sid"] == 0
        assert r.get_sentence(2)["sid"] == 2
        assert len(r._text_lru) <= 1
        assert len(r._work_lru) <= 1


def test_late_en_translation_patches_flag_has_en(tmp_path: Path) -> None:
    # Same source, same length, same keyword: untranslated gets sid=0 (wins sid tiebreak without has_en).
    text_plain = "図書館で静かに本を探します。"
    text_late = "図書館で静かに本を読みます。"
    assert len(text_plain) == len(text_late)
    lic = {"id": "CC-BY-2.0-FR", "url": "https://creativecommons.org/licenses/by/2.0/fr/"}
    w1 = {
        "id": "doc_a",
        "source_id": "tatoeba-ja",
        "native_id": "1",
        "language": "ja",
        "title": "A",
        "url": "https://example.org/a",
        "license": lic,
        "attribution": {"text": "A", "url": "https://example.org/a"},
        "revision": {"id": "1", "url": "https://example.org/a"},
        "language_origin": "original_japanese",
        "authorship": "human",
    }
    w2 = {**w1, "id": "doc_b", "native_id": "2", "title": "B", "url": "https://example.org/b"}
    s_plain = {"id": "s_plain", "language": "ja", "text": text_plain, "text_sha256": hashlib.sha256(text_plain.encode("utf-8")).hexdigest()}
    s_late = {"id": "s_dup", "language": "ja", "text": text_late, "text_sha256": hashlib.sha256(text_late.encode("utf-8")).hexdigest()}
    # First archive has both JA sentences with NO translation; second archive adds a late EN translation for s_dup.
    z1 = _make_normalized_zip(
        tmp_path / "a.normalized.zip",
        [w1],
        [s_plain, s_late],
        [
            {"id": "occ_plain", "sentence_id": "s_plain", "work_id": "doc_a", "ordinal": 0},
            {"id": "occ_a", "sentence_id": "s_dup", "work_id": "doc_a", "ordinal": 1},
        ],
        [],
    )
    z2 = _make_normalized_zip(
        tmp_path / "b.normalized.zip",
        [w2],
        [s_late],
        [{"id": "occ_b", "sentence_id": "s_dup", "work_id": "doc_b", "ordinal": 0}],
        [
            {
                "id": "tr_late",
                "sentence_id": "s_dup",
                "occurrence_id": "occ_b",
                "language": "en",
                "text": "I read books quietly at the library.",
                "license": lic,
                "attribution": {"text": "B", "url": "https://example.org/b"},
                "source_url": "https://example.org/b",
                "alignment": "human",
            }
        ],
    )
    out_db = tmp_path / "late_en.compact.sqlite3"
    build_compact_database([z1, z2], out_db)

    with CompactCorpusReader(out_db) as r:
        assert r._flag_has_en_exact is True
        hits = r.search("図書館", has_en=True)
        assert len(hits) == 1
        late_sid = hits[0]["sid"]
        plain_sid = 0 if late_sid == 1 else 1
        bid, off = divmod(late_sid, TEXT_BLOCK_SIZE)
        _, flags, _, _ = r._read_text_block(bid)[off]
        assert bool(flags & FLAG_HAS_EN) is True

        # _rerank_sids ranks late-EN ahead of untranslated without querying translations.
        traced: list[str] = []
        r.conn.set_trace_callback(traced.append)
        try:
            ordered = _rerank_sids(
                r,
                [plain_sid, late_sid],
                sort="learner",
                needle="図書館",
                seed=None,
                block_cache={},
            )
        finally:
            r.conn.set_trace_callback(None)
        assert ordered == [late_sid, plain_sid]
        assert not any("translations" in sql for sql in traced)

    # Simulate legacy v2 DB without meta.flag_has_en_exact and with stale FLAG_HAS_EN=0.
    legacy_db = tmp_path / "legacy_late_en.compact.sqlite3"
    legacy_db.write_bytes(out_db.read_bytes())

    conn = sqlite3.connect(legacy_db)
    conn.execute("DELETE FROM meta WHERE k = 'flag_has_en_exact'")
    raw_zblob = conn.execute("SELECT zblob FROM text_blocks WHERE block_id = ?", (bid,)).fetchone()[0]
    entries = _unpack_text_block(zstandard.ZstdDecompressor().decompress(raw_zblob))
    src_num, flags, ordinal, txt = entries[off]
    entries[off] = (src_num, flags & ~FLAG_HAS_EN, ordinal, txt)
    conn.execute(
        "UPDATE text_blocks SET zblob = ? WHERE block_id = ?",
        (zstandard.ZstdCompressor(level=9).compress(_pack_text_block(entries)), bid),
    )
    conn.commit()
    conn.close()

    with CompactCorpusReader(legacy_db) as r:
        assert r._flag_has_en_exact is False
        traced = []
        r.conn.set_trace_callback(traced.append)
        try:
            ordered = _rerank_sids(
                r,
                [plain_sid, late_sid],
                sort="learner",
                needle="図書館",
                seed=None,
                block_cache={},
            )
        finally:
            r.conn.set_trace_callback(None)
        assert ordered == [late_sid, plain_sid]
        assert any("translations" in sql for sql in traced)


def test_late_en_translation_patches_multiblock_with_zdict(tmp_path: Path) -> None:
    lic = {"id": "CC-BY-2.0-FR", "url": "https://creativecommons.org/licenses/by/2.0/fr/"}
    w1 = {
        "id": "doc_mb_1",
        "source_id": "tatoeba-ja",
        "native_id": "1",
        "language": "ja",
        "title": "MB1",
        "url": "https://example.org/mb1",
        "license": lic,
        "attribution": {"text": "MB1", "url": "https://example.org/mb1"},
        "revision": {"id": "1", "url": "https://example.org/mb1"},
        "language_origin": "original_japanese",
        "authorship": "human",
    }
    w2 = {**w1, "id": "doc_mb_2", "native_id": "2", "title": "MB2", "url": "https://example.org/mb2"}
    total = 120  # >= 96 rows so every-3rd-line sampling yields >= 32 samples (>4 KiB) to train zdict.
    sentences = []
    occs = []
    for i in range(total):
        txt = f"図書館で静かに長い物語の本を読みながらノートに感想を丁寧にまとめています。番号は{i:03d}番です。"
        sentences.append({
            "id": f"s_{i}",
            "language": "ja",
            "text": txt,
            "text_sha256": hashlib.sha256(txt.encode("utf-8")).hexdigest(),
        })
        occs.append({"id": f"occ_{i}", "sentence_id": f"s_{i}", "work_id": "doc_mb_1", "ordinal": i})
    z1 = _make_normalized_zip(tmp_path / "mb1.normalized.zip", [w1], sentences, occs, [])
    target_indices = [1, TEXT_BLOCK_SIZE - 1, TEXT_BLOCK_SIZE + 2]
    z2 = _make_normalized_zip(
        tmp_path / "mb2.normalized.zip",
        [w2],
        [sentences[i] for i in target_indices],
        [{"id": f"occ_late_{i}", "sentence_id": f"s_{i}", "work_id": "doc_mb_2", "ordinal": k} for k, i in enumerate(target_indices)],
        [
            {
                "id": f"tr_late_{i}",
                "sentence_id": f"s_{i}",
                "occurrence_id": f"occ_late_{i}",
                "language": "en",
                "text": f"Late translation {i}.",
                "license": lic,
                "attribution": {"text": "MB2", "url": "https://example.org/mb2"},
                "source_url": "https://example.org/mb2",
                "alignment": "human",
            }
            for i in target_indices
        ],
    )
    out_db = tmp_path / "mb_late_en.compact.sqlite3"
    build_compact_database([z1, z2], out_db)

    conn = sqlite3.connect(out_db)
    zdict_bytes = conn.execute("SELECT v FROM meta WHERE k = 'zdict_text'").fetchone()[0]
    conn.close()
    assert len(zdict_bytes) > 0

    with CompactCorpusReader(out_db) as r:
        for i in range(total):
            bid, off = divmod(i, TEXT_BLOCK_SIZE)
            _, flags, _, txt = r._read_text_block(bid)[off]
            assert txt == sentences[i]["text"]
            assert bool(flags & FLAG_HAS_EN) is (i in target_indices)


def test_compact_database_same_license_id_with_distinct_notices(tmp_path):
    """Two works sharing a license ID (e.g. CC-BY-4.0) with different notices must coexist."""
    def sent(sid: str, text: str) -> dict:
        return {
            "id": sid,
            "language": "ja",
            "text": text,
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        }

    base_lic = {"id": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}
    empty_notice_lic = {**base_lic, "notice": ""}
    kokkai_lic = {**base_lic, "notice": "Distributed by NII under CC BY 4.0; JP Copyright Act Art. 40(1)."}

    def work(wid: str, source_id: str, lic: dict) -> dict:
        return {
            "id": wid,
            "source_id": source_id,
            "native_id": wid,
            "language": "ja",
            "title": wid,
            "url": f"https://example.org/{wid}",
            "license": lic,
            "attribution": {"text": source_id, "url": f"https://example.org/{wid}"},
            "revision": {"id": "1"},
            "language_origin": "original_japanese",
            "authorship": "human",
        }

    s1 = sent("s1", "明日の会議は午前十時から始まります。")
    s2 = sent("s2", "資料はすでに全員へ共有しました。")
    s3 = sent("s3", "国民の生活を守るための議論を続けます。")
    z = _make_normalized_zip(
        tmp_path / "lic_notices.normalized.zip",
        [work("w1", "kaken-ja", base_lic), work("w2", "hokkaido-ja", empty_notice_lic), work("w3", "kokkai-giji-ja", kokkai_lic)],
        [s1, s2, s3],
        [
            {"id": "o1", "sentence_id": "s1", "work_id": "w1", "ordinal": 0},
            {"id": "o2", "sentence_id": "s2", "work_id": "w2", "ordinal": 0},
            {"id": "o3", "sentence_id": "s3", "work_id": "w3", "ordinal": 0},
        ],
        [],
    )
    out_db = tmp_path / "lic_notices.compact.sqlite3"
    build_compact_database([z], out_db)

    with CompactCorpusReader(out_db) as r:
        assert r.summary["counts"]["licenses"] == 2
        assert r.summary["counts"]["sentences"] == 3
        lics_by_source = {r.get_sentence(i)["work"]["source_id"]: r.get_sentence(i)["work"]["license"] for i in range(3)}
        assert lics_by_source["kaken-ja"] == base_lic
        assert lics_by_source["hokkaido-ja"] == base_lic
        assert lics_by_source["kokkai-giji-ja"] == kokkai_lic


def test_compact_database_chunked_posting_max_sid_and_disjoint_range(tmp_path):
    """Intersection across multi-chunk posting lists honors max_sid early exit and disjoint ranges."""
    from manabi_sentence_db.compact_database import POSTING_CHUNK_SIZE

    lic = {"id": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}
    w_early = {
        "id": "w_early",
        "source_id": "tatoeba-ja",
        "native_id": "e1",
        "language": "ja",
        "title": "Early",
        "url": "https://example.org/early",
        "license": lic,
        "attribution": {"text": "Early", "url": "https://example.org/early"},
        "revision": {"id": "1"},
        "language_origin": "original_japanese",
        "authorship": "human",
    }
    w_late = {**w_early, "id": "w_late", "source_id": "wikipedia-ja", "native_id": "l1"}

    # Build > POSTING_CHUNK_SIZE sentences so the posting list spans multiple Zstd chunks.
    n_early = 5
    n_late = POSTING_CHUNK_SIZE + 50
    sents = []
    occs = []
    for i in range(n_early):
        txt = f"図書館で静かに本を読みます{i}。"
        sents.append({"id": f"se_{i}", "language": "ja", "text": txt, "text_sha256": hashlib.sha256(txt.encode()).hexdigest()})
        occs.append({"id": f"oe_{i}", "sentence_id": f"se_{i}", "work_id": "w_early", "ordinal": i})
    for i in range(n_late):
        txt = f"図書館の歴史と日本の資料について詳しく解説する{i}。"
        sents.append({"id": f"sl_{i}", "language": "ja", "text": txt, "text_sha256": hashlib.sha256(txt.encode()).hexdigest()})
        occs.append({"id": f"ol_{i}", "sentence_id": f"sl_{i}", "work_id": "w_late", "ordinal": i})

    z = _make_normalized_zip(tmp_path / "chunked.normalized.zip", [w_early, w_late], sents, occs, [])
    out_db = tmp_path / "chunked.compact.sqlite3"
    build_compact_database([z], out_db, fts_mode="zstd-postings")

    with CompactCorpusReader(out_db) as r:
        # Early source match stops at max_sid without scanning late chunks
        early_res = r.search_with_meta("図書館", source_id="tatoeba-ja", limit=10)
        assert early_res["total_estimate"] == n_early
        assert len(early_res["results"]) == n_early
        # Disjoint range: 解説 only exists in late source (wikipedia-ja), never in tatoeba-ja
        disjoint = r.search_with_meta("解説", source_id="tatoeba-ja", limit=10)
        assert disjoint["total_estimate"] == 0
        assert disjoint["results"] == []

    from manabi_sentence_db.repack_compact import repack

    dense = tmp_path / "chunked.v3.sqlite3"
    repack(out_db, dense, workers=2)
    with CompactCorpusReader(out_db) as a, CompactCorpusReader(dense) as b:
        assert b.conn.execute("SELECT length(v) FROM meta WHERE k='zdict_text'").fetchone()[0]
        for sid in (0, 4, 5, 31, 32, 255, 256, 4095, 4096, n_early + n_late - 1):
            assert a.get_sentence(sid) == b.get_sentence(sid)
        assert b.search_with_meta("図書館", source_id="tatoeba-ja", limit=10) == early_res
        assert b.search_with_meta("解説", source_id="tatoeba-ja", limit=10) == disjoint
        assert a.search("図書館", offset=4096) == b.search("図書館", offset=4096)


def test_repack_serving_parity_and_no_clobber(tmp_path: Path):
    from manabi_sentence_db.repack_compact import repack

    v2 = tmp_path / "v2.sqlite3"
    v3 = tmp_path / "v3.sqlite3"
    build_compact_database(_sample_archives(tmp_path), v2, fts_mode="zstd-postings")
    original = v2.read_bytes()
    receipt = repack(v2, v3, workers=1)
    assert v2.read_bytes() == original
    assert receipt["schema_version"] == "compact-serving-v3"
    assert receipt["sha256"] == hashlib.sha256(v3.read_bytes()).hexdigest()
    assert receipt["sampled_ok"] == 4
    with CompactCorpusReader(v2) as a, CompactCorpusReader(v3) as b:
        assert a.summary["counts"] == b.summary["counts"]
        for sid in range(4):
            assert a.get_sentence(sid) == b.get_sentence(sid)
        queries = ["パン", "食べます", "パン en:bread", "日本", "パン -メロンパン"]
        assert a.search_many(queries) == b.search_many(queries)
        assert not b.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name='work_starts'"
        ).fetchone()
        queries = []
        b.conn.set_trace_callback(queries.append)
        b.get_sentence(2)
        assert not any("translations" in sql or "occurrence_blocks" in sql for sql in queries)

    with pytest.raises(FileExistsError):
        repack(v2, v3)
    with pytest.raises(FileExistsError):
        repack(v2, v2)
    link = tmp_path / "dangling"
    link.symlink_to(tmp_path / "unused")
    with pytest.raises(FileExistsError):
        repack(v2, link)
    with pytest.raises(DataError, match="compact-serving-v2"):
        repack(v3, tmp_path / "unpublished")
    assert not (tmp_path / "unpublished").exists()


def test_dense_codec_wide_values_non_bmp_and_repeated_works():
    from manabi_sentence_db.compact_codec import DenseBlock, pack_block, pack_pairs, unpack_pairs

    entries = [(0, 1, 42, "𠮷野家🍵"), (255, 17, 2**40, "A\u010a🙂")]
    works = [1, 2**34]
    block = DenseBlock(pack_block(entries, works))
    assert len(block) == 2
    assert block[-1] == entries[1]
    assert [block[i] for i in range(2)] == entries
    assert [block.work_num(i) for i in range(2)] == works
    pairs = [[0, 999], [127, 0], [127, 1], [2**34, 2**40]]
    assert unpack_pairs(pack_pairs(pairs)) == [tuple(row) for row in pairs]
    with pytest.raises(DataError):
        pack_pairs([[10, 0], [9, 1]])
    with pytest.raises(DataError):
        unpack_pairs(b"\x01\x80")


def test_large_hot_posting_reads_ranges_and_closes_handles(tmp_path: Path):
    from contextlib import ExitStack

    from manabi_sentence_db.compact_database import (
        _ChunkedPostingMembership,
        _iter_posting_chunks,
        _pack_posting_blob,
    )
    from manabi_sentence_db.repack_compact import repack

    v2, v3 = tmp_path / "v2", tmp_path / "v3"
    build_compact_database(_sample_archives(tmp_path), v2, fts_mode="zstd-postings")
    sids = sorted(random.Random(1).sample(range(60_000_000), 30_000))
    blob = _pack_posting_blob(sids, zstandard.ZstdCompressor())
    assert len(blob) > 32768
    conn = sqlite3.connect(v2)
    try:
        conn.execute("INSERT INTO hot_postings VALUES (?,?,?)", ("大規模", len(sids), blob))
        conn.commit()
    finally:
        conn.close()
    repack(v2, v3, workers=1)
    with CompactCorpusReader(v3) as reader:
        with ExitStack() as handles:
            df, stream = reader._lookup_posting("大規模", handles)
            assert df == len(sids)
            assert isinstance(stream, sqlite3.Blob)
            membership = _ChunkedPostingMembership(stream, reader._dctx_plain)
            assert membership.last_sid() == sids[-1]
            assert sids[9321] in membership
            chunks = _iter_posting_chunks(stream, reader._dctx_plain)
            assert [sid for chunk in chunks for sid in chunk] == sids
        with pytest.raises(sqlite3.ProgrammingError):
            stream.read()


def test_occurrence_block_boundaries():
    from manabi_sentence_db.compact_codec import (
        OCCURRENCE_BLOCK_SIZE,
        occurrence_pairs,
        pack_occurrences,
        pack_pairs,
    )

    n = OCCURRENCE_BLOCK_SIZE
    rows = {sid: pack_pairs([[sid, sid + 1]]) for sid in (0, n - 1, n, n + 1, 3 * n)}
    blocks = dict(pack_occurrences(rows))
    assert set(blocks) == {0, 1, 3}
    for sid in rows:
        assert occurrence_pairs(blocks[sid // n], sid % n) == [(sid, sid + 1)]
    with pytest.raises(DataError):
        occurrence_pairs(blocks[0], 3)


def test_dense_work_lines_and_contiguous_postings():
    from manabi_sentence_db.compact_database import (
        POSTING_CHUNK_SIZE,
        _ChunkedPostingMembership,
        _pack_posting_blob,
        _WorkLines,
    )

    lines = _WorkLines("一\n二\n三".encode())
    assert lines[2] == "三"
    assert lines.decoded == {2: "三"}
    assert lines[0] == "一"
    assert lines[1] == "二"
    with pytest.raises(DataError):
        lines[3]

    start = 123
    end = start + POSTING_CHUNK_SIZE
    blob = _pack_posting_blob(list(range(start, end + 1)) + [end + 2], zstandard.ZstdCompressor())
    check = _ChunkedPostingMembership(blob, zstandard.ZstdDecompressor())
    assert start - 1 not in check
    assert start in check and end - 1 in check
    assert check._cache == {0: range(start, end)}
    assert end in check and end + 1 not in check and end + 2 in check


def test_front_coded_terms_round_trip_and_misses():
    import struct

    from manabi_sentence_db.compact_terms import lookup_term, pack_terms, unpack_terms

    # Prefixes can end mid-codepoint or extend to the whole reference word.
    words = sorted(["天", "天上", "天上人", "天地", "天下", "太", "空", "𠮷野"])
    raw = bytearray()
    for n, word in enumerate(words, 1):
        key = word.encode()
        raw += struct.pack("<HII", len(key), n, n + 1) + key + b"\0" + bytes([1]) * n
    packed = pack_terms(words[0], bytes(raw))
    assert unpack_terms(words[0], packed) == raw
    for n, word in enumerate(words, 1):
        assert lookup_term(words[0], packed, word.encode()) == (n, b"\0" + b"\1" * n)
    for missing in ("", "天気", "𠮷", "太陽", "空気"):
        assert lookup_term(words[0], packed, missing.encode()) is None
    with pytest.raises(DataError):
        pack_terms("wrong", bytes(raw))
    with pytest.raises(DataError):
        unpack_terms(words[0], packed[:-1])


def test_v4_refinement_preserves_search_and_works(tmp_path):
    from manabi_sentence_db.repack_compact import repack

    v2, v3, v4 = [tmp_path / v for v in ("v2", "v3", "v4")]
    build_compact_database(_sample_archives(tmp_path), v2, fts_mode="zstd-postings")
    with pytest.raises(DataError, match="compact-serving-v3"):
        repack(v2, v4, refine=True)
    assert not v4.exists()
    repack(v2, v3, workers=1)
    receipt = repack(v3, v4, workers=1, refine=True)
    assert receipt["schema_version"] == "compact-serving-v4"
    with CompactCorpusReader(v3) as old, CompactCorpusReader(v4) as new:
        for sid in range(4):
            assert old.get_sentence(sid) == new.get_sentence(sid)
        queries = ["パン", "パン en:bread", "新しい", "日本", "パン -メロンパン", "星雲"]
        assert old.search_many(queries) == new.search_many(queries)
        assert new.search("パン")
        assert new.conn.execute("PRAGMA user_version").fetchone()[0] == 104
    with pytest.raises(FileExistsError):
        repack(v3, v4, refine=True)


def test_posting_intersection_matches_sorted_set_across_skip_boundaries():
    from manabi_sentence_db.compact_database import (
        POSTING_CHUNK_SIZE,
        _ChunkedPostingMembership,
        _decode_posting_prefix,
        _decode_varints,
        _encode_varints,
        _pack_posting_blob,
    )

    rng = random.Random(290)
    cctx = zstandard.ZstdCompressor()
    start = 1 << 21
    end = start + POSTING_CHUNK_SIZE
    for selected in (
        [4, 77, 511],
        list(range(start, end + 1)) + [end + 2, end + 7],
        sorted(rng.sample(range(5_000_000), 20_000)),
    ):
        blob = _pack_posting_blob(selected, cctx)
        posting = _ChunkedPostingMembership(blob, zstandard.ZstdDecompressor())
        sids = sorted(set(selected[::7]) | {0, start - 1, start, end, end + 1, 1 << 26})
        assert list(posting.matching(sids)) == sorted(set(selected).intersection(sids))
        assert len(posting._cache) <= 1
        for sid in reversed(selected[::901]):
            assert sid in posting
            assert len(posting._cache) == 1
        assert list(posting.matching([])) == []
        for size in (0, 1, POSTING_CHUNK_SIZE - 1, POSTING_CHUNK_SIZE + 1):
            assert _decode_posting_prefix(blob, zstandard.ZstdDecompressor(), size) == selected[:size]
        assert _decode_varints(_encode_varints(selected)) == selected
        assert _decode_varints(_encode_varints(selected), limit=3) == selected[:3]
    run = list(range(start, end, 3))
    assert _decode_varints(_encode_varints(run)) == run


def test_v4_dictionary_routing_meets_exact_block_payload():
    from manabi_sentence_db.compact_codec import BlockDecoder, pack_block
    from manabi_sentence_db.refine_compact import _Transcoder

    rows = [(0, 0, i, f"{i}番目の文です。") for i in range(32)]
    raw = pack_block(rows, [1] * 32)
    dictionary = zstandard.train_dictionary(
        4096, [raw + str(i).encode() for i in range(100)], k=64, d=8, steps=1, threads=1
    )
    encoder = _Transcoder("text_blocks", {0: 3}, None, {3: dictionary.as_bytes()}, 3)
    key, payload = encoder.encode(99, raw)
    assert key == 99 and payload[0] == 3
    decoder = BlockDecoder({"zdict_text.3": dictionary}, "zdict_text")
    assert decoder.decompress(payload) == raw
    with pytest.raises(DataError):
        decoder.decompress(b"\x07" + payload[1:])


def test_refined_work_block_boundaries(tmp_path):
    from manabi_sentence_db.repack_compact import repack

    works, sentences, occurrences = [], [], []
    for i in range(97):
        url = f"https://example.org/doc/{i}"
        text = f"資料の番号は{i}です。"
        works.append({
            "id": f"w{i}", "source_id": "tatoeba-ja", "native_id": str(i),
            "language": "ja", "title": f"資料{i}", "url": url,
            "license": {"id": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"},
            "attribution": {"text": f"author {i}", "url": url},
        })
        sentences.append({
            "id": f"s{i}", "language": "ja", "text": text,
            "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
        })
        occurrences.append({
            "id": f"o{i}", "sentence_id": f"s{i}", "work_id": f"w{i}", "ordinal": 0,
        })
    archive = _make_normalized_zip(tmp_path / "works.zip", works, sentences, occurrences, [])
    v2, v3, v4 = (tmp_path / name for name in ("v2", "v3", "v4"))
    build_compact_database([archive], v2, fts_mode="zstd-postings")
    repack(v2, v3, workers=1)
    repack(v3, v4, workers=1, refine=True)
    with CompactCorpusReader(v3) as before, CompactCorpusReader(v4) as after:
        assert after.summary["work_block_size"] == 32
        assert after.conn.execute("SELECT count(*) FROM work_blocks").fetchone()[0] == 4
        for sid in range(97):
            assert after.get_sentence(sid) == before.get_sentence(sid)


@pytest.fixture(scope="module")
def phrase_codec(tmp_path_factory):
    import importlib
    import shutil
    import sys

    from manabi_sentence_db.build_phrase_codec import build

    if importlib.util.find_spec("_manabi_phrases") is None:
        if not shutil.which("c++"):
            pytest.skip("v5 requires a C++17 compiler")
        output = tmp_path_factory.mktemp("native") / "codec"
        build(output)
        with pytest.MonkeyPatch.context() as patch:
            patch.syspath_prepend(str(output))
            yield importlib.import_module("_manabi_phrases")
            sys.modules.pop("_manabi_phrases", None)
    else:
        yield importlib.import_module("_manabi_phrases")


def test_v5_roundtrip(tmp_path, phrase_codec):
    from manabi_sentence_db.repack_compact import repack

    v2, v3, v4, v5 = [tmp_path / v for v in ("v2", "v3", "v4", "v5")]
    build_compact_database(_sample_archives(tmp_path), v2, fts_mode="zstd-postings")
    with pytest.raises(DataError, match="compact-serving-v4"):
        repack(v2, v5, phrases=True)
    repack(v2, v3, workers=1)
    repack(v3, v4, workers=1, refine=True)
    assert repack(v4, v5, workers=1, phrases=True)["schema_version"] == "compact-serving-v5"
    v6 = tmp_path / "v6"
    assert repack(v5, v6, workers=1, streams=True)["schema_version"] == "compact-serving-v6"
    with CompactCorpusReader(v5) as old, CompactCorpusReader(v6) as new:
        assert new.conn.execute("pragma user_version").fetchone()[0] == 106
        for sid in range(old.summary["counts"]["sentences"]):
            assert old.get_sentence(sid) == new.get_sentence(sid)
        assert old.search("パン") == new.search("パン")
    with pytest.raises(FileExistsError):
        repack(v4, v5, phrases=True)
    with CompactCorpusReader(v4) as old, CompactCorpusReader(v5, mmap_bytes=0) as new:
        assert new.conn.execute("pragma user_version").fetchone()[0] == 105
        for sid in range(old.summary["counts"]["sentences"]):
            assert old.get_sentence(sid) == new.get_sentence(sid)
        queries = ["パン", "パン en:bread", "新しい", "日本", "パン -メロンパン", "星雲"]
        assert old.search_many(queries) == new.search_many(queries)
        new.get_sentence(0)["work"]["license"].clear()
        assert new.get_sentence(0) == old.get_sentence(0)


def test_phrase_restarts_unicode_and_invalid_frames(phrase_codec):
    from manabi_sentence_db.pack_phrases import codes
    from manabi_sentence_db.phrase_codec import PhraseRows

    codec = phrase_codec
    model = codes({b"": 1, "東京".encode("utf-16le"): 120, b"\n\0": 2})
    book = codec.load(model, True)
    for n in (1, 7, 8, 9, 16, 31, 32):
        rows = [f"東京𠮷😀 {i}\0" for i in range(n)]
        data = codec.encode(book, "\n".join(rows).encode("utf-16le"))
        restored = PhraseRows((codec.decode, codec.load(model)), data, n)
        assert restored[-1] == rows[-1]
        if n > 8:
            assert restored.rows[0] is None
        assert list(restored) == rows
    with pytest.raises(ValueError):
        codec.load(model[:-1])
    with pytest.raises(ValueError):
        codec.decode(book, b"\x08\0\0\0")
    with pytest.raises(ValueError):
        codec.encode(book, b"odd")
    with pytest.raises(DataError):
        PhraseRows((codec.decode, book), data[:-1], 32)


def test_adaptive_gaps_across_chunks(phrase_codec):
    import struct

    from manabi_sentence_db.compact_database import (
        _ChunkedPostingMembership,
        _encode_varints,
        _iter_posting_chunks,
    )
    from manabi_sentence_db.phrase_codec import PostingDecoder

    codec = phrase_codec
    book = codec.gap_load(struct.pack("<32H", *range(128, 4097, 128)) * 32)
    rng = random.Random(708)
    sids = [0]
    for i in range(8555):
        sids.append(sids[-1] + (1 << 25 if i % 500 == 0 else rng.randint(1, 20000)))
    chunks = [sids[i : i + 4096] for i in range(0, len(sids), 4096)]
    payloads = [b"\xa5" + codec.encode_gaps(book, _encode_varints(x)) for x in chunks]
    header = struct.pack("<BH", 1, len(chunks)) + b"".join(
        struct.pack("<II", x[0], 2 * len(data) + 1)
        for x, data in zip(chunks, payloads, strict=True)
    )
    decoder = PostingDecoder(zstandard.ZstdDecompressor(), book)
    blob = header + b"".join(payloads)
    assert list(_iter_posting_chunks(blob, decoder)) == chunks
    assert [
        sid for chunk in _iter_posting_chunks(blob, decoder, stream=True) for sid in chunk
    ] == sids
    membership = _ChunkedPostingMembership(blob, decoder)
    assert membership.last_sid() == sids[-1]
    assert list(membership.matching(sids[::11])) == sids[::11]
    assert decoder.gaps(payloads[0], 0, 5, True) == sids[:5]
    with pytest.raises(ValueError):
        codec.decode_gaps(book, payloads[0][1:-1], 0, 4096)
    with pytest.raises(ValueError):
        codec.gap_load(bytes(2048))


def test_work_templates_only_replace_exact_matches():
    from manabi_sentence_db.work_templates import _pack, _parts, restore

    url = "https://example.org/123456789.pdf"
    row = [
        42,
        11,
        "w9:e0.2:123:123456789",
        "example PDF (123456789)",
        "123456789@build",
        "",
        1,
        1,
        url,
        "出典：" + url,
        "https://example.org/license",
        url,
        "",
    ]
    raw = canonical_json(row)
    template, _, _ = _parts(raw, row)
    templates = (template,)
    ids = {template: b"0"}
    packed = _pack(raw, templates, ids)
    assert len(packed) < len(raw)
    assert restore(packed, templates) == raw
    row[-1] = "different"
    changed = canonical_json(row)
    assert _pack(changed, templates, ids) == changed


def test_stream_fields_and_restarts(phrase_codec):
    import struct

    from manabi_sentence_db.compact_codec import DenseBlock, pack_block
    from manabi_sentence_db.pack_phrases import codes, split_block
    from manabi_sentence_db.stream_codec import StreamRows, _short_groups

    codec = phrase_codec
    model = codec.gap_load(struct.pack("<32H", *range(128, 4097, 128)) * 32)
    entries = [(4, i, (i % 16) * 300, f"今日は第{i}回😀") for i in range(32)]
    works = [250000 + (i // 16) * 300 for i in range(32)]
    head, text = split_block(pack_block(entries, works))
    packed = codec.pack_header(model, head)
    assert packed
    assert codec.unpack_header(model, head[9:10] + head[1:4] + packed) == head
    assert codec.pack_header(model, head[:9] + b"\xff" + head[10:]) is None
    entries[0] = (4, 0, 2**40, "大")
    wide, _ = split_block(pack_block(entries, works))
    assert codec.pack_header(model, wide) is None
    entries[0] = (4, 0, 0, "今日は第0回😀")
    with pytest.raises(ValueError):
        codec.unpack_header(model, packed[:4])
    book = codec.load(codes({b"": 1, b"\n\0": 4, "今日".encode("utf-16le"): 8}), True)
    groups = _short_groups(codec.encode(book, text))
    result = DenseBlock(head, StreamRows((codec.decode, book), groups))
    assert result[-1] == entries[-1]
    assert list(result) == entries
    with pytest.raises(ValueError):
        codec.decode(book, groups[:-1], 3)


def test_stream_rare_selective_lookup(phrase_codec):
    import struct

    from manabi_sentence_db.compact_database import _encode_varints
    from manabi_sentence_db.compact_terms import pack_terms
    from manabi_sentence_db.stream_codec import RareDecoder, _parts

    model = phrase_codec.gap_load(struct.pack("<32H", *range(128, 4097, 128)) * 32)
    words = ["京都", "京都府", "京都市"]
    ids = [[0], [1100, 17000000], list(range(1, 129))]
    raw = bytearray()
    for key, values in zip(words, ids, strict=True):
        payload = b"\0" + _encode_varints(values)
        raw.extend(
            struct.pack("<HII", len(key.encode()), len(values), len(payload))
            + key.encode()
            + payload
        )
    block = pack_terms(words[0], bytes(raw))
    keys, lists = _parts(block)
    k = zstandard.compress(keys)
    blob = struct.pack("<BH", len(words), len(k)) + k + phrase_codec.pack_lists(model, lists)
    decoder = RareDecoder({"streams": model}, zstandard.ZstdDecompressor())
    assert decoder.decompress(blob) == block
    for key, values in zip(words, ids, strict=True):
        assert decoder.lookup(words[0], blob, key.encode()) == (
            len(values),
            b"\0" + _encode_varints(values),
        )
    assert decoder.lookup(words[0], blob, "京都駅".encode()) is None
    with pytest.raises(ValueError):
        decoder.decompress(blob[:-2])


def test_sparse_fences_match_indexed_predecessors():
    from contextlib import closing

    from manabi_sentence_db.grouped_index import rare_block, write_fences

    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE term_blocks(first_term TEXT NOT NULL, zblob BLOB)")
        rows = [(f"あ{i:03}", bytes([i])) for i in range(0, 110, 2)]
        db.executemany("INSERT INTO term_blocks VALUES (?,?)", rows)
        write_fences(db)
        for term in ["a", *(f"あ{i:03}" for i in range(112)), "最後"]:
            expected = db.execute(
                "SELECT zblob,first_term FROM term_blocks WHERE first_term<=? "
                "ORDER BY first_term DESC LIMIT 1",
                (term,),
            ).fetchone()
            assert rare_block(db, term) == expected


def test_confirmed_intersections_resume_and_stay_bounded(monkeypatch):
    from collections import OrderedDict
    from itertools import islice
    from types import SimpleNamespace

    from manabi_sentence_db import grouped_index

    starts = []

    def visit(reader, rows, low, high, block_cache):
        starts.append(low)
        yield from range(low, high + 1)

    monkeypatch.setattr(grouped_index, "_later", visit)
    reader = SimpleNamespace(_group_hits=OrderedDict())

    def matches(term):
        return grouped_index._confirmed(reader, [(term, b"", 3)], 2048, 4096)

    assert list(islice(matches("東京"), 3)) == [2048, 2049, 2050]
    assert list(matches("東京")) == list(range(2048, 4097))
    assert list(matches("東京")) == list(range(2048, 4097))
    assert starts == [2048, 2051, 3072]
    for i in range(20):
        assert next(matches(str(i))) == 2048
    assert len(reader._group_hits) == 16


def test_rare_location_collision_and_long_offset(phrase_codec):
    import struct
    from types import SimpleNamespace

    from manabi_sentence_db import term_locations
    from manabi_sentence_db.stream_codec import RareDecoder

    model = phrase_codec.gap_load(struct.pack("<32H", *range(128, 4097, 128)) * 32)
    # Force the same directory tag for two keys in different sentences.
    tag = term_locations._tag(b"abc", 3)
    key = next(
        f"{n:03}" for n in range(1000) if term_locations._tag(f"{n:03}".encode(), 3) == tag
    )
    payload = phrase_codec.pack_lists(model, bytes([3, 1, 1, 1, 0, 1, 2]))
    original = struct.pack("<BH", 3, 8) + bytes(8) + payload
    positions = bytes([0, 255, tag, 1, tag, 2])
    blob = term_locations.encode(0, original, positions)
    assert blob[0] == 131
    block = SimpleNamespace(texts=["first", "🍵abc", "京都" + key])
    reader = SimpleNamespace(
        _dctx_terms=RareDecoder({"streams": model}, zstandard.ZstdDecompressor()),
        _read_text_block=lambda _: block,
    )
    assert term_locations.lookup(reader, "first", blob, key, key.encode()) == (1, b"\0\2")
    block.texts[2] = "京都abc"
    assert term_locations.lookup(reader, "first", blob, key, key.encode()) is None
    assert term_locations.encode(0, original, positions[:-1] + b"\xff") == original


def test_native_group_matching_and_boundaries(phrase_codec):
    import struct

    from manabi_sentence_db.compact_database import (
        _ChunkedPostingMembership,
        _encode_varints,
        _pack_posting_blob,
    )
    from manabi_sentence_db.phrase_codec import PostingDecoder

    codec = phrase_codec
    raw = "東京駅\n東京都の京都\n東京と京都\n🍵東京\n東東京".encode("utf-16le")
    terms = ("東京".encode("utf-16le"), "京都".encode("utf-16le"))
    assert codec.row_mask(terms, raw) == 4
    assert codec.row_mask(terms[:1], raw) == 12
    ids = list(range(0, 18000, 2))
    blob = _pack_posting_blob(ids, zstandard.ZstdCompressor())
    model = codec.gap_load(struct.pack("<32H", *range(128, 4097, 128)) * 32)
    tester = _ChunkedPostingMembership(blob, PostingDecoder(zstandard.ZstdDecompressor(), model))
    assert list(tester.within(8189, 8195)) == [8190, 8192, 8194]
    assert list(tester.matching([0, 2, 2, 3, 8192, 18000])) == [0, 2, 2, 8192]
    assert len(tester._cache) == 1
    assert next(iter(tester._cache.values())).nbytes <= 16384
    for invalid in (b"\x80", b"\0\0", _encode_varints(range(4097))):
        with pytest.raises(ValueError):
            codec.decode_varints(invalid, True)


def test_reject_truncated_group_and_skip_directories():
    import struct

    from manabi_sentence_db.compact_database import _parse_posting_index
    from manabi_sentence_db.grouped_index import split

    for data in (b"", b"\x02", b"\x03", struct.pack("<BBII", 2, 3, 17, 1) + b"ab"):
        with pytest.raises(DataError):
            split(data)
    for data in (b"\1", b"\1\1\0", struct.pack("<BHII", 1, 1, 0, 4) + b"x"):
        with pytest.raises(DataError):
            _parse_posting_index(data)


def _check_group_transitions(lean, reader, codec):
    """Force different cutoffs and every driver width over the same real text."""
    from array import array
    from contextlib import ExitStack
    from itertools import chain, islice

    from manabi_sentence_db.compact_database import _iter_posting_chunks, _pack_posting_blob
    from manabi_sentence_db.grouped_index import matching_ids, split

    count = reader.summary["counts"]["sentences"]
    allowed = list(range(0, count, 2))
    expected = set(allowed)
    rows = [(len(allowed), "_en", _pack_posting_blob(allowed, zstandard.ZstdCompressor()))]
    cuts = set()
    for term, shift, cutoff in (("東京", 3, 128), ("電車", 5, 512), ("仕事", 7, 1024)):
        with ExitStack() as stack:
            df, blob = lean._lookup_posting(term, stack)
            chunks = list(_iter_posting_chunks(blob, lean._dctx_postings))
        expected.intersection_update(chain.from_iterable(chunks))
        packed = tuple(array("I", chunk).tobytes() for chunk in chunks)
        grouped = codec.group_posting(reader._models["gaps"], packed, shift, cutoff)
        cuts.add(split(grouped)[3])
        rows.append((df, term, grouped))
    assert cuts == {128, 512, 1024}
    hits = sorted(expected)
    assert all(
        any(lo <= sid < hi for sid in hits)
        for lo, hi in ((0, 128), (128, 512), (512, 1024), (1024, count))
    )
    for i in range(len(rows)):
        order = rows[i:] + rows[:i]
        cache = {}
        reader._group_hits.clear()
        reader._text_lru.clear()

        def matches():
            return matching_ids(reader, order, 4096, cache)

        # Stop within a group and resume, including an exact primary list.
        n = next(j + 1 for j, sid in enumerate(hits) if sid >= 1024)
        assert list(islice(matches(), n)) == hits[:n]
        assert list(matches()) == hits
        assert list(matches()) == hits
        assert set(cache) == {sid // 32 for sid in hits if sid >= 128}
        for sid in hits:
            if sid >= 128:
                texts = cache[sid // 32].texts
                # Inspect the lazy slots directly. Accessing texts[index]
                # would hide a missing promotion by re-decoding the group.
                assert getattr(texts, "rows", texts)[sid % 32] == lean.get_sentence(sid)["text"]


def test_page_packing_preserves_every_record():
    from manabi_sentence_db.stream_codec import _packed_rows

    rng = random.Random(88)
    rows = [(f"語{i}", i + 129, bytes(rng.randint(10, 65000))) for i in range(450)]
    assert sorted(_packed_rows(rows)) == sorted(rows)


def test_lean_rewrites_routed_dictionary_and_preserves_phrase_records():
    from contextlib import closing
    from types import SimpleNamespace

    from manabi_sentence_db.compact_codec import BlockDecoder
    from manabi_sentence_db.lean_compact import _rewrite

    rng = random.Random(49)
    rows = [b"repeated text " * 50 + rng.randbytes(900) for _ in range(900)]
    book = zstandard.ZstdCompressionDict(rng.randbytes(256 * 1024))
    encoder = zstandard.ZstdCompressor(dict_data=book)
    with closing(sqlite3.connect(":memory:")) as source, closing(sqlite3.connect(":memory:")) as db:
        for conn in (source, db):
            conn.execute("CREATE TABLE text_blocks(block_id INTEGER PRIMARY KEY,zblob BLOB)")
        db.execute("CREATE TABLE meta(k TEXT PRIMARY KEY,v BLOB)")
        source.executemany(
            "INSERT INTO text_blocks VALUES (?,?)",
            ((i, b"\x03" + encoder.compress(row)) for i, row in enumerate(rows)),
        )
        source.execute("INSERT INTO text_blocks VALUES (900, X'FE00')")
        reader = SimpleNamespace(conn=source, _models={"zdict_text.3": book, "zdict_text.4": book})
        _rewrite(db, reader, "text_blocks", "zdict_text", 2, 3)
        models = dict(db.execute("SELECT * FROM meta"))
        assert list(models) == ["zdict_text.3"]
        assert len(models["zdict_text.3"]) <= 128 * 1024
        decoder = BlockDecoder(
            {"zdict_text.3": zstandard.ZstdCompressionDict(models["zdict_text.3"])}, "zdict_text"
        )
        result = list(db.execute("SELECT zblob FROM text_blocks ORDER BY block_id"))
        assert result[-1] == (b"\xfe\x00",)
        assert [decoder.decompress(blob) for (blob,) in result[:-1]] == rows


def test_resident_script_runs_chunk_boundaries_and_integrity(tmp_path, phrase_codec, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    from manabi_sentence_db.compact_database import _iter_posting_chunks
    from manabi_sentence_db.repack_compact import repack

    work = {
        "id": "w",
        "source_id": "tatoeba-ja",
        "native_id": "1",
        "language": "ja",
        "title": "Example",
        "url": "https://example.org",
        "license": {"id": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"},
        "attribution": {"text": "Example", "url": "https://example.org"},
    }
    sentences, occurrences = [], []
    rng = random.Random(87)
    for i in range(4171):
        text = f"図書館。図書館から東京へ。ABC42、カレー、🍵。{i}。"
        if i % 3 == 1:
            text += "写真。"
        if i % 17 == 1:
            text += "東京駅。"
        if rng.randrange(6) == 0:
            text += "仕事。"
        if rng.randrange(4) == 0:
            text += "電車。"
        sentences.append(
            {
                "id": f"s{i}",
                "language": "ja",
                "text": text,
                "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            }
        )
        occurrences.append({"id": f"o{i}", "sentence_id": f"s{i}", "work_id": "w", "ordinal": i})
    translations = [
        {
            "id": f"tr{i}",
            "sentence_id": f"s{i}",
            "occurrence_id": f"o{i}",
            "language": "en",
            "text": f"Library number {i}",
            "license": work["license"],
            "attribution": work["attribution"],
            "source_url": work["url"],
            "alignment": "human",
        }
        for i in range(40)
    ]
    archive = _make_normalized_zip(
        tmp_path / "index.zip", [work], sentences, occurrences, translations
    )
    v2, v3, v4, v5, v6, v7 = [tmp_path / str(i) for i in range(2, 8)]
    build_compact_database([archive], v2, fts_mode="zstd-postings")
    for previous, current, options in (
        (v2, v3, {}),
        (v3, v4, {"refine": True}),
        (v4, v5, {"phrases": True}),
        (v5, v6, {"streams": True}),
        (v6, v7, {"resident": True}),
    ):
        repack(previous, current, workers=2, **options)
    lean = tmp_path / "lean"
    repack(v6, lean, workers=2, lean=True)
    v8 = tmp_path / "v8"
    with monkeypatch.context() as patch:
        patch.setattr("manabi_sentence_db.grouped_index._PREFIX", 128)
        repack(lean, v8, workers=2, grouped=True)
    with CompactCorpusReader(lean) as old, CompactCorpusReader(v8) as new:
        assert new.conn.execute("PRAGMA user_version").fetchone()[0] == 108
        assert new.conn.execute(
            "SELECT count(*) FROM hot_postings WHERE substr(blob,1,1)=X'02'"
        ).fetchone()[0] > 0
        _check_group_transitions(old, new, phrase_codec)
        for query in ("仕事", "電車 仕事", "電車 東京", "写真 仕事", "電車 source:tatoeba-ja"):
            for offset in (0, 99, 150, 1330, 4100):
                options = dict(offset=offset, limit=5, sort="none")
                assert new.search_with_meta(query, **options) == old.search_with_meta(query, **options)
        assert new._hot is None
        for sid in range(40):
            item = new.get_sentence(sid)
            item["translations"][0]["license"]["id"] = "edited"
            item["translations"][0]["attribution"]["text"] = "edited"
            assert new.get_sentence(sid) == old.get_sentence(sid)
        assert len(new._translation_lru) == 32
        assert new.search_with_meta('"library number"', lang="en") == old.search_with_meta(
            '"library number"', lang="en"
        )
    with CompactCorpusReader(v6) as old, CompactCorpusReader(lean) as disk:
        assert disk.conn.execute("PRAGMA mmap_size").fetchone() in (None, (0,))
        assert disk.conn.execute("PRAGMA cache_size").fetchone() == (-1024,)
        assert disk.search_with_meta("図書館 東京") == old.search_with_meta("図書館 東京")
        assert disk.get_sentence(4100) == old.get_sentence(4100)
        assert disk._hot is None
        assert disk.conn.execute(
            "SELECT length(blob) FROM hot_postings WHERE term='図書館'"
        ).fetchone()[0] > 0
        with monkeypatch.context() as patch:
            patch.setattr("manabi_sentence_db.compact_database._QUERY_BLOCK_LIMIT", 2)
            scratch = {}
            expected = old.search_with_meta("図書館 -写真", offset=100)
            assert disk.search_with_meta("図書館 -写真", offset=100, _block_cache=scratch) == expected
            assert 0 < len(scratch) <= 2
    with CompactCorpusReader(v6) as old, CompactCorpusReader(v7, preload_index=False) as new:
        assert new.conn.execute("PRAGMA user_version").fetchone()[0] == 107
        assert new.get_sentence(4100) == old.get_sentence(4100)
        assert new._hot is None
        assert new.conn.execute("SELECT blob FROM hot_postings WHERE term='図書館'").fetchone() == (
            b"",
        )
        for term in (
            "図書館",
            "東京",
            "東京駅",
            "から",
            "カレー",
            "ABC42",
            "写真",
            "東京 写真",
            "写真 source:tatoeba-ja",
            "図書館 -写真",
        ):
            assert old.search_with_meta(term) == new.search_with_meta(term)
        assert new.search("図書館", offset=4100) == old.search("図書館", offset=4100)
        for term, df, blob in old.conn.execute("SELECT * FROM hot_postings"):
            n, data = new._hot[term]
            assert n == df
            assert list(_iter_posting_chunks(blob, old._dctx_postings)) == list(
                _iter_posting_chunks(data, new._dctx_postings)
            )

        def query(_):
            with CompactCorpusReader(v7) as reader:
                assert reader._hot is new._hot
                return reader.search("図書館", limit=1)

        with ThreadPoolExecutor(4) as pool:
            assert list(pool.map(query, range(12))) == [old.search("図書館", limit=1)] * 12
    with sqlite3.connect(v7) as db:
        db.execute("UPDATE meta SET v=X'01' WHERE k='resident_sha256'")
    db.close()
    with pytest.raises(DataError, match="do not match"):
        CompactCorpusReader(v7)
