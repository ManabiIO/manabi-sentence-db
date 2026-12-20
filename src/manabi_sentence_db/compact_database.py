"""Compile normalized v2 ZIP archives into an immutable, super-compact SQLite DB.

Designed for read-only server deployment (`?mode=ro&immutable=1`) with atomic
file-swap reloads:
  - Sentence text stored in article-ordered blocks (`block_size=32`) compressed
    with a trained 112 KiB Zstandard dictionary (~49-60 B/sentence), including
    lossless full integer `ordinal` and packed metadata (`source_num`,
    `char_len`, `prev`/`next` gap flags, `has_en`, `is_wiki`).
  - Adjacent prev/next context sentences live in the same decompressed block
    with explicit gap bits preserving withheld-sentence boundaries.
  - Work provenance (`title`, `native_id`, `revision`, `license`, `attribution`)
    is template-deduplicated and Zstd-blocked (~25 B/work), with verbatim
    fallbacks so every source round-trips losslessly.
  - Custom `zstd-postings` search engine (4,096-docID skip-chunked Zstd-compressed
    delta-varints + 64-term Zstd-blocked cold dictionary + lazy skip-chunk
    intersection + learner-oriented reranking), plus optional stock SQLite FTS5.
  - Optional vocabulary-preserving Wikipedia pruning (`--max-wiki-per-token K`)
    that retains 100% of non-Wikipedia sources plus up to K Wikipedia sentences
    per content token/kanji.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import sqlite3
import struct
import tempfile
import threading
import zipfile
from array import array
from bisect import bisect_left, bisect_right
from collections import Counter, OrderedDict
from contextlib import ExitStack, closing
from datetime import datetime, timezone
from itertools import accumulate, chain, islice
from pathlib import Path
from typing import Callable
from urllib.parse import quote, urlencode

import zstandard

from .compact_codec import (
    DENSE_VERSION,
    OCCURRENCE_BLOCK_SIZE,
    REFINED_VERSION,
    REFINED_WORK_SIZE,
    BlockDecoder,
    DenseBlock,
    occurrence_pairs,
)
from .compact_terms import lookup_term
from .grouped_index import (
    CONTEXT_VERSION,
    GROUPED_VERSION,
    LOCAL_VERSION,
    intersect,
    matching_ids,
    rare_block,
    require_codec,
)
from .phrase_codec import PHRASE_VERSION, PhraseDecoder, PhraseWorks, PostingDecoder, load_models
from .resident_index import RESIDENT_VERSION, shared
from .serialization import DataError, canonical_json, sha256_file
from .stream_codec import STREAM_VERSION, RareDecoder, StreamDecoder

SCHEMA_VERSION = "compact-serving-v2"
TEXT_BLOCK_SIZE = 32
WORK_BLOCK_SIZE = 64
ZDICT_BYTES = 112 * 1024
ZDICT_TR_BYTES = 32 * 1024
POSTING_CHUNK_SIZE = 4096
HOT_POSTING_MIN_DF = 128
COLD_TERM_BLOCK_SIZE = 64

FLAG_HAS_PREV = 1 << 0
FLAG_HAS_NEXT = 1 << 1
FLAG_HAS_EN = 1 << 2
FLAG_HAS_MULTI = 1 << 3
FLAG_IS_WIKI = 1 << 4

_ORIGIN_TO_CODE = {"unknown": 0, "original_japanese": 1, "human_translation": 2}
_CODE_TO_ORIGIN = {v: k for k, v in _ORIGIN_TO_CODE.items()}
_AUTHOR_TO_CODE = {"unknown": 0, "human": 1}
_CODE_TO_AUTHOR = {v: k for k, v in _AUTHOR_TO_CODE.items()}

# Learner-first source tier ranking (lower = shown earlier in search results).
SOURCE_TIERS: dict[str, int] = {
    "talpco-ja": 0,
    "jec-basic-ja": 0,
    "tatoeba-ja": 0,
    "ami-meeting-ja": 0,
    "storybooks-japan-ja": 0,
    "storybooks-japan-by4-ja": 0,
    "flores200-ja": 0,
    "yahoo-conversation-ja": 0,
    "jcommonsenseqa-ja": 0,
    "jnli-ja": 0,
    "yahoo-visual-genome-ja": 0,
    "quasi-reviews-ja": 0,
    "realpersonachat-ja": 1,
    "recommind-ja": 1,
    "jmrd-ja": 1,
    "jmultiwoz-ja": 1,
    "asdc-main-ja": 1,
    "mrmp-ja": 1,
    "yahoo-vfd-ja": 1,
    "massive-ja": 1,
    "jsquad-ja": 1,
    "jaquad-ja": 1,
    "stair-captions-ja": 1,
    "yj-captions-ja": 1,
    "yodas-youtube-ja": 1,
    "ja-stackoverflow-ja": 2,
    "ja-stackoverflow-by-sa3-ja": 2,
    "mdn-ja": 2,
    "wikivoyage-ja": 2,
    "wikibooks-ja": 2,
    "alt-parallel-ja": 2,
    "wikinews-ja": 2,
    "scp-jp-aptitude-ja": 2,
    "scp-jp-duck-merchant-ja": 2,
    "scp-jp-fixed-point-ja": 2,
    "scp-jp-id-photo-ja": 2,
    "scp-jp-shaving-ja": 2,
    "scp-jp-all-ja": 2,
    "warp-gov-html-ja": 2,
    "warp-gov-html-v4-ja": 2,
    "warp-gov-html-extra-ja": 2,
    "warp-gov-pdf-ja": 2,
    "warp-gov-pdf-e02-ja": 2,
    "warp-gov-pdf-extra-ja": 2,
    "kokkai-giji-ja": 2,
    "wikipedia-talk-ja": 2,
    "wikipedia-project-ja": 2,
    "kaken-ja": 3,
    "wikipedia-kyoto-ja": 3,
    "wikipedia-ja": 3,
}

# Clean script-run Japanese tokenizer (no [noun+particle] combinatorial explosion,
# no ultra-long kana/ASCII garbage, no pure-digit noise):
#   - pure kanji runs (1..12 chars, bounded — never sliced mid-word)
#   - pure katakana runs (2..16 chars, bounded)
#   - hiragana runs (2..12 chars, bounded)
#   - alphabetic ASCII words (2..16 chars, starts with letter, bounded)
_RAW_RUN_RE = re.compile(
    r"[\u4e00-\u9fff々]+"
    r"|[ァ-ヴー]+"
    r"|[ぁ-ゖ]+"
    r"|[A-Za-z0-9]+"
)
_KANJI_RUN_RE = re.compile(r"[\u4e00-\u9fff々]{1,12}|[ァ-ヴー]{2,16}")
_KANJI_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
_FULL_KANJI_RUN_RE = re.compile(r"[\u4e00-\u9fff々]+")

# Precision-hardened learner-pruning & uncommon-name detectors (Wikipedia only).
_BIO_LEAD_RE = re.compile(
    r"[（(][^）)]{1,50}(?:1[0-9]{3}|20[0-2][0-9])年[^）)]{0,50}[-−–〜~][^）)]*[）)]\s*は[、，]"
    r"|[（(][ぁ-ゖァ-ヴー・ 　]{2,35}[、，]\s*(?:生没年不詳|(?:1[0-9]{3}|20[0-2][0-9])年[^）)]{0,30}(?:生|没|死去|生まれ))[^）)]*[）)]\s*は[、，]"
)
_KATA_DOT_RE = re.compile(r"[ァ-ヴー]{2,}(?:[・＝=][ァ-ヴー]{2,})+")
_SPACE_NAME_RE = re.compile(
    r"(?<![\u4e00-\u9fff])[\u4e00-\u9fff]{1,3}[ 　][\u4e00-\u9fff]{1,3}(?![\u4e00-\u9fff])"
)
_YEAR_RE = re.compile(r"(?:1[0-9]{3}|20[0-2][0-9])年")
_PROPER_PLACE_ORG_SUFFIX_RE = re.compile(
    r"(?:藩|神社|神宮|大社|駅|峠|渓谷|小学校|中学校|高等学校|高校|城|インターチェンジ|ジャンクション)$"
)
_PERSON_ROLE_RE = re.compile(
    r"[\u4e00-\u9fff]{2,5}(?:氏|選手|監督|知事|市長|議員|教授|博士|公|伯|侯|天皇|将軍)"
)
_PROPER_TITLE_DISAMBIG_RE = re.compile(
    r"\((?:俳優|女優|声優|歌手|ミュージシャン|音楽家|作曲家|小説家|作家|漫画家|画家|写真家"
    r"|映画監督|演出家|脚本家|アナウンサー|タレント|お笑い芸人|モデル|アイドル|プロレスラー"
    r"|野球|サッカー選手|バスケットボール|バレーボール|陸上競技|競泳|テニス|ゴルフ|ボクサー"
    r"|騎手|力士|棋士|政治家|実業家|経営者|学者|研究者|教授|医師|弁護士|軍人|武将|大名|公家"
    r"|僧侶|宣教師|聖人|駅|鉄道|路線|神社|寺院|城|学校|小学校|中学校|高等学校|大学|企業|会社"
    r"|町|村|市|区|郡|川|山|島|小説|映画|テレビドラマ|ドラマ|アニメ|漫画|ゲーム|アルバム|楽曲"
    r"|曲|シングル|バンド|グループ|キャラクター|架空の人物|人物|競走馬|小惑星)\)$"
)
_GENERIC_SUFFIX_ALLOW = frozenset({
    "小学校", "中学校", "高等学校", "神社", "神宮", "大社", "無人駅", "終着駅", "始発駅",
    "乗換駅", "主要駅", "管轄駅", "管理駅", "中間駅", "地上駅", "高架駅", "地下駅",
    "貨物駅", "新幹線駅", "停車駅", "通過駅", "隣接駅", "拠点駅", "代表駅", "直営駅",
    "委託駅", "簡易委託駅", "県立高校", "私立高校", "公立高校", "都立高校", "府立高校",
    "市立高校", "商業高校", "工業高校", "農業高校", "女子高校", "男子高校", "付属高校",
    "附属高校", "姉妹城", "平山城", "築城", "落城", "開城", "廃城", "籠城", "入城",
    "居城", "本城", "支城", "出城", "山城", "平城", "水城", "古城", "名城",
    "代表選手", "優勝選手", "日本人選手", "女子選手", "男子選手", "出場選手", "登録選手",
    "主力選手", "若手選手", "ベテラン選手", "外国人選手", "指導監督", "総監督", "助監督",
    "映画監督", "音楽監督", "現場監督", "工事監督", "名誉教授", "助教授", "准教授",
    "客員教授", "特任教授", "非常勤教授", "医学博士", "理学博士", "工学博士", "文学博士",
    "法学博士", "農学博士", "経済学博士", "都道府県知事", "副知事", "国会議員", "地方議員",
    "市議会議員", "県議会議員", "参議院議員", "衆議院議員", "現職議員", "元議員",
    "歴代天皇", "今上天皇", "上皇天皇", "征夷大将軍", "歴代将軍", "幕府将軍",
})

_WIKI_BASES = {
    "wikipedia-ja": ("https://ja.wikipedia.org", "Japanese Wikipedia"),
    "wikibooks-ja": ("https://ja.wikibooks.org", "Japanese Wikibooks"),
    "wikivoyage-ja": ("https://ja.wikivoyage.org", "Japanese Wikivoyage"),
    "wikinews-ja": ("https://ja.wikinews.org", "Japanese Wikinews"),
}

_DDL = """
PRAGMA page_size = 16384;
PRAGMA journal_mode = OFF;
PRAGMA synchronous = OFF;
PRAGMA temp_store = MEMORY;
PRAGMA user_version = 102;
CREATE TABLE meta(k TEXT PRIMARY KEY, v BLOB NOT NULL) WITHOUT ROWID;
CREATE TABLE licenses(
    license_num INTEGER PRIMARY KEY,
    license_id TEXT NOT NULL,
    url TEXT NOT NULL,
    notice TEXT,
    UNIQUE(license_id, url, notice)
);
CREATE TABLE sources(
    source_num INTEGER PRIMARY KEY,
    source_id TEXT NOT NULL UNIQUE,
    default_license_num INTEGER NOT NULL,
    snapshot_manifest_zst BLOB
);
CREATE TABLE text_blocks(
    block_id INTEGER PRIMARY KEY,
    zblob BLOB NOT NULL
);
CREATE TABLE work_blocks(
    block_id INTEGER PRIMARY KEY,
    zblob BLOB NOT NULL
);
CREATE TABLE work_starts(
    start_sid INTEGER PRIMARY KEY,
    work_num INTEGER NOT NULL
) WITHOUT ROWID;
CREATE TABLE translations(
    sid INTEGER PRIMARY KEY,
    zblob BLOB NOT NULL
) WITHOUT ROWID;
CREATE TABLE multi_occurrences(
    sid INTEGER PRIMARY KEY,
    zblob BLOB NOT NULL
) WITHOUT ROWID;
"""


def default_tokenize(text: str, *, include_positions: bool = True) -> list[str]:
    """Emit deterministic, noise-free Japanese script-run tokens without external deps."""
    tokens: list[str] = []
    for run in _RAW_RUN_RE.findall(text):
        c0 = run[0]
        n = len(run)
        if "\u4e00" <= c0 <= "\u9fff" or c0 == "々":
            if n <= 12:
                tokens.append(run)
        elif "\u30a1" <= c0 <= "\u30f4" or c0 == "ー":
            if 2 <= n <= 16:
                tokens.append(run)
        elif "\u3041" <= c0 <= "\u3096":
            if 2 <= n <= 12:
                tokens.append(run)
        elif ("A" <= c0 <= "Z") or ("a" <= c0 <= "z"):
            if 2 <= n <= 16:
                tokens.append(run)
    if not include_positions:
        return list(dict.fromkeys(tokens))
    return tokens


_EN_TOKEN_RE = re.compile(r"[a-z]{2,24}")


def _tokenize_en(text: str) -> list[str]:
    return list(dict.fromkeys(_EN_TOKEN_RE.findall(text.lower())))


def _vocab_coverage_keys(text: str) -> set[str]:
    """Content keys (kanji runs, katakana words, individual kanji) for vocab pruning."""
    keys = set(_KANJI_RUN_RE.findall(text))
    keys.update(_KANJI_CHAR_RE.findall(text))
    return keys


def _scan_wiki_token_df(archives: list[Path], notify=None) -> tuple[Counter[str], int]:
    """Pass 0 for learner pruning: measure corpus-wide Wikipedia token df without loading full text."""
    df: Counter[str] = Counter()
    wiki_sents = 0
    for idx, zpath in enumerate(archives, 1):
        with zipfile.ZipFile(zpath) as zf:
            names = set(zf.namelist())
            if "sentences.jsonl" not in names or "works.jsonl" not in names:
                continue
            has_wiki = False
            if "manifest.json" in names:
                man = json.loads(zf.read("manifest.json"))
                if man.get("source_id") == "wikipedia-ja":
                    has_wiki = True
                elif man.get("source_id") is not None:
                    continue
            if not has_wiki:
                with zf.open("works.jsonl") as fh:
                    for line in fh:
                        if json.loads(line).get("source_id") == "wikipedia-ja":
                            has_wiki = True
                            break
            if not has_wiki:
                continue
            if notify and (idx == 1 or idx % 25 == 0 or idx == len(archives)):
                notify(f"Pass 0 learner-prune df scan [{idx}/{len(archives)}] ({wiki_sents:,} wiki sents)...")
            with zf.open("sentences.jsonl") as fh:
                for line in fh:
                    row = json.loads(line)
                    if row.get("language") != "ja":
                        continue
                    wiki_sents += 1
                    for tok in set(_KANJI_RUN_RE.findall(row["text"])):
                        df[tok] += 1
    return df, wiki_sents


def _classify_wiki_learner_sentence(
    text: str,
    title: str,
    wiki_df: Counter[str],
    wiki_total: int,
) -> tuple[str, set[str]]:
    """Classify a Wikipedia sentence as 'clean', 'mild_name', or 'hard_drop', plus real vocab keys.

    Limits admission of uncommon person/place/foreign names while preserving rare real
    Japanese dictionary vocabulary (e.g. 躊躇, 齟齬, 牽強付会, 忸怩) and every kanji.
    """
    if (
        len(text) < 10
        or len(text) > 95
        or _BIO_LEAD_RE.search(text)
        or len(_YEAR_RE.findall(text)) >= 3
        or _SPACE_NAME_RE.search(text)
        or "を参照のこと。" in text
    ):
        return "hard_drop", set()

    large_corpus = wiki_total >= 10_000
    kata_df_thresh = 300 if large_corpus else 2
    proper_df_thresh = 150 if large_corpus else 2
    rare_run_df = 15 if large_corpus else 0
    min_vocab_df = 5 if large_corpus else 1

    uncommon_kata = 0
    for m in _KATA_DOT_RE.findall(text):
        parts = re.split(r"[・＝=]", m)
        if min(wiki_df[p] for p in parts) < kata_df_thresh:
            uncommon_kata += 1
    if uncommon_kata >= 2:
        return "hard_drop", set()

    rare_runs = 0
    proper_hits = 0
    for run in _FULL_KANJI_RUN_RE.findall(text):
        r_df = wiki_df[run]
        if len(run) >= 3 and run not in _GENERIC_SUFFIX_ALLOW:
            if _PROPER_PLACE_ORG_SUFFIX_RE.search(run) and r_df < proper_df_thresh:
                proper_hits += 1
            elif _PERSON_ROLE_RE.fullmatch(run) and r_df < proper_df_thresh:
                proper_hits += 1
        if rare_run_df > 0 and len(run) >= 2 and r_df <= rare_run_df:
            rare_runs += 1
    if rare_runs >= 2 or proper_hits >= 2:
        return "hard_drop", set()

    obscure_title_hit = False
    if _PROPER_TITLE_DISAMBIG_RE.search(title):
        base_title = re.sub(r"\s*\([^)]+\)$", "", title)
        for tt in default_tokenize(base_title, include_positions=False):
            if len(tt) >= 2 and tt in text and wiki_df[tt] < proper_df_thresh:
                obscure_title_hit = True
                break

    # Only real corpus-attested vocabulary tokens (df >= min_vocab_df) + single kanji
    # can justify admitting a sentence; one-off obscure proper nouns cannot.
    vkeys = {tok for tok in _KANJI_RUN_RE.findall(text) if wiki_df[tok] >= min_vocab_df}
    vkeys.update(_KANJI_CHAR_RE.findall(text))

    if uncommon_kata == 1 or proper_hits == 1 or obscure_title_hit:
        return "mild_name", vkeys
    return "clean", vkeys


def _encode_uvarint_list(nums: list[int]) -> bytes:
    out = bytearray()
    for n in nums:
        v = n
        while v >= 0x80:
            out.append((v & 0x7F) | 0x80)
            v >>= 7
        out.append(v)
    return bytes(out)


def _decode_uvarint_list(buf: bytes, offset: int, count: int) -> tuple[list[int], int]:
    out: list[int] = []
    pos = offset
    for _ in range(count):
        val = 0
        shift = 0
        while True:
            b = buf[pos]
            pos += 1
            val |= (b & 0x7F) << shift
            if b < 0x80:
                break
            shift += 7
        out.append(val)
    return out, pos


def _encode_varints(nums) -> bytes:
    out = bytearray()
    prev = 0
    for n in nums:
        d = n - prev
        prev = n
        while d >= 0x80:
            out.append((d & 0x7F) | 0x80)
            d >>= 7
        out.append(d)
    return bytes(out)


def _decode_varints(buf: bytes, limit: int | None = None) -> list[int]:
    if limit is None and len(buf) > 128:
        # Source and translation lists often consist of a multi-byte first
        # ID followed by thousands of single-byte deltas.
        first = 0
        for i, byte in enumerate(buf[:5]):
            first |= (byte & 127) << (7 * i)
            if byte < 128:
                rest = buf[i + 1 :]
                if rest.isascii():
                    return list(accumulate(rest, initial=first))
                break
    return list(islice(_iter_varints(buf), limit))


def _iter_varints(buf: bytes):
    """Yield posting IDs until the consumer has enough verified matches."""
    acc = val = shift = 0
    for b in buf:
        val |= (b & 0x7F) << shift
        if b < 0x80:
            acc += val
            yield acc
            val = shift = 0
        else:
            shift += 7


def _pack_posting_blob(sids, cctx: zstandard.ZstdCompressor) -> bytes:
    """Encode sorted docIDs as raw delta-varints (small) or 4096-docID Zstd skip-chunks."""
    df = len(sids)
    if df <= HOT_POSTING_MIN_DF:
        return b"\x00" + _encode_varints(sids)
    chunks: list[bytes] = []
    meta = bytearray()
    for i in range(0, df, POSTING_CHUNK_SIZE):
        sub = sids[i : i + POSTING_CHUNK_SIZE]
        raw_v = _encode_varints(sub)
        comp = cctx.compress(raw_v)
        if len(comp) < len(raw_v):
            meta.extend(struct.pack("<II", sub[0], (len(comp) << 1) | 1))
            chunks.append(comp)
        else:
            meta.extend(struct.pack("<II", sub[0], (len(raw_v) << 1) | 0))
            chunks.append(raw_v)
    return struct.pack("<BH", 1, len(chunks)) + bytes(meta) + b"".join(chunks)


def _parse_posting_index(blob: bytes | sqlite3.Blob) -> tuple[bool, list[tuple[int, int, int, bool]]]:
    """Return (is_chunked, [(first_sid, offset, length, is_zst), ...])."""
    if not blob:
        return False, []
    if blob[0] == 0:
        return False, [(0, 1, len(blob) - 1, False)]
    if blob[0] != 1 or len(blob) < 3:
        raise DataError("Invalid posting header")
    (nchunks,) = struct.unpack("<H", blob[1:3])
    meta_start = 3
    data_off = meta_start + 8 * nchunks
    header = blob[meta_start:data_off]
    out = []
    cur = data_off
    if not nchunks or len(header) != 8 * nchunks:
        raise DataError("Invalid posting directory")
    for first_sid, tagged_len in struct.iter_unpack("<II", header):
        length = tagged_len >> 1
        out.append((first_sid, cur, length, bool(tagged_len & 1)))
        cur += length
    if cur != len(blob):
        raise DataError("Invalid posting payload length")
    return True, out


class _ChunkedPostingMembership:
    """Lazy skip-chunk membership tester; never decodes untouched chunks."""

    def __init__(self, blob: bytes | sqlite3.Blob, dctx: zstandard.ZstdDecompressor) -> None:
        self._blob = blob
        self._dctx = dctx
        self._is_chunked, self._chunks = _parse_posting_index(blob)
        self._first_sids = [c[0] for c in self._chunks]
        self._cache: dict[int, set[int] | range | memoryview] = {}
        self._match = getattr(dctx, "match", None) if self._is_chunked else None
        self._last_sid_val: int | None = None

    def first_sid(self) -> int:
        return self._first_sids[0] if self._first_sids else 0

    def last_sid(self) -> int:
        if self._last_sid_val is None:
            if not self._chunks:
                self._last_sid_val = -1
            else:
                last_idx = len(self._chunks) - 1
                _, off, length, is_zst = self._chunks[last_idx]
                raw = self._blob[off : off + length]
                if self._match:
                    sids = self._dctx.packed(raw, is_zst, self._first_sids[last_idx])
                    if not last_idx:
                        self._cache[0] = sids
                else:
                    sids = _posting_ids(raw, is_zst, self._dctx, self._first_sids[last_idx])
                    if not last_idx:
                        self._cache[0] = set(sids)
                self._last_sid_val = sids[-1] if sids else -1
        return self._last_sid_val

    def _chunk_set(self, idx: int) -> set[int] | range | memoryview:
        s = self._cache.get(idx)
        if s is None:
            # Intersections walk ascending SIDs. Retaining every expanded
            # 4096-ID set makes sparse intersections cost the size of the
            # entire filter. Random membership can just revisit a chunk.
            self._cache.clear()
            # A full chunk of distinct sorted IDs spanning exactly its count
            # must be contiguous. Avoid expanding dense source filters.
            first = self._first_sids[idx]
            if (idx + 1 < len(self._first_sids)
                    and self._first_sids[idx + 1] == first + POSTING_CHUNK_SIZE):
                self._cache[idx] = range(first, first + POSTING_CHUNK_SIZE)
                return self._cache[idx]
            _, off, length, is_zst = self._chunks[idx]
            raw = self._blob[off : off + length]
            s = (self._dctx.packed(raw, is_zst, first) if self._match
                 else set(_posting_ids(raw, is_zst, self._dctx, first)))
            self._cache[idx] = s
        return s

    def matching(self, sids: list[int]):
        """Intersect sorted IDs one skip range at a time, in input order."""
        if not self._chunks or not sids:
            return
        if not self._is_chunked:
            yield from filter(self._chunk_set(0).__contains__, sids)
            return
        start = bisect_left(sids, self._first_sids[0])
        while start < len(sids):
            idx = bisect_right(self._first_sids, sids[start]) - 1
            end = (
                bisect_left(sids, self._first_sids[idx + 1], start)
                if idx + 1 < len(self._first_sids)
                else len(sids)
            )
            group = self._chunk_set(idx)
            if isinstance(group, range):
                yield from sids[start:end]
            elif isinstance(group, memoryview):
                yield from self._match(group.obj, sids, start, end)
            else:
                yield from filter(group.__contains__, sids[start:end])
            start = end

    def __contains__(self, sid: int) -> bool:
        if not self._chunks:
            return False
        if not self._is_chunked:
            return sid in self._chunk_set(0)
        idx = bisect_right(self._first_sids, sid) - 1
        if idx < 0:
            return False
        group = self._chunk_set(idx)
        if isinstance(group, memoryview):
            pos = bisect_left(group, sid)
            return pos < len(group) and group[pos] == sid
        return sid in group

    def within(self, low: int, high: int):
        """Read the part of a finer v8 skip list covered by one coarse hit."""
        idx = max(0, bisect_right(self._first_sids, low) - 1)
        while idx < len(self._chunks) and self._first_sids[idx] <= high:
            group = self._chunk_set(idx)
            if isinstance(group, set):
                yield from (sid for sid in sorted(group) if low <= sid <= high)
            else:
                yield from group[bisect_left(group, low) : bisect_right(group, high)]
            idx += 1


def _posting_ids(raw, compressed, decoder, first, stream=False, limit=POSTING_CHUNK_SIZE):
    if compressed:
        # Ordinary Zstandard frames start with 0x28. The v5 marker
        # distinguishes adaptive gaps while preserving skip directories.
        if raw[0] == 0xA5:
            return decoder.gaps(raw, first, limit, stream)
        raw = decoder.decompress(raw)
    if not stream and raw and getattr(decoder, "decode_varints", None):
        return decoder.decode_varints(raw, False)
    return _iter_varints(raw) if stream else _decode_varints(raw)


def _iter_posting_chunks(
    blob: bytes | sqlite3.Blob,
    dctx: zstandard.ZstdDecompressor,
    min_sid: int = 0,
    max_sid: int | None = None,
    *,
    stream: bool = False,
    prefix_limit: int = POSTING_CHUNK_SIZE,
):
    """Skip disjoint chunks and optionally stream IDs for early stopping."""
    if stream and not min_sid and max_sid is None and blob and blob[0] == 1:
        # Unfiltered searches usually stop inside the first chunk. Read the
        # skip entries as needed instead of parsing a multi-megabyte list's
        # entire directory to find its first results.
        count = struct.unpack("<H", blob[1:3])[0]
        offset = 3 + 8 * count
        for i in range(count):
            first, tagged = struct.unpack("<II", blob[3 + 8 * i : 11 + 8 * i])
            end = offset + (tagged >> 1)
            yield _posting_ids(blob[offset:end], tagged & 1, dctx, first, True, prefix_limit)
            offset = end
        return
    is_chunked, offsets = _parse_posting_index(blob)
    if not offsets:
        return
    if not is_chunked:
        _, off, length, _ = offsets[0]
        raw = blob[off : off + length]
        yield _iter_varints(raw) if stream else _decode_varints(raw)
        return
    start_idx = 0
    if min_sid > 0:
        first_sids = [c[0] for c in offsets]
        start_idx = max(0, bisect_right(first_sids, min_sid) - 1)
    for idx in range(start_idx, len(offsets)):
        first_sid, off, length, is_zst = offsets[idx]
        if max_sid is not None and first_sid > max_sid:
            break
        raw = blob[off : off + length]
        yield _posting_ids(raw, is_zst, dctx, first_sid, stream, prefix_limit)


def _decode_posting_prefix(blob: bytes, dctx: zstandard.ZstdDecompressor, limit: int) -> list[int]:
    chunks = _iter_posting_chunks(blob, dctx, stream=True)
    return list(islice(chain.from_iterable(chunks), limit))


def _encode_work_row(work: dict, source_num: int, license_num: int) -> list:
    """Encode a work with lossless template elision for repetitive Wikimedia URLs."""
    source_id = work["source_id"]
    native_id = str(work.get("native_id", ""))
    title = str(work.get("title", ""))
    url = str(work.get("url", ""))
    attr = work.get("attribution") or {}
    attr_text = str(attr.get("text", ""))
    attr_url = str(attr.get("url", ""))
    rev = work.get("revision") or {}
    rev_id = str(rev.get("id", ""))
    rev_url = str(rev.get("url", ""))
    hist_url = str(rev.get("history_url", ""))
    rev_ts = str(rev.get("timestamp", ""))
    origin_code = _ORIGIN_TO_CODE.get(work.get("language_origin", "unknown"), 0)
    author_code = _AUTHOR_TO_CODE.get(work.get("authorship", "unknown"), 0)

    wiki = _WIKI_BASES.get(source_id)
    if wiki is not None:
        base, site_title = wiki
        exp_url = f"{base}/wiki/{quote(title.replace(' ', '_'), safe='()')}"
        exp_hist = f"{base}/w/index.php?{urlencode({'title': title, 'action': 'history'})}"
        exp_rev_url = f"{base}/w/index.php?oldid={quote(rev_id, safe='')}" if rev_id else ""
        exp_attr_text = f"{title} — {site_title} contributors; see revision history"
        if (
            url == exp_url
            and attr_text == exp_attr_text
            and attr_url == exp_hist
            and rev_url == exp_rev_url
            and hist_url == exp_hist
        ):
            return [source_num, license_num, native_id, title, rev_id, rev_ts, origin_code, author_code]

    return [
        source_num,
        license_num,
        native_id,
        title,
        rev_id,
        rev_ts,
        origin_code,
        author_code,
        url,
        attr_text,
        attr_url,
        rev_url,
        hist_url,
    ]


def _decode_work_row(row: list, source_id_by_num: dict[int, str], license_by_num: dict[int, dict]) -> dict:
    """Losslessly reconstruct full work provenance from a compact work row."""
    source_num, license_num, native_id, title, rev_id, rev_ts, origin_code, author_code = row[:8]
    source_id = source_id_by_num[source_num]
    if len(row) == 8:
        base, site_title = _WIKI_BASES[source_id]
        # The article path and history query differ only in their treatment
        # of spaces and parentheses. Percent-encode the Unicode title once.
        escaped = quote(title, safe="")
        article = escaped.replace("%20", "_").replace("%28", "(").replace("%29", ")")
        url = f"{base}/wiki/{article}"
        hist_url = f"{base}/w/index.php?title={escaped.replace('%20', '+')}&action=history"
        revision_id = rev_id if rev_id.isascii() and rev_id.isdecimal() else quote(rev_id, safe="")
        rev_url = f"{base}/w/index.php?oldid={revision_id}" if rev_id else ""
        attr_text = f"{title} — {site_title} contributors; see revision history"
        attr_url = hist_url
    else:
        url, attr_text, attr_url, rev_url, hist_url = row[8:13]
    revision: dict[str, str] = {}
    if rev_id:
        revision["id"] = rev_id
    if rev_url:
        revision["url"] = rev_url
    if hist_url:
        revision["history_url"] = hist_url
    if rev_ts:
        revision["timestamp"] = rev_ts
    return {
        "source_id": source_id,
        "native_id": native_id,
        "title": title,
        "url": url,
        "license": dict(license_by_num[license_num]),
        "attribution": {"text": attr_text, "url": attr_url},
        "revision": revision,
        "language_origin": _CODE_TO_ORIGIN.get(origin_code, "unknown"),
        "authorship": _CODE_TO_AUTHOR.get(author_code, "unknown"),
    }


def _pack_text_block(entries: list[tuple[int, int, int, str]]) -> bytes:
    """Pack up to 32 (source_num, flags, full_ordinal, text) entries losslessly."""
    count = len(entries)
    header = bytearray(2 + 2 * count)
    struct.pack_into("<H", header, 0, count)
    ordinals = []
    texts = []
    for idx, (source_num, flags, ordinal, text) in enumerate(entries):
        base = 2 + 2 * idx
        header[base] = source_num & 0xFF
        header[base + 1] = flags & 0xFF
        ordinals.append(ordinal)
        texts.append(text.replace("\n", " "))
    return bytes(header) + _encode_uvarint_list(ordinals) + "\n".join(texts).encode("utf-8")


def _unpack_text_block(raw: bytes) -> list[tuple[int, int, int, str]]:
    (count,) = struct.unpack_from("<H", raw, 0)
    ord_start = 2 + 2 * count
    ordinals, text_start = _decode_uvarint_list(raw, ord_start, count)
    texts = raw[text_start:].decode("utf-8").split("\n")
    out = []
    for idx in range(count):
        base = 2 + 2 * idx
        out.append((
            raw[base],
            raw[base + 1],
            ordinals[idx],
            texts[idx],
        ))
    return out


def _sample_zdict_texts(archives: list[Path], max_samples: int = 4000) -> list[bytes]:
    samples: list[bytes] = []
    pick = archives[:4]
    if len(archives) > 4:
        pick = pick + [archives[len(archives) // 2], archives[-1]]
    per_archive = max(200, max_samples // max(len(pick), 1))
    for zpath in pick:
        got = 0
        with zipfile.ZipFile(zpath) as zf:
            if "sentences.jsonl" not in zf.namelist():
                continue
            with zf.open("sentences.jsonl") as fh:
                for i, line in enumerate(fh):
                    if i % 3 != 0:
                        continue
                    row = json.loads(line)
                    if row.get("language") == "ja":
                        samples.append(row["text"].encode("utf-8"))
                        got += 1
                        if got >= per_archive or len(samples) >= max_samples:
                            break
        if len(samples) >= max_samples:
            break
    return samples


def build_compact_database(
    archives: list[Path],
    output: Path,
    *,
    fts_mode: str = "zstd-postings",
    max_wiki_per_token: int | None = None,
    learner_prune: bool = False,
    tokenizer: Callable[[str, bool], list[str]] | None = None,
    progress=None,
) -> Path:
    """Compile normalized v2 ZIP archives into one immutable compact `.sqlite3`."""
    if not archives:
        raise DataError("Provide at least one normalized ZIP archive")
    if fts_mode not in {"none", "basic", "full", "zstd-postings"}:
        raise DataError("fts_mode must be 'none', 'basic', 'full', or 'zstd-postings'")
    if max_wiki_per_token is not None and max_wiki_per_token < 1:
        raise DataError("max_wiki_per_token must be positive")
    if learner_prune and max_wiki_per_token is None:
        max_wiki_per_token = 80
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise DataError(f"Output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    notify = progress or (lambda _: None)

    resolved_archives = [Path(p) for p in archives]
    for p in resolved_archives:
        if not p.is_file():
            raise DataError(f"Normalized archive not found: {p}")

    wiki_df: Counter[str] = Counter()
    wiki_total = 0
    if learner_prune:
        wiki_df, wiki_total = _scan_wiki_token_df(resolved_archives, notify=notify)
        notify(
            f"Pass 0 complete: {wiki_total:,} Wikipedia sentences, "
            f"{len(wiki_df):,} unique content tokens scanned."
        )

    notify(f"Sampling text to train {ZDICT_BYTES // 1024} KiB Zstandard dictionary...")
    samples = _sample_zdict_texts(resolved_archives)
    if sum(len(s) for s in samples) >= 4096 and len(samples) >= 32:
        zdict = zstandard.train_dictionary(ZDICT_BYTES, samples)
        zdict_bytes = zdict.as_bytes()
    else:
        zdict = None
        zdict_bytes = b""

    cctx_text = zstandard.ZstdCompressor(level=9, dict_data=zdict)
    cctx_plain = zstandard.ZstdCompressor(level=9)

    staging_fd, staging_name = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".part", dir=output.parent)
    os.close(staging_fd)
    staging = Path(staging_name)

    try:
        with closing(sqlite3.connect(staging)) as db:
            db.executescript(_DDL)
            if fts_mode in {"basic", "full"}:
                detail = "none" if fts_mode == "basic" else "full"
                db.execute(
                    f"CREATE VIRTUAL TABLE fts USING fts5("
                    f"toks, content='', detail={detail}, columnsize=0, tokenize='unicode61');"
                )
            elif fts_mode == "zstd-postings":
                db.executescript("""
                    CREATE TABLE hot_postings(
                        term TEXT PRIMARY KEY,
                        df INTEGER NOT NULL,
                        blob BLOB NOT NULL
                    ) WITHOUT ROWID;
                    CREATE TABLE term_blocks(
                        first_term TEXT PRIMARY KEY,
                        zblob BLOB NOT NULL
                    ) WITHOUT ROWID;
                """)

            license_map: dict[tuple[str, str, str | None], int] = {}
            source_map: dict[str, int] = {}
            seen_sentence_sid: dict[bytes, int] = {}
            token_counts: Counter[str] = Counter()
            postings_acc: dict[str, array] | None = {} if fts_mode == "zstd-postings" else None
            late_en_sids: set[int] = set()
            multi_occ_map: dict[int, list[tuple[int, int]]] = {}
            translations_map: dict[int, list[list]] = {}
            seen_tr_keys: set[tuple[int, str, str]] = set()

            next_sid = 0
            next_work_num = 0
            text_buf: list[tuple[int, int, int, str]] = []
            text_blocks_pending: list[tuple[int, bytes]] = []
            work_buf: list[list] = []
            work_blocks_pending: list[tuple[int, bytes]] = []
            work_starts_pending: list[tuple[int, int]] = []
            fts_pending: list[tuple[int, str]] = []

            stats: Counter[str] = Counter()
            archive_records: list[dict] = []

            def get_license_num(lic: dict) -> int:
                key = (lic["id"], lic["url"], lic.get("notice") or None)
                num = license_map.get(key)
                if num is None:
                    num = len(license_map)
                    license_map[key] = num
                    db.execute(
                        "INSERT INTO licenses(license_num, license_id, url, notice) VALUES (?,?,?,?)",
                        (num, key[0], key[1], key[2]),
                    )
                return num

            def get_source_num(source_id: str, lic_num: int, snap_manifest: dict | None) -> int:
                num = source_map.get(source_id)
                if num is None:
                    num = len(source_map)
                    source_map[source_id] = num
                    snap_blob = (
                        cctx_plain.compress(canonical_json(snap_manifest))
                        if snap_manifest is not None
                        else None
                    )
                    db.execute(
                        "INSERT INTO sources(source_num, source_id, default_license_num, snapshot_manifest_zst) "
                        "VALUES (?,?,?,?)",
                        (num, source_id, lic_num, snap_blob),
                    )
                return num

            def encode_tr(tr: dict) -> list:
                tr_lic_num = get_license_num(tr["license"])
                attr = tr.get("attribution") or {}
                return [
                    tr["language"],
                    tr["text"],
                    tr_lic_num,
                    str(attr.get("text", "")),
                    str(attr.get("url", "")),
                    str(tr.get("source_url", "")),
                    str(tr.get("alignment", "unknown")),
                ]

            def flush_text_block() -> None:
                nonlocal text_buf
                if not text_buf:
                    return
                block_id = (next_sid - len(text_buf)) // TEXT_BLOCK_SIZE
                text_blocks_pending.append((block_id, cctx_text.compress(_pack_text_block(text_buf))))
                text_buf = []
                if len(text_blocks_pending) >= 512:
                    db.executemany("INSERT INTO text_blocks VALUES (?,?)", text_blocks_pending)
                    text_blocks_pending.clear()

            def flush_work_block() -> None:
                nonlocal work_buf
                if not work_buf:
                    return
                block_id = (next_work_num - len(work_buf)) // WORK_BLOCK_SIZE
                payload = "\n".join(
                    json.dumps(row, ensure_ascii=False, separators=(",", ":"))
                    for row in work_buf
                ).encode("utf-8")
                work_blocks_pending.append((block_id, cctx_plain.compress(payload)))
                work_buf = []
                if len(work_blocks_pending) >= 256:
                    db.executemany("INSERT INTO work_blocks VALUES (?,?)", work_blocks_pending)
                    work_blocks_pending.clear()

            def flush_fts() -> None:
                if fts_pending:
                    db.executemany("INSERT INTO fts(rowid, toks) VALUES (?,?)", fts_pending)
                    fts_pending.clear()

            def flush_starts() -> None:
                if work_starts_pending:
                    db.executemany("INSERT INTO work_starts VALUES (?,?)", work_starts_pending)
                    work_starts_pending.clear()

            include_pos = fts_mode == "full"

            for arch_idx, zpath in enumerate(resolved_archives, 1):
                notify(f"[{arch_idx}/{len(resolved_archives)}] ingesting {zpath.name} (sids={next_sid:,})...")
                archive_records.append({
                    "name": zpath.name,
                    "bytes": zpath.stat().st_size,
                    "sha256": sha256_file(zpath),
                })
                with zipfile.ZipFile(zpath) as zf:
                    if "sentences.jsonl" not in zf.namelist():
                        continue
                    sent_by_id: dict[str, tuple[str, bytes]] = {}
                    with zf.open("sentences.jsonl") as fh:
                        for line in fh:
                            row = json.loads(line)
                            if row.get("language") == "ja":
                                sent_by_id[row["id"]] = (
                                    row["text"],
                                    bytes.fromhex(row["text_sha256"]),
                                )
                    if not sent_by_id:
                        continue

                    tr_by_occ: dict[str, list[dict]] = {}
                    if "translations.jsonl" in zf.namelist():
                        with zf.open("translations.jsonl") as fh:
                            for line in fh:
                                tr = json.loads(line)
                                occ_id = tr.get("occurrence_id")
                                if occ_id:
                                    tr_by_occ.setdefault(occ_id, []).append(tr)

                    works_by_id: dict[str, dict] = {}
                    with zf.open("works.jsonl") as fh:
                        for line in fh:
                            w = json.loads(line)
                            if w.get("language") == "ja":
                                works_by_id[w["id"]] = w

                    occs_by_work: dict[str, list[dict]] = {}
                    work_order: list[str] = []
                    with zf.open("occurrences.jsonl") as fh:
                        for line in fh:
                            occ = json.loads(line)
                            wid = occ["work_id"]
                            if wid not in works_by_id or occ["sentence_id"] not in sent_by_id:
                                continue
                            if wid not in occs_by_work:
                                occs_by_work[wid] = []
                                work_order.append(wid)
                            occs_by_work[wid].append(occ)

                    # Sort works within each multi-source archive by learner register tier!
                    work_order.sort(
                        key=lambda wid: SOURCE_TIERS.get(works_by_id[wid]["source_id"], 2)
                    )

                    for wid in work_order:
                        work = works_by_id[wid]
                        source_id = work["source_id"]
                        is_wiki = source_id == "wikipedia-ja"
                        occs = occs_by_work[wid]
                        occs.sort(key=lambda o: o["ordinal"])

                        admitted_new: list[tuple[dict, str, bytes, list[dict]]] = []
                        admitted_existing: list[tuple[int, dict, list[dict]]] = []

                        for occ in occs:
                            text, digest = sent_by_id[occ["sentence_id"]]
                            trs = tr_by_occ.get(occ["id"], [])
                            existing = seen_sentence_sid.get(digest)
                            if existing is not None:
                                admitted_existing.append((existing, occ, trs))
                                continue
                            if learner_prune and is_wiki:
                                cls, vkeys = _classify_wiki_learner_sentence(
                                    text, str(work.get("title", "")), wiki_df, wiki_total
                                )
                                if cls == "hard_drop":
                                    stats["pruned_wiki_uncommon_name_or_long"] += 1
                                    continue
                                if not vkeys:
                                    stats["pruned_redundant_wiki"] += 1
                                    continue
                                if cls == "mild_name":
                                    cap = max_wiki_per_token or 8
                                    mild_k = min(max(8, cap // 25), cap)
                                    if len(text) <= 70 and any(token_counts[k] < mild_k for k in vkeys):
                                        stats["kept_wiki_mild_name_fallback"] += 1
                                        for k in vkeys:
                                            token_counts[k] += 1
                                    else:
                                        stats["pruned_wiki_mild_name"] += 1
                                        continue
                                else:
                                    if max_wiki_per_token is not None and not any(
                                        token_counts[k] < max_wiki_per_token for k in vkeys
                                    ):
                                        stats["pruned_redundant_wiki"] += 1
                                        continue
                                    for k in vkeys:
                                        token_counts[k] += 1
                            elif max_wiki_per_token is not None and is_wiki:
                                vkeys = _vocab_coverage_keys(text)
                                if not vkeys or not any(token_counts[k] < max_wiki_per_token for k in vkeys):
                                    stats["pruned_redundant_wiki"] += 1
                                    continue
                                for k in vkeys:
                                    token_counts[k] += 1
                            admitted_new.append((occ, text, digest, trs))

                        if not admitted_new and not admitted_existing:
                            continue

                        lic_num = get_license_num(work["license"])
                        src_num = get_source_num(source_id, lic_num, work.get("snapshot_manifest"))
                        work_num = next_work_num
                        next_work_num += 1
                        work_buf.append(_encode_work_row(work, src_num, lic_num))
                        if len(work_buf) >= WORK_BLOCK_SIZE:
                            flush_work_block()

                        if admitted_new:
                            work_starts_pending.append((next_sid, work_num))
                            if len(work_starts_pending) >= 4096:
                                flush_starts()

                        n_new = len(admitted_new)
                        for pos, (occ, text, digest, trs) in enumerate(admitted_new):
                            sid = next_sid
                            next_sid += 1
                            seen_sentence_sid[digest] = sid
                            stats["sentences"] += 1
                            stats["occurrences"] += 1
                            stats[f"src:{source_id}"] += 1

                            flags = FLAG_IS_WIKI if is_wiki else 0
                            if pos > 0 and admitted_new[pos - 1][0]["ordinal"] == occ["ordinal"] - 1:
                                flags |= FLAG_HAS_PREV
                            if pos + 1 < n_new and admitted_new[pos + 1][0]["ordinal"] == occ["ordinal"] + 1:
                                flags |= FLAG_HAS_NEXT
                            if trs:
                                flags |= FLAG_HAS_EN
                                for tr in trs:
                                    tr_key = (sid, tr["language"], tr["text"])
                                    if tr_key not in seen_tr_keys:
                                        seen_tr_keys.add(tr_key)
                                        translations_map.setdefault(sid, []).append(encode_tr(tr))
                                        stats["translations"] += 1

                            text_buf.append((src_num, flags, occ["ordinal"], text))
                            if len(text_buf) >= TEXT_BLOCK_SIZE:
                                flush_text_block()

                            if fts_mode in {"basic", "full"}:
                                toks = (
                                    tokenizer(text, include_pos)
                                    if tokenizer is not None
                                    else default_tokenize(text, include_positions=include_pos)
                                )
                                toks.append(f"_s{src_num}")
                                if trs:
                                    toks.append("_en")
                                fts_pending.append((sid, " ".join(toks)))
                                if len(fts_pending) >= 8192:
                                    flush_fts()
                            elif postings_acc is not None:
                                toks = (
                                    tokenizer(text, False)
                                    if tokenizer is not None
                                    else default_tokenize(text, include_positions=False)
                                )
                                toks.append(f"_s{src_num}")
                                if trs:
                                    toks.append("_en")
                                for tok in set(toks):
                                    arr = postings_acc.get(tok)
                                    if arr is None:
                                        arr = array("I")
                                        postings_acc[tok] = arr
                                    arr.append(sid)

                        for existing_sid, occ, trs in admitted_existing:
                            stats["occurrences"] += 1
                            stats["multi_occurrences"] += 1
                            multi_occ_map.setdefault(existing_sid, []).append((work_num, occ["ordinal"]))
                            if trs:
                                had_tr = existing_sid in translations_map
                                for tr in trs:
                                    tr_key = (existing_sid, tr["language"], tr["text"])
                                    if tr_key not in seen_tr_keys:
                                        seen_tr_keys.add(tr_key)
                                        translations_map.setdefault(existing_sid, []).append(encode_tr(tr))
                                        stats["translations"] += 1
                                if not had_tr and existing_sid in translations_map:
                                    late_en_sids.add(existing_sid)

            flush_text_block()
            if text_blocks_pending:
                db.executemany("INSERT INTO text_blocks VALUES (?,?)", text_blocks_pending)
                text_blocks_pending.clear()
            if late_en_sids:
                # Patch FLAG_HAS_EN on already-flushed text blocks for duplicate occurrences
                # that acquired their first translation later in the build so FLAG_HAS_EN is exact.
                dctx_text_patch = zstandard.ZstdDecompressor(
                    dict_data=zstandard.ZstdCompressionDict(zdict_bytes) if zdict_bytes else None
                )
                late_by_block: dict[int, set[int]] = {}
                for sid in late_en_sids:
                    bid, off = divmod(sid, TEXT_BLOCK_SIZE)
                    late_by_block.setdefault(bid, set()).add(off)
                patched_blocks: list[tuple[bytes, int]] = []
                for bid, offs in sorted(late_by_block.items()):
                    row = db.execute(
                        "SELECT zblob FROM text_blocks WHERE block_id = ?", (bid,)
                    ).fetchone()
                    if row is None:
                        continue
                    entries = _unpack_text_block(dctx_text_patch.decompress(row[0]))
                    for off in offs:
                        src_num, flags, ordinal, text = entries[off]
                        entries[off] = (src_num, flags | FLAG_HAS_EN, ordinal, text)
                    patched_blocks.append((cctx_text.compress(_pack_text_block(entries)), bid))
                if patched_blocks:
                    db.executemany("UPDATE text_blocks SET zblob = ? WHERE block_id = ?", patched_blocks)
            flush_work_block()
            if work_blocks_pending:
                db.executemany("INSERT INTO work_blocks VALUES (?,?)", work_blocks_pending)
                work_blocks_pending.clear()
            flush_starts()
            flush_fts()

            # Train a dedicated 32 KiB Zstd dictionary on translations for ~3x tighter storage!
            notify(f"Writing {len(translations_map):,} translation rows and {len(multi_occ_map):,} multi-occurrence rows...")
            zdict_tr_bytes = b""
            cctx_tr = cctx_plain
            if translations_map:
                tr_samples = [
                    canonical_json(trs)
                    for _, trs in list(translations_map.items())[:2500]
                ]
                if sum(len(s) for s in tr_samples) >= 4096 and len(tr_samples) >= 32:
                    zdict_tr = zstandard.train_dictionary(ZDICT_TR_BYTES, tr_samples)
                    zdict_tr_bytes = zdict_tr.as_bytes()
                    cctx_tr = zstandard.ZstdCompressor(level=9, dict_data=zdict_tr)
                db.executemany(
                    "INSERT INTO translations VALUES (?,?)",
                    (
                        (sid, cctx_tr.compress(canonical_json(trs)))
                        for sid, trs in sorted(translations_map.items())
                    ),
                )
            if multi_occ_map:
                db.executemany(
                    "INSERT INTO multi_occurrences VALUES (?,?)",
                    (
                        (sid, cctx_plain.compress(canonical_json(pairs)))
                        for sid, pairs in sorted(multi_occ_map.items())
                    ),
                )

            if fts_mode in {"basic", "full"}:
                notify("Optimizing FTS5 segments...")
                db.execute("INSERT INTO fts(fts) VALUES ('optimize');")
            elif postings_acc is not None:
                if late_en_sids:
                    en_arr = postings_acc.get("_en")
                    merged = sorted(set(en_arr) | late_en_sids) if en_arr is not None else sorted(late_en_sids)
                    postings_acc["_en"] = array("I", merged)
                if translations_map:
                    for sid, trs in sorted(translations_map.items()):
                        en_toks: set[str] = set()
                        for tr_row in trs:
                            if tr_row[0] == "en":
                                en_toks.update(_EN_TOKEN_RE.findall(tr_row[1].lower()))
                        for et in en_toks:
                            key = f"_e:{et}"
                            arr = postings_acc.get(key)
                            if arr is None:
                                arr = array("I")
                                postings_acc[key] = arr
                            arr.append(sid)
                notify(f"Compressing {len(postings_acc):,} custom Zstd skip-chunk posting lists...")
                hot_batch: list[tuple[str, int, bytes]] = []
                cold_buf: list[tuple[str, int, bytes]] = []
                cold_batch: list[tuple[str, bytes]] = []

                def flush_cold_block() -> None:
                    if not cold_buf:
                        return
                    buf = bytearray()
                    for t, df_val, pblob in cold_buf:
                        tb = t.encode("utf-8")
                        buf.extend(struct.pack("<HII", len(tb), df_val, len(pblob)))
                        buf.extend(tb)
                        buf.extend(pblob)
                    cold_batch.append((cold_buf[0][0], cctx_plain.compress(bytes(buf))))
                    cold_buf.clear()
                    if len(cold_batch) >= 512:
                        db.executemany("INSERT INTO term_blocks VALUES (?,?)", cold_batch)
                        cold_batch.clear()

                for term in sorted(postings_acc):
                    arr = postings_acc.pop(term)
                    df_val = len(arr)
                    pblob = _pack_posting_blob(arr, cctx_plain)
                    if df_val > HOT_POSTING_MIN_DF:
                        hot_batch.append((term, df_val, pblob))
                        if len(hot_batch) >= 512:
                            db.executemany("INSERT INTO hot_postings VALUES (?,?,?)", hot_batch)
                            hot_batch.clear()
                    else:
                        cold_buf.append((term, df_val, pblob))
                        if len(cold_buf) >= COLD_TERM_BLOCK_SIZE:
                            flush_cold_block()
                if hot_batch:
                    db.executemany("INSERT INTO hot_postings VALUES (?,?,?)", hot_batch)
                flush_cold_block()
                if cold_batch:
                    db.executemany("INSERT INTO term_blocks VALUES (?,?)", cold_batch)

            summary = {
                "schema_version": SCHEMA_VERSION,
                "built_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "fts_mode": fts_mode,
                "learner_prune": learner_prune,
                "max_wiki_per_token": max_wiki_per_token,
                "text_block_size": TEXT_BLOCK_SIZE,
                "work_block_size": WORK_BLOCK_SIZE,
                "counts": {
                    "works": next_work_num,
                    "sentences": next_sid,
                    "occurrences": stats["occurrences"],
                    "multi_occurrences": stats["multi_occurrences"],
                    "translations": stats["translations"],
                    "pruned_redundant_wiki": stats["pruned_redundant_wiki"],
                    "pruned_wiki_uncommon_name_or_long": stats["pruned_wiki_uncommon_name_or_long"],
                    "pruned_wiki_mild_name": stats["pruned_wiki_mild_name"],
                    "kept_wiki_mild_name_fallback": stats["kept_wiki_mild_name_fallback"],
                    "sources": len(source_map),
                    "licenses": len(license_map),
                },
                "sources": {
                    k.removeprefix("src:"): v
                    for k, v in sorted(stats.items())
                    if k.startswith("src:")
                },
                "archives": archive_records,
            }
            meta_rows = [
                ("schema_version", SCHEMA_VERSION.encode("utf-8")),
                ("summary_json", canonical_json(summary)),
                ("zdict_text", zdict_bytes),
                ("zdict_tr", zdict_tr_bytes),
                ("flag_has_en_exact", b"1"),
            ]
            db.executemany("INSERT INTO meta VALUES (?,?)", meta_rows)
            db.commit()

            notify("Running VACUUM and integrity_check for dense read-only pages...")
            db.execute("VACUUM;")
            integrity = db.execute("PRAGMA integrity_check;").fetchone()[0]
            if integrity != "ok":
                raise DataError(f"Compact SQLite failed integrity_check: {integrity}")

        os.chmod(staging, 0o644)
        os.replace(staging, output)
        notify(
            f"Published immutable compact DB: {output} ({output.stat().st_size / 1e6:.2f} MB; "
            f"{next_sid:,} sentences, {next_work_num:,} works)"
        )
        return output
    except BaseException:
        staging.unlink(missing_ok=True)
        raise


_QUERY_TOKEN_RE = re.compile(r'(-?(?:en:)?)?"([^"]+)"|(\S+)')
_GODAN_ENDINGS: dict[str, str] = {
    "う": "ういわえおっ",
    "く": "くきかけこいっ",
    "ぐ": "ぐぎがげごい",
    "す": "すしさそせ",
    "つ": "つちたてとっ",
    "ぬ": "ぬになねのん",
    "ぶ": "ぶびばべぼん",
    "む": "むみまめもん",
}
_ICHIDAN_OR_RU_SUFFIX = r"(?:る|ります|り|ら|れ|ろ|っ|ます|ました|ません|て|た|ない|なかっ|られ|させ|よう|たい|たく|そう|すぎ|ず)"
_I_ADJ_SUFFIX = r"(?:い|く|かっ|けれ|さ|そう|すぎ)"
_KANJI_PREFIX_RE = re.compile(r"^[\u4e00-\u9fff々]+")


def parse_search_query(query: str) -> dict:
    """Parse Massif/Nadeshiko-style query syntax.

    Supports multi-word AND (`冒険者 戦う`), quoted exact phrases (`"写真を撮る"`),
    exclusions (`-撮る`, `-"猫が好き"`), and inline filters (`source:tatoeba-ja`,
    `-source:kaken-ja`, `has:en`).
    """
    must_terms: list[str] = []
    must_phrases: list[str] = []
    exclude_terms: list[str] = []
    exclude_phrases: list[str] = []
    en_terms: list[str] = []
    en_phrases: list[str] = []
    exclude_en: list[str] = []
    sources: list[str] = []
    exclude_sources: list[str] = []
    has_en = False

    normalized = query.replace("\u3000", " ").strip()
    for m in _QUERY_TOKEN_RE.finditer(normalized):
        prefix, phrase, bare = m.groups()
        if phrase is not None:
            if prefix == "-en:":
                exclude_en.append(phrase.lower())
            elif prefix == "en:":
                en_phrases.append(phrase.lower())
                has_en = True
            elif prefix == "-":
                exclude_phrases.append(phrase)
            else:
                must_phrases.append(phrase)
            continue
        if not bare:
            continue
        if bare == "has:en":
            has_en = True
        elif bare.startswith("en:") and len(bare) > 3:
            en_terms.append(bare[3:].lower())
            has_en = True
        elif bare.startswith("-en:") and len(bare) > 4:
            exclude_en.append(bare[4:].lower())
        elif bare.startswith("source:") and len(bare) > 7:
            sources.append(bare[7:])
        elif bare.startswith("-source:") and len(bare) > 8:
            exclude_sources.append(bare[8:])
        elif bare.startswith("-") and len(bare) > 1:
            exclude_terms.append(bare[1:])
        else:
            must_terms.append(bare)
    return {
        "must_terms": must_terms,
        "must_phrases": must_phrases,
        "exclude_terms": exclude_terms,
        "exclude_phrases": exclude_phrases,
        "en_terms": en_terms,
        "en_phrases": en_phrases,
        "exclude_en": exclude_en,
        "sources": sources,
        "exclude_sources": exclude_sources,
        "has_en": has_en,
    }


def _term_match_pattern(word: str, *, match_inflections: bool) -> tuple[list[str], re.Pattern]:
    """Return (index lookup tokens, compiled highlight/verify regex) for a search term."""
    if not match_inflections or len(word) < 2:
        return default_tokenize(word, include_positions=False), re.compile(re.escape(word))
    last = word[-1]
    stem = word[:-1]
    km = _KANJI_PREFIX_RE.match(word)
    # Only expand inflections when the term has a Japanese stem ending in a verb/adj kana
    if last in _GODAN_ENDINGS and km:
        chars = _GODAN_ENDINGS[last]
        return [km.group(0)], re.compile(re.escape(stem) + f"[{chars}]")
    if last == "る" and km and len(stem) >= 1:
        return [km.group(0)], re.compile(re.escape(stem) + _ICHIDAN_OR_RU_SUFFIX)
    if last == "い" and km and len(stem) >= 1 and stem[-1] not in "い":
        return [km.group(0)], re.compile(re.escape(stem) + _I_ADJ_SUFFIX)
    return default_tokenize(word, include_positions=False), re.compile(re.escape(word))


def _find_match_spans(text: str, patterns: list[re.Pattern]) -> list[list[int]]:
    raw: list[tuple[int, int]] = []
    for pat in patterns:
        for m in pat.finditer(text):
            if m.end() > m.start():
                raw.append((m.start(), m.end()))
    if not raw:
        return []
    raw.sort()
    merged: list[list[int]] = [[raw[0][0], raw[0][1]]]
    for s, e in raw[1:]:
        if s <= merged[-1][1]:
            if e > merged[-1][1]:
                merged[-1][1] = e
        else:
            merged.append([s, e])
    return merged


class _WorkLines:
    """Decode only the requested rows of a decompressed work block."""

    __slots__ = ("raw", "decoded")

    def __init__(self, raw: bytes) -> None:
        self.raw = raw
        self.decoded: dict[int, str] = {}

    def __getitem__(self, offset: int) -> str:
        if offset not in self.decoded:
            start = 0
            for _ in range(offset):
                start = self.raw.find(b"\n", start) + 1
                if not start:
                    raise DataError("Missing work in block")
            end = self.raw.find(b"\n", start)
            self.decoded[offset] = self.raw[start : None if end < 0 else end].decode("utf-8")
        return self.decoded[offset]


_WorkBlock = list[str] | _WorkLines | PhraseWorks
_TextBlock = list[tuple[int, int, int, str]] | DenseBlock


_QUERY_BLOCK_LIMIT = 512


def _rerank_sids(
    reader: CompactCorpusReader,
    matched_sids: list[int],
    *,
    sort: str,
    needle: str,
    seed: int | None,
    block_cache: dict[int, _TextBlock],
) -> list[int]:
    if sort == "none" or not matched_sids:
        return matched_sids
    if sort == "random":
        out = list(matched_sids)
        random.Random(seed).shuffle(out)
        return out
    if sort == "shortest":
        return sorted(
            matched_sids,
            key=lambda sid: (
                len(reader._read_text_block(sid // TEXT_BLOCK_SIZE, block_cache)[sid % TEXT_BLOCK_SIZE][3]),
                sid,
            ),
        )
    if sort == "longest":
        return sorted(
            matched_sids,
            key=lambda sid: (
                -len(reader._read_text_block(sid // TEXT_BLOCK_SIZE, block_cache)[sid % TEXT_BLOCK_SIZE][3]),
                sid,
            ),
        )
    # Default: "learner" ranking
    use_flag = getattr(reader, "_flag_has_en_exact", False)
    en_sids: set[int] | None = None
    if not use_flag:
        placeholders = ",".join("?" for _ in matched_sids)
        en_sids = {
            row[0]
            for row in reader.conn.execute(
                f"SELECT sid FROM translations WHERE sid IN ({placeholders})",
                matched_sids,
            )
        }
    ranked: list[tuple[tuple, int]] = []
    for sid in matched_sids:
        bid, off = divmod(sid, TEXT_BLOCK_SIZE)
        src_num, flags, _, text = reader._read_text_block(bid, block_cache)[off]
        ranked.append((
            _learner_rank_key(
                source_id=reader.source_id_by_num[src_num],
                text=text,
                has_en=bool(flags & FLAG_HAS_EN) if use_flag else (sid in en_sids),  # type: ignore[operator]
                sid=sid,
                needle=needle,
            ),
            sid,
        ))
    ranked.sort(key=lambda pair: pair[0])
    return [sid for _, sid in ranked]


def _learner_rank_key(
    *,
    source_id: str,
    text: str,
    has_en: bool,
    sid: int,
    needle: str,
) -> tuple:
    """Rank candidates for Japanese learners (everyday/clean length/EN first)."""
    tier = SOURCE_TIERS.get(source_id, 2)
    length = len(text)
    exact_penalty = 0 if (not needle or needle in text) else 1
    # Sweet spot for learner example sentences: 12..55 characters
    if 12 <= length <= 55:
        len_penalty = 0
    elif 8 <= length <= 80:
        len_penalty = 1
    else:
        len_penalty = 2
    has_en_bonus = 0 if has_en else 1
    return (exact_penalty, tier, len_penalty, has_en_bonus, length, sid)


_dictionary_lock = threading.Lock()
_last_generation = None
_last_dictionaries = {}


def _file_key(path: Path):
    st = path.stat()
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def _dictionaries(conn, key, phrases):
    # Immutable databases only. Keep a single generation shared by worker
    # threads. A swap during open bypasses the cache and reads the open inode.
    global _last_generation, _last_dictionaries
    with _dictionary_lock:
        if key is not None and key == _last_generation:
            return _last_dictionaries
        dictionaries = {}
        if phrases:
            load_models(conn, dictionaries)
        # Free temporary codebook buffers before reading the dictionaries.
        # Read large values singly so SQLite does not stage the next BLOB
        # while Python and Zstandard both hold the current one.
        for (name,) in conn.execute(
            "SELECT k FROM meta WHERE k GLOB 'zdict_*' AND length(v)>0 ORDER BY length(v) DESC"
        ):
            dictionaries[name] = zstandard.ZstdCompressionDict(
                conn.execute("SELECT v FROM meta WHERE k=?", (name,)).fetchone()[0]
            )
        if key is not None:
            _last_generation, _last_dictionaries = key, dictionaries
        return dictionaries


class CompactCorpusReader:
    """Read-only reader for `?mode=ro&immutable=1` compact serving databases."""

    def __init__(
        self,
        path: Path,
        *,
        mmap_bytes: int | None = 0,
        preload_index: bool = True,
        text_cache_blocks: int = 512,
        work_cache_blocks: int = 128,
    ) -> None:
        self.path = Path(path)
        self._text_cache_cap = max(0, int(text_cache_blocks))
        self._work_cache_cap = max(0, int(work_cache_blocks))
        self._text_lru: OrderedDict[int, _TextBlock] = OrderedDict()
        self._work_lru: OrderedDict[int, _WorkBlock] = OrderedDict()
        self._cold_lru: OrderedDict[str, tuple[int, bytes]] = OrderedDict()
        resolved = self.path.resolve()
        file_key = _file_key(resolved)
        uri = f"file:{quote(str(resolved), safe='/:')}?mode=ro&immutable=1"
        self.conn = sqlite3.connect(uri, uri=True)
        try:
            self.conn.execute("PRAGMA query_only = ON")
            self.conn.execute("PRAGMA mmap_size = 0")
            # Scan the short list of keys. Searching this WITHOUT ROWID tree
            # by key can pull large dictionary overflow pages into each open.
            meta = dict(self.conn.execute(
                "SELECT k, v FROM meta WHERE k NOT GLOB 'zdict_*' AND k NOT GLOB 'context_book.*' "
                "AND k NOT IN ('phrase_book','gap_model','work_templates','stream_model','stream_book')"
            ))
            if "summary_json" not in meta:
                raise DataError(f"Compact database missing meta.summary_json: {self.path}")
            self.summary = json.loads(meta["summary_json"].decode("utf-8"))
            self._resident = self.summary.get("schema_version") == RESIDENT_VERSION
            self._grouped = self.summary.get("schema_version") in (GROUPED_VERSION, LOCAL_VERSION, CONTEXT_VERSION)
            self._sparse_terms = self._grouped and bool(self.conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='term_fences'"
            ).fetchone())
            self._streams = self._resident or self._grouped or self.summary.get("schema_version") == STREAM_VERSION
            if self._grouped:
                require_codec()
                self._group_hits = OrderedDict()
                self._translation_lru = OrderedDict()
            if self._streams:
                self.conn.execute("PRAGMA cache_size = -1024")
            self._phrases = self._streams or self.summary.get("schema_version") == PHRASE_VERSION
            self._refined = self._phrases or self.summary.get("schema_version") == REFINED_VERSION
            self._work_block_size = REFINED_WORK_SIZE if self._refined else WORK_BLOCK_SIZE
            self._dense = self._refined or self.summary.get("schema_version") == DENSE_VERSION
            self._flag_has_en_exact = meta.get("flag_has_en_exact") == b"1"
            self._generation_key = file_key if _file_key(resolved) == file_key else None
            dictionaries = _dictionaries(self.conn, self._generation_key, self._phrases)
            self._models = dictionaries
            if self.summary.get("schema_version") == CONTEXT_VERSION and "linked" not in dictionaries:
                raise DataError("Missing v10 header model")
            if self.summary.get("schema_version") in (LOCAL_VERSION, CONTEXT_VERSION) and "source_books" not in dictionaries:
                raise DataError("Missing source books")
            self._hot = None
            if self._resident and preload_index:
                self._load_index()
            # Enable optional mappings only after any sequential index scan.
            if mmap_bytes is not None and mmap_bytes > 0:
                self.conn.execute(f"PRAGMA mmap_size = {int(mmap_bytes)}")
            if self._refined:
                self._dctx_text = (
                    StreamDecoder(dictionaries) if self._streams else
                    PhraseDecoder(dictionaries) if self._phrases
                    else BlockDecoder(dictionaries, "zdict_text")
                )
                self._dctx_work = BlockDecoder(dictionaries, "zdict_work_blocks")
            else:
                self._dctx_text = zstandard.ZstdDecompressor(dict_data=dictionaries.get("zdict_text"))
                self._dctx_work = zstandard.ZstdDecompressor(dict_data=dictionaries.get("zdict_work_blocks"))
            self._dctx_tr = zstandard.ZstdDecompressor(dict_data=dictionaries.get("zdict_tr"))
            self._dctx_terms = zstandard.ZstdDecompressor(dict_data=dictionaries.get("zdict_term_blocks"))
            if self._streams:
                self._dctx_terms = RareDecoder(dictionaries, self._dctx_terms)
            self._dctx_plain = zstandard.ZstdDecompressor()
            self._templates = dictionaries.get("templates")
            self._dctx_postings = (
                PostingDecoder(self._dctx_plain, dictionaries["gaps"])
                if self._phrases else self._dctx_plain
            )
            self.source_id_by_num = {
                num: sid
                for num, sid in self.conn.execute("SELECT source_num, source_id FROM sources")
            }
            self.source_num_by_id = {sid: num for num, sid in self.source_id_by_num.items()}
            self.license_by_num = {
                num: {"id": lid, "url": url, **({"notice": notice} if notice else {})}
                for num, lid, url, notice in self.conn.execute(
                    "SELECT license_num, license_id, url, notice FROM licenses"
                )
            }
        except Exception:
            self.conn.close()
            raise

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> CompactCorpusReader:
        return self

    def __exit__(self, *args) -> None:
        self.close()

    def _read_text_block(
        self,
        block_id: int,
        block_cache: dict[int, _TextBlock] | None = None,
        *,
        verified: tuple[bytes, bytes | None] | None = None,
    ) -> _TextBlock:
        if block_cache is not None:
            cached = block_cache.get(block_id)
            if cached is not None:
                return cached
            # Keep scratch space bounded even on long scans of rejected
            # candidates. The LRU still holds recently visited blocks.
            if len(block_cache) >= _QUERY_BLOCK_LIMIT:
                block_cache.clear()
        if self._text_cache_cap > 0:
            cached_lru = self._text_lru.get(block_id)
            if cached_lru is not None:
                self._text_lru.move_to_end(block_id)
                if block_cache is not None:
                    block_cache[block_id] = cached_lru
                return cached_lru
        if verified is not None:
            # Group verification already fetched this blob. Legacy frames
            # also supplied the full decompressed block, including its header.
            blob, full = verified
            unpacked = DenseBlock(full) if full is not None else self._dctx_text.block(blob)
        else:
            row = self.conn.execute(
                "SELECT zblob FROM text_blocks WHERE block_id = ?", (block_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Unknown text block {block_id}")
            if self._phrases:
                unpacked = self._dctx_text.block(row[0])
            else:
                raw = self._dctx_text.decompress(row[0])
                unpacked = DenseBlock(raw) if self._dense else _unpack_text_block(raw)
        if self._text_cache_cap > 0:
            self._text_lru[block_id] = unpacked
            if len(self._text_lru) > self._text_cache_cap:
                self._text_lru.popitem(last=False)
        if block_cache is not None:
            block_cache[block_id] = unpacked
        return unpacked

    def _read_work(
        self,
        work_num: int,
        work_block_cache: dict[int, _WorkBlock] | None = None,
    ) -> dict:
        block_id, offset = divmod(work_num, self._work_block_size)
        lines = work_block_cache.get(block_id) if work_block_cache is not None else None
        if lines is None and work_block_cache is not None and len(work_block_cache) >= _QUERY_BLOCK_LIMIT:
            work_block_cache.clear()
        if lines is None and self._work_cache_cap > 0:
            cached_lru = self._work_lru.get(block_id)
            if cached_lru is not None:
                self._work_lru.move_to_end(block_id)
                lines = cached_lru
                if work_block_cache is not None:
                    work_block_cache[block_id] = lines
        if lines is None:
            row = self.conn.execute(
                "SELECT zblob FROM work_blocks WHERE block_id = ?", (block_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Unknown work {work_num}")
            raw = self._dctx_work.decompress(row[0])
            if self._phrases:
                lines = PhraseWorks(raw, self._templates if row[0][0] >= 128 else None)
            else:
                lines = _WorkLines(raw) if self._dense else raw.decode("utf-8").split("\n")
            if self._work_cache_cap > 0:
                self._work_lru[block_id] = lines
                if len(self._work_lru) > self._work_cache_cap:
                    self._work_lru.popitem(last=False)
            if work_block_cache is not None:
                work_block_cache[block_id] = lines
        record = lines[offset] if self._phrases else json.loads(lines[offset])
        return _decode_work_row(record, self.source_id_by_num, self.license_by_num)

    def _translations(self, sid: int, *, required: bool = False) -> list[dict]:
        # Keep the compact scalar rows for small, recently visited pages.
        # Always construct fresh response dictionaries so callers can edit
        # attribution and license fields without affecting future reads.
        cache = self._translation_lru if self._grouped else None
        rows = cache.get(sid) if cache is not None else None
        if rows is not None:
            cache.move_to_end(sid)
        else:
            record = self.conn.execute(
                "SELECT zblob FROM translations WHERE sid = ?", (sid,)
            ).fetchone()
            if record is None:
                if required:
                    raise DataError(f"Missing translation for sentence {sid}")
                return []
            raw = self._dctx_tr.decompress(record[0])
            rows = json.loads(raw.decode("utf-8"))
            if cache is not None and len(raw) <= 4096 and all(
                isinstance(row, list) and not any(isinstance(x, (list, dict)) for x in row)
                for row in rows
            ):
                cache[sid] = rows
                if len(cache) > 32:
                    cache.popitem(last=False)
        out = []
        for row in rows:
            if isinstance(row, dict):
                out.append(row)
            else:
                lang, text, lic_num, attr_text, attr_url, src_url, align = row
                out.append({
                    "language": lang,
                    "text": text,
                    "license": dict(self.license_by_num[lic_num]),
                    "attribution": {"text": attr_text, "url": attr_url},
                    "source_url": src_url,
                    "alignment": align,
                })
        return out

    def get_sentence(
        self,
        sid: int,
        *,
        include_context: bool = True,
        include_work: bool = True,
        include_extra_works: bool = True,
        _block_cache: dict[int, _TextBlock] | None = None,
        _work_block_cache: dict[int, _WorkBlock] | None = None,
    ) -> dict:
        block_id, offset = divmod(sid, TEXT_BLOCK_SIZE)
        block = self._read_text_block(block_id, _block_cache)
        src_num, flags, ordinal, text = block[offset]
        result: dict = {
            "sid": sid,
            "source_id": self.source_id_by_num[src_num],
            "ordinal": ordinal,
            "text": text,
            "char_len": len(text),
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        }
        if include_context:
            prev_text = None
            next_text = None
            if flags & FLAG_HAS_PREV:
                if offset > 0:
                    prev_text = block[offset - 1][3]
                else:
                    prev_text = self._read_text_block(block_id - 1, _block_cache)[-1][3]
            if flags & FLAG_HAS_NEXT:
                if offset + 1 < len(block):
                    next_text = block[offset + 1][3]
                else:
                    next_text = self._read_text_block(block_id + 1, _block_cache)[0][3]
            result["previous_text"] = prev_text
            result["next_text"] = next_text
        if include_work and isinstance(block, DenseBlock):
            result["work"] = self._read_work(block.work_num(offset), _work_block_cache)
        elif include_work:
            row = self.conn.execute(
                "SELECT work_num, start_sid FROM work_starts "
                "WHERE start_sid <= ? ORDER BY start_sid DESC LIMIT 1",
                (sid,),
            ).fetchone()
            if row is not None:
                result["work"] = self._read_work(row[0], _work_block_cache)
        result["translations"] = (
            self._translations(sid, required=self._dense)
            if not self._dense or flags & FLAG_HAS_EN else []
        )
        if include_extra_works:
            pairs = []
            if self._dense:
                if flags & FLAG_HAS_MULTI:
                    bid, slot = divmod(sid, OCCURRENCE_BLOCK_SIZE)
                    row = self.conn.execute(
                        "SELECT zblob FROM occurrence_blocks WHERE block_id = ?", (bid,)
                    ).fetchone()
                    if row is None:
                        raise DataError(f"Missing extra occurrences for sentence {sid}")
                    pairs = occurrence_pairs(self._occurrence_block(row[0]), slot)
            else:
                row = self.conn.execute(
                    "SELECT zblob FROM multi_occurrences WHERE sid = ?", (sid,)
                ).fetchone()
                if row is not None:
                    pairs = json.loads(self._dctx_plain.decompress(row[0]))
            if pairs:
                wb_cache = _work_block_cache if _work_block_cache is not None else {}
                result["extra_works"] = [
                    {"work": self._read_work(wn, wb_cache), "ordinal": ord_val}
                    for wn, ord_val in pairs
                ]
        return result

    def _occurrence_block(self, blob: bytes) -> bytes:
        if blob[:1] == b"\x09" and "citations" in self._models:
            unpack, model = self._models["citations"]
            return unpack(model, blob[1:])
        return self._dctx_plain.decompress(blob)

    def _rerank_and_hydrate(
        self,
        matched_sids: list[int],
        *,
        limit: int,
        offset: int = 0,
        needle: str = "",
        rerank: bool = True,
        sort: str = "learner",
        seed: int | None = None,
        span_patterns: list[re.Pattern] | None = None,
        block_cache: dict[int, _TextBlock],
        work_block_cache: dict[int, _WorkBlock] | None = None,
    ) -> list[dict]:
        if not matched_sids or offset >= len(matched_sids):
            return []
        effective_sort = sort if rerank else "none"
        ordered = _rerank_sids(
            self,
            matched_sids,
            sort=effective_sort,
            needle=needle,
            seed=seed,
            block_cache=block_cache,
        )
        top_sids = ordered[offset : offset + limit]
        wb_cache = work_block_cache if work_block_cache is not None else {}
        results = [
            self.get_sentence(
                sid,
                include_extra_works=False,
                _block_cache=block_cache,
                _work_block_cache=wb_cache,
            )
            for sid in top_sids
        ]
        if span_patterns:
            for item in results:
                item["match_spans"] = _find_match_spans(item["text"], span_patterns)
        return results

    def _load_index(self):
        self._hot = shared(
            self.conn, self._generation_key, self._models, self.summary["counts"]["sentences"]
        )

    def _lookup_posting(
        self, term: str, handles: ExitStack
    ) -> tuple[int, bytes | sqlite3.Blob] | None:
        cached = self._cold_lru.get(term)
        if cached is not None:
            self._cold_lru.move_to_end(term)
            return cached
        if self._resident:
            if self._hot is None:
                self._load_index()
            hit = self._hot.get(term)
            if hit is not None:
                return hit
        else:
            # A frequent term can have megabytes of postings. A v3 rowid lets
            # SQLite fetch just the skip directory and the chunks we visit.
            sql = (
                "SELECT df, CASE WHEN length(blob) > 32768 THEN rowid ELSE blob END "
                "FROM hot_postings WHERE term = ?"
                if self._dense
                else "SELECT df, blob FROM hot_postings WHERE term = ?"
            )
            row = self.conn.execute(sql, (term,)).fetchone()
            if row is not None:
                df, payload = row
                if isinstance(payload, int):
                    payload = handles.enter_context(
                        self.conn.blobopen("hot_postings", "blob", payload, readonly=True)
                    )
                return df, payload
        blk = rare_block(self.conn, term) if self._sparse_terms else self.conn.execute(
            "SELECT zblob, first_term FROM term_blocks WHERE first_term <= ? "
            "ORDER BY first_term DESC LIMIT 1",
            (term,),
        ).fetchone()
        if blk is None:
            return None
        key = term.encode("utf-8")
        if not self._streams:
            raw = self._dctx_terms.decompress(blk[0])
        if self._refined:
            if self._grouped and blk[0][0] > 128:
                from .term_locations import lookup

                result = lookup(self, blk[1], blk[0], term, key)
            elif self._streams:
                result = self._dctx_terms.lookup(blk[1], blk[0], key)
            else:
                result = lookup_term(blk[1], raw, key)
            # Only retain actual cold hits, at most 128 IDs each.
            if result is not None:
                self._cold_lru[term] = result
                if len(self._cold_lru) > 32:
                    self._cold_lru.popitem(last=False)
            return result
        pos = 0
        total = len(raw)
        while pos < total:
            tlen, df_val, blen = struct.unpack_from("<HII", raw, pos)
            pos += 10
            t = raw[pos : pos + tlen]
            pos += tlen
            if t == key:
                return df_val, raw[pos : pos + blen]
            if t > key:
                return None
            pos += blen
        return None

    def search_with_meta(
        self,
        query: str,
        *,
        limit: int = 20,
        offset: int = 0,
        source_id: str | None = None,
        sources: list[str] | set[str] | None = None,
        exclude_sources: list[str] | set[str] | None = None,
        has_en: bool = False,
        min_len: int | None = None,
        max_len: int | None = None,
        rerank: bool = True,
        sort: str = "learner",
        seed: int | None = None,
        match_inflections: bool = False,
        include_spans: bool = True,
        lang: str = "ja",
        _block_cache: dict[int, _TextBlock] | None = None,
        _work_block_cache: dict[int, _WorkBlock] | None = None,
    ) -> dict:
        """Search with Massif/Nadeshiko feature parity and return results + metadata."""
        mode = self.summary["fts_mode"]
        if mode == "none":
            raise DataError("This compact database was built without an FTS index")
        if sort not in {"learner", "shortest", "longest", "random", "none"}:
            raise DataError(f"Unsupported sort mode: {sort!r}")
        if lang not in {"ja", "en"}:
            raise DataError(f"Unsupported search language: {lang!r}")
        parsed = parse_search_query(query)
        en_terms = list(parsed["en_terms"])
        en_phrases = list(parsed["en_phrases"])
        exclude_en = list(parsed["exclude_en"])
        must_terms = list(parsed["must_terms"])
        must_phrases = list(parsed["must_phrases"])
        exclude_terms = list(parsed["exclude_terms"])
        exclude_phrases = list(parsed["exclude_phrases"])
        if lang == "en":
            en_terms.extend(t.lower() for t in must_terms)
            en_phrases.extend(p.lower() for p in must_phrases)
            exclude_en.extend(e.lower() for e in exclude_terms + exclude_phrases)
            must_terms = []
            must_phrases = []
            exclude_terms = []
            exclude_phrases = []
        eff_has_en = has_en or parsed["has_en"] or bool(en_terms or en_phrases)
        allow_sources: set[str] = set(parsed["sources"])
        if source_id is not None:
            allow_sources.add(source_id)
        if sources:
            allow_sources.update(sources)
        deny_sources: set[str] = set(parsed["exclude_sources"])
        if exclude_sources:
            deny_sources.update(exclude_sources)
        if allow_sources and deny_sources:
            allow_sources -= deny_sources
            if not allow_sources:
                return {"query": query, "parsed": parsed, "total_estimate": 0, "offset": offset, "limit": limit, "results": []}

        allow_nums: set[int] | None = None
        if allow_sources:
            allow_nums = {self.source_num_by_id[s] for s in allow_sources if s in self.source_num_by_id}
            if not allow_nums:
                return {"query": query, "parsed": parsed, "total_estimate": 0, "offset": offset, "limit": limit, "results": []}
        deny_nums = {self.source_num_by_id[s] for s in deny_sources if s in self.source_num_by_id}

        lookup_tokens: list[str] = []
        must_patterns: list[re.Pattern] = []
        for phrase in must_phrases:
            lookup_tokens.extend(default_tokenize(phrase, include_positions=False))
            must_patterns.append(re.compile(re.escape(phrase)))
        for term in must_terms:
            toks, pat = _term_match_pattern(term, match_inflections=match_inflections)
            lookup_tokens.extend(toks)
            must_patterns.append(pat)
        if mode == "zstd-postings":
            for ep in en_phrases:
                for et in _tokenize_en(ep):
                    lookup_tokens.append(f"_e:{et}")
            for et_raw in en_terms:
                for et in _tokenize_en(et_raw):
                    lookup_tokens.append(f"_e:{et}")
        lookup_tokens = list(dict.fromkeys(lookup_tokens))
        if not lookup_tokens:
            return {"query": query, "parsed": parsed, "total_estimate": 0, "offset": offset, "limit": limit, "results": []}

        exclude_needles = list(exclude_phrases) + list(exclude_terms)
        exclude_pats = [re.compile(re.escape(ex)) for ex in exclude_needles]
        need_en_verify = bool(en_phrases or exclude_en)

        single_exact = (
            len(must_terms) + len(must_phrases) == 1
            and not en_terms
            and not en_phrases
            and not exclude_en
            and not exclude_needles
            and not match_inflections
            and min_len is None
            and max_len is None
            and not deny_nums
            and (allow_nums is None or len(allow_nums) == 1)
            and len(lookup_tokens) == 1
            and lookup_tokens[0] == (must_terms or must_phrases)[0]
        )
        need_text_check = not single_exact
        primary_needle = (must_phrases or must_terms or [""])[0]

        need_total = offset + limit
        pool_limit = (
            max(min(max(need_total * 4, 40), 400), need_total)
            if (rerank and sort != "none") or sort in {"shortest", "longest", "random"}
            else need_total
        )
        scan_cap = max(pool_limit * 25, 3000) if need_text_check else pool_limit

        block_cache = _block_cache if _block_cache is not None else {}
        matched_sids: list[int] = []
        total_estimate = 0

        if mode == "zstd-postings":
            q_terms = list(lookup_tokens)
            if allow_nums is not None and len(allow_nums) == 1:
                q_terms.append(f"_s{next(iter(allow_nums))}")
            # Every indexed English word already implies a translation.
            if eff_has_en and not (self._dense and any(t.startswith("_e:") for t in q_terms)):
                q_terms.append("_en")
            with ExitStack() as handles:
                looked_up = []
                for t in q_terms:
                    hit = self._lookup_posting(t, handles)
                    if hit is None:
                        return {"query": query, "parsed": parsed, "total_estimate": 0, "offset": offset, "limit": limit, "results": []}
                    looked_up.append((hit[0], t, hit[1]))
                looked_up.sort(key=lambda row: row[0])
                total_estimate = looked_up[0][0]
                if offset >= total_estimate:
                    return {
                        "query": query,
                        "parsed": parsed,
                        "total_estimate": total_estimate,
                        "offset": offset,
                        "limit": limit,
                        "results": [],
                    }
                prefix = POSTING_CHUNK_SIZE if need_text_check else pool_limit
                if self._grouped:
                    use_text = need_text_check or (rerank and sort not in {"none", "random"})
                    candidates = matching_ids(
                        self, looked_up, prefix, block_cache if use_text else None
                    )
                else:
                    candidates = intersect(
                        [row[2] for row in looked_up], self._dctx_postings,
                        0, self.summary["counts"]["sentences"] - 1, prefix,
                    )
                checked = 0
                for sid in candidates:
                    checked += 1
                    if need_text_check:
                        bid, off = divmod(sid, TEXT_BLOCK_SIZE)
                        s_num, _, _, text = self._read_text_block(bid, block_cache)[off]
                        if (allow_nums is not None and s_num not in allow_nums) or s_num in deny_nums:
                            if checked >= scan_cap:
                                break
                            continue
                        tlen = len(text)
                        if (min_len is not None and tlen < min_len) or (max_len is not None and tlen > max_len):
                            if checked >= scan_cap:
                                break
                            continue
                        if not all(pat.search(text) for pat in must_patterns):
                            if checked >= scan_cap:
                                break
                            continue
                        if exclude_pats and any(ep.search(text) for ep in exclude_pats):
                            if checked >= scan_cap:
                                break
                            continue
                        if need_en_verify:
                            translations = self._translations(sid)
                            if not translations:
                                if checked >= scan_cap:
                                    break
                                continue
                            en_joined = "\n".join(
                                tr["text"].lower()
                                for tr in translations
                                if tr.get("language") == "en"
                            )
                            if any(ep not in en_joined for ep in en_phrases) or any(ex in en_joined for ex in exclude_en):
                                if checked >= scan_cap:
                                    break
                                continue
                    matched_sids.append(sid)
                    if len(matched_sids) >= pool_limit or checked >= scan_cap:
                        break
                if checked < scan_cap and len(matched_sids) < pool_limit:
                    total_estimate = len(matched_sids)
        else:
            expr = " ".join(lookup_tokens)
            if allow_nums is not None and len(allow_nums) == 1:
                expr = f"({expr}) AND _s{next(iter(allow_nums))}"
            if eff_has_en:
                expr = f"({expr}) AND _en"
            fetch_limit = scan_cap if need_text_check else pool_limit
            sids = [
                row[0]
                for row in self.conn.execute(
                    "SELECT rowid FROM fts WHERE fts MATCH ? LIMIT ?", (expr, fetch_limit)
                )
            ]
            for sid in sids:
                if need_text_check:
                    bid, off = divmod(sid, TEXT_BLOCK_SIZE)
                    s_num, _, _, text = self._read_text_block(bid, block_cache)[off]
                    if (allow_nums is not None and s_num not in allow_nums) or s_num in deny_nums:
                        continue
                    tlen = len(text)
                    if (min_len is not None and tlen < min_len) or (max_len is not None and tlen > max_len):
                        continue
                    if not all(pat.search(text) for pat in must_patterns):
                        continue
                    if exclude_pats and any(ep.search(text) for ep in exclude_pats):
                        continue
                matched_sids.append(sid)
                if len(matched_sids) >= pool_limit:
                    break
            total_estimate = len(matched_sids)

        results = self._rerank_and_hydrate(
            matched_sids,
            limit=limit,
            offset=offset,
            needle=primary_needle,
            rerank=rerank,
            sort=sort,
            seed=seed,
            span_patterns=must_patterns if include_spans else None,
            block_cache=block_cache,
            work_block_cache=_work_block_cache,
        )
        return {
            "query": query,
            "parsed": parsed,
            "total_estimate": total_estimate,
            "offset": offset,
            "limit": limit,
            "results": results,
        }

    def search(
        self,
        query: str,
        *,
        limit: int = 20,
        offset: int = 0,
        source_id: str | None = None,
        sources: list[str] | set[str] | None = None,
        exclude_sources: list[str] | set[str] | None = None,
        has_en: bool = False,
        min_len: int | None = None,
        max_len: int | None = None,
        rerank: bool = True,
        sort: str = "learner",
        seed: int | None = None,
        match_inflections: bool = False,
        include_spans: bool = True,
        lang: str = "ja",
    ) -> list[dict]:
        return self.search_with_meta(
            query,
            limit=limit,
            offset=offset,
            source_id=source_id,
            sources=sources,
            exclude_sources=exclude_sources,
            has_en=has_en,
            min_len=min_len,
            max_len=max_len,
            rerank=rerank,
            sort=sort,
            seed=seed,
            match_inflections=match_inflections,
            include_spans=include_spans,
            lang=lang,
        )["results"]

    def search_many(self, queries: list[str], **kwargs) -> dict[str, list[dict]]:
        """Run simultaneous batch lookups sharing decoded text and work block caches."""
        block_cache: dict[int, _TextBlock] = {}
        wb_cache: dict[int, _WorkBlock] = {}
        return {
            q: self.search_with_meta(
                q, _block_cache=block_cache, _work_block_cache=wb_cache, **kwargs
            )["results"]
            for q in queries
        }


_REQUIRED_COMPACT_TABLES = frozenset({
    "meta",
    "licenses",
    "sources",
    "text_blocks",
    "work_blocks",
    "work_starts",
    "translations",
    "multi_occurrences",
})


def verify_compact_database(
    path: Path,
    *,
    sample_count: int = 25,
    seed: int = 0,
    expected_sha256: str | None = None,
    quick: bool = False,
) -> dict:
    """Verify an immutable compact serving SQLite DB before production rollout."""
    db_path = Path(path).resolve()
    if not db_path.is_file():
        raise DataError(f"Compact database not found: {db_path}")
    if sample_count < 0:
        raise DataError("sample_count must be >= 0")

    size_bytes = db_path.stat().st_size
    if size_bytes == 0:
        raise DataError(f"Compact database is empty: {db_path}")

    digest = sha256_file(db_path)
    if expected_sha256 is not None:
        want = expected_sha256.strip().lower()
        if digest != want:
            raise DataError(f"SHA-256 mismatch for {db_path}: expected {want}, got {digest}")

    try:
        with CompactCorpusReader(db_path) as reader:
            pragma = "quick_check" if quick else "integrity_check"
            check_rows = [row[0] for row in reader.conn.execute(f"PRAGMA {pragma}").fetchall()]
            if check_rows != ["ok"]:
                raise DataError(f"SQLite PRAGMA {pragma} failed: {check_rows[:5]}")

            tables = {
                row[0]
                for row in reader.conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            required = _REQUIRED_COMPACT_TABLES
            if reader._dense:
                required = (required - {"work_starts", "multi_occurrences"}) | {"occurrence_blocks"}
            missing = sorted(required - tables)
            if missing:
                raise DataError(f"Compact database missing required tables: {missing}")

            schema_row = reader.conn.execute(
                "SELECT v FROM meta WHERE k = 'schema_version'"
            ).fetchone()
            meta_schema = schema_row[0].decode("utf-8") if schema_row else None
            summary_schema = reader.summary.get("schema_version")
            supported = (SCHEMA_VERSION, DENSE_VERSION, REFINED_VERSION, PHRASE_VERSION, STREAM_VERSION, RESIDENT_VERSION, GROUPED_VERSION, LOCAL_VERSION, CONTEXT_VERSION)
            if meta_schema != summary_schema or meta_schema not in supported:
                raise DataError(
                    f"Unsupported schema_version: meta={meta_schema!r}, summary={summary_schema!r} "
                    f"(expected one of {supported!r})"
                )

            fts_mode = reader.summary.get("fts_mode")
            if fts_mode == "zstd-postings":
                missing_fts = sorted({"hot_postings", "term_blocks"} - tables)
                if missing_fts:
                    raise DataError(f"Missing zstd-postings tables: {missing_fts}")

            counts = reader.summary.get("counts") or {}
            sentence_count = int(counts.get("sentences", 0))
            if sentence_count <= 0:
                raise DataError("Compact database contains zero sentences")

            n_samples = min(sample_count, sentence_count)
            rng = random.Random(seed)
            sids = sorted(rng.sample(range(sentence_count), n_samples)) if n_samples else []
            block_cache: dict[int, _TextBlock] = {}
            wb_cache: dict[int, _WorkBlock] = {}
            for sid in sids:
                item = reader.get_sentence(
                    sid,
                    include_context=False,
                    include_work=True,
                    include_extra_works=False,
                    _block_cache=block_cache,
                    _work_block_cache=wb_cache,
                )
                text = item.get("text")
                if not isinstance(text, str) or not text:
                    raise DataError(f"Sampled sentence {sid} has empty text")
                if item.get("char_len") != len(text):
                    raise DataError(
                        f"Sampled sentence {sid} char_len mismatch: "
                        f"{item.get('char_len')} != {len(text)}"
                    )
                work = item.get("work")
                if not isinstance(work, dict):
                    raise DataError(f"Sampled sentence {sid} is missing work provenance")
                if work.get("source_id") not in reader.source_num_by_id:
                    raise DataError(
                        f"Sampled sentence {sid} has unknown work.source_id={work.get('source_id')!r}"
                    )
                lic = work.get("license")
                if not isinstance(lic, dict) or not lic.get("id"):
                    raise DataError(f"Sampled sentence {sid} has missing work.license")
                attr = work.get("attribution")
                if not isinstance(attr, dict) or not attr.get("text"):
                    raise DataError(f"Sampled sentence {sid} has missing work.attribution.text")

            return {
                "ok": True,
                "path": str(db_path),
                "bytes": size_bytes,
                "sha256": digest,
                "schema_version": summary_schema,
                "fts_mode": fts_mode,
                "integrity_check": pragma,
                "counts": dict(counts),
                "sampled_ok": len(sids),
            }
    except DataError:
        raise
    except (sqlite3.Error, KeyError, IndexError, ValueError, struct.error, zstandard.ZstdError) as exc:
        raise DataError(f"Compact database verification failed: {exc}") from exc
