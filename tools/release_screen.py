"""Route normalized Japanese occurrences and English links to offline review.

Read a verified database produced by build_normalized_database. The JSONL
stream contains only review candidates, scoped by archive and record identity.
No match implies no decision. A link alert applies to that translation only.
"""

import argparse
import csv
import hashlib
import json
import re
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path
from unicodedata import normalize

from wiki_review import suspicion

from manabi_sentence_db.parallel_review import number_signal
from manabi_sentence_db.serialization import DataError, sha256_file

HOLDS = Path(__file__).with_name("review-holds-20261212.tsv")
DIGEST = re.compile("[0-9a-f]{64}")
WIKI = {"wikipedia-ja", "jaquad-ja", "wikipedia-kyoto-ja"}
LABEL = re.compile(
    r"_[（(]|\((?:日本|中国|官職|歌舞伎|地名|仏教|人物|元号|武将|氏族|鉄道|曖昧さ回避|[^()]{1,10}[市県町])\)"
)
GLOSS = re.compile(r"[（(][、，,）)]|英語ではあるいは、とも呼ばれる")
REPEAT = re.compile(r"をを|がが|ですです|[。！？!?]。")
YEAR = re.compile(r"(?<!\d)(?<!皇紀)(?<!紀元)([12]\d{3})年(?!代)")
EN_YEAR = re.compile(r"(?<![\d,.])([12]\d{3})(?!\d|[.,]\d|s\b)")
PAIR_PACKETS = {"pairs", "year-check"}
PACKETS = PAIR_PACKETS | {"other-random", "other-risk", "wiki-random", "wiki-risk"}


def load_holds(path=HOLDS):
    holds = {}
    positions = set()
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, delimiter="\t")
        if next(reader, []) != ["source_id", "ja_sha256", "en_sha256", "sample", "index"]:
            raise DataError("Invalid review header")
        for row in reader:
            if len(row) != 5:
                raise DataError("Invalid review columns")
            source, ja, en, packet, index = row
            key = source, ja, en
            if (not source.strip() or not DIGEST.fullmatch(ja) or packet not in PACKETS
                    or not re.fullmatch(r"0|[1-9][0-9]{0,2}", index) or int(index) >= 350
                    or not (DIGEST.fullmatch(en) if packet in PAIR_PACKETS else en == "-")
                    or key in holds or (packet, index) in positions):
                raise DataError(f"Invalid or repeated review on line {reader.line_num}")
            positions.add((packet, index))
            holds[key] = f"{packet}/{index}"
    if not holds:
        raise DataError("Missing review rows")
    return holds


def japanese_alert(source, text):
    if GLOSS.search(text):
        return "broken-gloss"
    if REPEAT.search(text):
        return "repetition"
    if source in WIKI:
        if LABEL.search(text):
            return "possible-title-label"
        reason = suspicion(text, version=4)
        if reason not in {"reference", "nominal", "missing_subject"}:
            return reason
    return None


def english_alert(text, english):
    if english.count("(") != english.count(")") or re.search(r"\b(?:onto|from|in)\s+,", english):
        return "english-format"
    signal = number_signal(text, english)
    if signal in {"different-numerals", "different-large-numerals"}:
        return signal
    # The general number check intentionally skips date strings, signs and ranges.
    # Keep the year-specific hint separate. Calendar conversions can cross Jan 1.
    years = YEAR.findall(normalize("NFKC", text))
    if len(years) == 1:
        normalized = normalize("NFKC", english)
        targets = EN_YEAR.findall(normalized)
        if len(targets) == 1 and abs(int(years[0]) - int(targets[0])) > 1:
            return "check-year"
        if not targets and not re.search(r"\d{3,}", normalized):
            return "possible-year-omission"
    return None


def screen(db, holds, emit):
    """Emit one alert per affected record, retaining independent reasons."""
    counts = Counter()
    for kind, query in (
        ("occurrence", """
            SELECT o.id,w.source_id,s.text_sha256,s.text,NULL FROM occurrences o
            JOIN works w ON w.id=o.work_id JOIN sentences s ON s.id=o.sentence_id
            WHERE s.language='ja' ORDER BY o.rowid
        """),
        ("translation", """
            SELECT t.id,w.source_id,s.text_sha256,s.text,t.text FROM translations t
            JOIN occurrences o ON o.id=t.occurrence_id AND t.sentence_id=o.sentence_id
            JOIN works w ON w.id=o.work_id JOIN sentences s ON s.id=o.sentence_id
            WHERE s.language='ja' AND t.language='en' ORDER BY t.rowid
        """),
    ):
        for identity, source, digest, text, english in db.execute(query):
            counts[kind] += 1
            if english is None:
                en = "-"
                signal = japanese_alert(source, text)
            else:
                en = hashlib.sha256(english.encode()).hexdigest()
                signal = english_alert(text, english)
            hold = holds.get((source, digest, en))
            if signal or hold:
                counts[kind + "_alerts"] += 1
                if signal:
                    counts[signal] += 1
                if hold:
                    counts[kind + "_holds"] += 1
                    if signal:
                        counts[kind + "_overlap"] += 1
                emit(dict(kind=kind, id=identity, source_id=source, signal=signal, hold=hold))
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--sha256", required=True, help="Expected compiled SQLite checksum")
    args = parser.parse_args()
    if sha256_file(args.database) != args.sha256:
        raise DataError("Compiled database checksum mismatch")
    uri = args.database.resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        counts = screen(db, load_holds(), lambda row: print(json.dumps(
            dict(database_sha256=args.sha256, **row), sort_keys=True)))
    print(json.dumps(dict(database_sha256=args.sha256, counts=counts), sort_keys=True),
          file=sys.stderr)


if __name__ == "__main__":
    main()
