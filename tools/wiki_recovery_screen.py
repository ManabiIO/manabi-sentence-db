"""Conservative research screen and disjoint audit samples for recovered prose.

Apply to clean recover_items output only. These checks never grant review status.
The optional MeCab/UniDic dependency is supplied by the caller, as in wiki_reading.
"""

import hashlib
import re

from wiki_reading import BROKEN_END, CONTEXT, HIRAGANA, START

from manabi_sentence_db.serialization import DataError
from manabi_sentence_db.wikipedia_footnotes import TRANSFORMATION

FORM = re.compile(r"[一-龥々ぁ-ゖァ-ヺー、・A-Za-z0-9０-９％%]{13,109}。")
SUSPECT = re.compile(
    r"^[、・ー%％]|[、・]{2}|[、・]。|[0-9０-９]{6}|[A-Za-z]{9}|"
    r"をの|をを|はを|がを|がが|のをを|のがが|にに|による。|によれば。|"
    r"次のよう|以下の|とおり|それぞれ次|別項|参考文献|を参照|を参照のこと|"
    r"の項目|については後|節で|この記事|一覧である|書きかけ"
)
LONG_RUN = re.compile(r"[一-龥]{9}|[ァ-ヺー]{12}|[ぁ-ゖ]{15}")
DIGIT = re.compile(r"[0-9０-９]")


def rejection(text, tagger):
    if not FORM.fullmatch(text) or text.count("、") > 4 or text.count("・") > 4:
        return "form"
    if len(HIRAGANA.findall(text)) < 0.22 * len(text) or len(DIGIT.findall(text)) > 10:
        return "density"
    if BROKEN_END.search(text) or SUSPECT.search(text):
        return "suspect"
    if CONTEXT.search(text) or START.match(text):
        return "context"
    tokens = list(tagger(text))
    if len(tokens) < 5 or tokens[-1].surface != "。":
        return "segmentation"
    if tokens[0].feature.pos1 in {"代名詞", "助詞", "接続詞", "助動詞", "補助記号"}:
        return "start"
    predicate = tokens[-2].feature
    if predicate.pos1 not in {"動詞", "形容詞", "助動詞"} or not (
        predicate.cForm or ""
    ).startswith("終止形"):
        return "predicate"
    if not any(t.feature.pos1 == "助詞" for t in tokens):
        return "structure"
    return None


def risk(text):
    return (
        int(len(text) > 80)
        + int(bool(LONG_RUN.search(text)))
        + int(len(DIGIT.findall(text)) >= 4)
        + int(text.count("、") >= 3 or text.count("・") >= 2)
        + int("は" not in text and "が" not in text)
    )


def samples(texts, size, seed):
    """Sample distinct texts first, then rank the remainder with seeded tie breaks."""
    if size <= 0 or not seed:
        raise DataError("Expected positive sample size and nonempty seed")
    ordered = sorted(set(texts), key=lambda t: hashlib.sha256(seed + t.encode()).digest())
    rest = sorted((t for t in ordered[size:] if risk(t)), key=risk, reverse=True)
    return ordered[:size], rest[:size]


def _positions(documents, include):
    by_digest = {}
    seen = set()
    for doc in documents:
        page = doc["native_id"]
        if page in seen or doc["language"] != "ja" or doc["license"]["id"] != "CC-BY-SA-4.0":
            raise DataError("Expected unique Japanese Wikipedia pages")
        seen.add(page)
        for item in doc["sentences"]:
            text = item["text"]
            digest = hashlib.sha256(text.encode()).digest()
            if not item["content_flags"] and include(text, digest):
                position = (page, item["source_ordinal"], doc["revision"]["id"])
                by_digest.setdefault(digest, []).append(position)
    return by_digest


def selection(documents, snapshot_id, keep):
    """Pin every occurrence of retained text, including repeats at different ordinals."""
    return _pins(snapshot_id, _positions(documents, lambda text, _: text in keep))


# Second pass after reviewing the random and high-risk samples. Keep the first
# pass stable so a reviewer can reproduce both samples before applying holds.
HOLD = re.compile(
    r"譜例|既述|別表|第?[図表][0-9０-９]|ことよって|時代なると|が確認が|"
    r"・[がをはのにでと、]|でもも|回復に務め|[樹種地]で知られ|"
    r"後の[0-9０-９]つ|Hをする|アダルトゲーム|エロゲー"
)


def hold(text):
    return risk(text) >= 3 or bool(HOLD.search(text))


def screened(documents, snapshot_id, tagger, union, expected_sha256, exclusions):
    """Replay a snapshot against the exact baseline. Keep all passing positions.

    documents must be the opt-in adapter stream for the supplied snapshot.
    Rebuild from the source manifest to check the generated pins before use.
    """
    import struct

    omitted = {bytes.fromhex(h) for group in ("pilot", "sample", "reading") for h in exclusions[group]}

    def include(text, digest):
        return digest not in omitted and not hold(text) and rejection(text, tagger) is None

    by_digest = _positions(documents, include)
    checksum = hashlib.sha256()
    while block := union.read(1024 * 1024):
        checksum.update(block)
        if len(block) % 32:
            raise DataError("Truncated research union")
        for digest, in struct.iter_unpack("32s", block):
            by_digest.pop(digest, None)
    if checksum.hexdigest() != expected_sha256:
        raise DataError("Wrong research union")
    return _pins(snapshot_id, by_digest)


def _pins(snapshot_id, by_digest):
    examples = {}
    for digest, positions in by_digest.items():
        for page, ordinal, revision in positions:
            example = examples.setdefault(page, dict(revision_id=revision, sentences=[]))
            example["sentences"].append([ordinal, digest.hex()])
    for example in examples.values():
        example["sentences"].sort()
    return dict(
        schema_version=3,
        source_id="wikipedia-ja",
        snapshot_id=snapshot_id,
        extraction=TRANSFORMATION,
        page_ids=sorted(examples, key=int),
        examples=examples,
    )
