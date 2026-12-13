"""Replay disjoint random and targeted English review on a normalized Kyoto database.

Stream JSONL for offline inspection only. Signals never exclude a translation.
Input must be a completed, immutable database from build_normalized_database.
"""

import argparse
import collections
import hashlib
import json
import re
import sqlite3
import sys
from contextlib import closing
from decimal import Decimal
from heapq import nsmallest
from pathlib import Path
from unicodedata import normalize

from release_screen import EN_YEAR, YEAR

from manabi_sentence_db.kyoto_wikipedia import _REVIEW
from manabi_sentence_db.serialization import DataError, canonical_json, sha256_file

comment = re.compile(
    r"\b(?:please (?:check|confirm|change|read|correct|refer|verify|see|note|translate|use)"
    r"|original (?:sentence|text|japanese|translation)|should (?:be (?:changed|translated|corrected|deleted|replaced)|read)|translation (?:is|of this)"
    r"|mistranslat\w*|typo\w*|not translated|correct translation"
    r"|i (?:think|suggest|cannot|can.t|wonder|am not|don.t|believe)|you (?:should|mean)"
    r"|check (?:the|this|whether|if)|translator.s note|meaning (?:is |of )?unclear|as (?:above|below)|no (?:translation|change)"
    r"|recheck|correction)\b|^(?:check|delete|question|comment|note|ok|same|error|wrong|omit|correct|n/?a)\b|\?\?+",
    re.I,
)
MONTHS = {
    k: i
    for i, k in enumerate(
        (
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ),
        1,
    )
}
date_ja = re.compile(
    r"(?<![0-9])((?:18[789]|19[0-9]|20[0-9])[0-9])年(?:\([^()]{1,9}年\))?([01]?\d)月([0-3]?\d)日"
)
date_en = re.compile(
    r"\b(" + "|".join(MONTHS) + r") (\d{1,2})(?:st|nd|rd|th)?(?:,)? (\d{4})\b", re.I
)


def date_hint(j, e):
    a = date_ja.findall(j)
    b = date_en.findall(e)
    if len(a) != 1 or len(b) != 1:
        return
    y, m, d = map(int, a[0])
    mon, day, year = b[0]
    if y >= 1873 and (y, m, d) != (int(year), MONTHS[mon.title()], int(day)):
        return "date"


jage = re.compile(r"(?<!\d)(\d{2,3})(?:歳|才)")
eage = re.compile(r"(?:age(?:d| of)? |[Aa]t )(\d{2,3})\b|\b(\d{2,3})[ -]years?[ -]old", re.I)


def age_hint(j, e):
    a = jage.findall(j)
    b = eage.findall(e)
    if len(a) == len(b) == 1 and abs(int(a[0]) - int("".join(b[0]))) > 2:
        return "age"


JUNIT = "km|cm|mm|m|キロメートル|センチメートル|ミリメートル|メートル|円|石|%|パーセント|人|名|軒|戸|箇所|ヶ所|両|歳|才"
EUNIT = "km|cm|mm|m|kilometers?|kilometres?|centimeters?|centimetres?|millimeters?|millimetres?|meters?|metres?|yen|koku|%|percent|people|persons?|households?|houses?|places?|cars?|years? old"
mapping = {
    "キロメートル": "km",
    "センチメートル": "cm",
    "ミリメートル": "mm",
    "メートル": "m",
    "円": "yen",
    "石": "koku",
    "パーセント": "%",
    "人": "people",
    "名": "people",
    "戸": "households",
    "軒": "houses",
    "箇所": "places",
    "ヶ所": "places",
    "両": "cars",
    "歳": "years old",
    "才": "years old",
    "percent": "%",
    "person": "people",
    "persons": "people",
    "house": "houses",
    "place": "places",
    "car": "cars",
    "household": "households",
    "year old": "years old",
}
for prefix, i in (("kilo", "k"), ("centi", "c"), ("milli", "m"), ("", "")):
    for suff in ("meter", "metre", "meters", "metres"):
        mapping[prefix + suff] = i + "m"
NUM = r"(?:[1-9]\d{0,2}(?:,\d{3})+|\d+)(?:\.\d+)?"
jap = re.compile(
    r"(?<![.\d,万千百十億])((?:"
    + NUM
    + r"[億万千百十])*(?:"
    + NUM
    + r")?)\s*("
    + JUNIT
    + r")(?![a-zA-Z])",
    re.I,
)
eng = re.compile(
    r"(?<![.\d,])(" + NUM + r")\s*(million |thousand |billion )?(" + EUNIT + r")(?![a-zA-Z])", re.I
)
mag = {
    "億": 10**8,
    "万": 10000,
    "千": 1000,
    "百": 100,
    "十": 10,
    "": 1,
    "million": 10**6,
    "thousand": 1000,
    "billion": 10**9,
}
units = re.compile("(" + NUM + r")([億万千百十]?)")


def numbers(j, e):
    """Compare simple scaled quantities only when a common unit is present.

    These are review hints. Ranges, era conversions, historical units and
    Japanese age reckoning can all give legitimate differences.
    """
    jp = collections.defaultdict(list)
    en = collections.defaultdict(list)
    for num, unit in jap.findall(j):
        if not num:
            continue
        v = sum(Decimal(n.replace(",", "")) * mag[power] for n, power in units.findall(num))
        jp[mapping.get(unit.lower(), unit.lower())].append(v)
    for num, scale, unit in eng.findall(e):
        v = Decimal(num.replace(",", "")) * mag[scale.strip().lower()]
        en[mapping.get(unit.lower(), unit.lower())].append(v)
    for k in sorted(jp.keys() & en.keys()):
        a = sorted(jp[k])
        b = sorted(en[k])
        if a != b and len(a) == len(b) and not set(a) & set(b):
            return (k, str(a[0]), str(b[0]))


# Historical packet also included two separately identified short Japanese remnants.
REMNANTS = {"tr_ee35abc46d4ea0979ef734ef93964468", "tr_3782092ca568b47f055665ef1199c4c5"}
ERA_START = {"明治": 1868, "大正": 1912, "昭和": 1926, "平成": 1989, "令和": 2019}


def classify(r):
    """Select one review packet per pair, preserving precedence on replay."""
    ja, en = r["ja"], r["en"]
    if not ja or not en:
        raise DataError("Empty Kyoto pair")
    if comment.search(en):
        return "editor"
    if not re.search("[a-zA-Z]", en):
        return "nonlatin"
    if re.search("[ぁ-ゖァ-ヺ一-龥]", en):
        if r["id"] in REMNANTS or re.search("[ぁ-ゖァ-ヺ一-龥]{8,}", en):
            return "tail"
    elif len(en) <= 12 or len(en) / len(ja) < 0.85:
        return "tail" if len(ja) >= 12 else "short"
    elif len(en) / len(ja) >= 22.5:
        return "tail"
    j, e = normalize("NFKC", ja), normalize("NFKC", en)
    hint = date_hint(j, e) or age_hint(j, e)
    if hint:
        return hint
    if re.search("[0-9]", j) and re.search("[0-9]", e) and numbers(j, e):
        return "numbers"
    jy = set(map(int, YEAR.findall(j)))
    ey = set(map(int, EN_YEAR.findall(e)))
    if re.search(
        r"\bPROBABLY\b|\b(?:same as (?:above|before)|same as (?:the )?(?:previous|preceding)"
        r"|see above|same translation|not applicable|needs? (?:checking|confirmation)|no need to translate|unable to translate|please revise)\b|(?:=>|->)",
        e,
    ):
        return "notes"
    elif jy and ey and any(all(abs(y - x) > 1 for x in ey) for y in jy):
        return "years"
    elif (
        len(ey) == 1
        and not jy
        and (dates := re.findall("(明治|昭和|大正|平成|令和)(元|[0-9]{1,2})年(?!代)", j))
        and len(dates) == 1
        and ERA_START[dates[0][0]] + int(dates[0][1].replace("元", "1")) - 1 not in ey
    ):
        return "era"
    elif re.search(
        r"\b(the|to|from|by|was|for|also|during|as|since|toward|have|will|an|because|there|their"
        r"|and|which|of|is|at|this|that|these|are|were|been|who|its|has|had|his|her|with|they|after|however|a|in) \1\b",
        e,
        re.I,
    ):
        return "repeat"

    return None


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def records(db):
    sql = """SELECT t.id,t.occurrence_id,s.text,t.text,
           json_extract(w.metadata_json,'$.native_id'),o.ordinal
           FROM translations t JOIN occurrences o
           ON t.occurrence_id=o.id AND t.sentence_id=o.sentence_id
           JOIN works w ON o.work_id=w.id JOIN sentences s ON o.sentence_id=s.id
           WHERE t.language='en' AND s.language='ja' AND w.source_id='wikipedia-kyoto-ja'
           ORDER BY t.rowid"""
    for i, oid, ja, en, w, n in db.execute(sql):
        yield dict(id=i, oid=oid, ja=ja, en=en, work=w, ordinal=n)


def packets(db):
    # Rank IDs first so subsequent heuristics cannot bias the random draw.
    sample = nsmallest(360, records(db), key=lambda r: digest("kyoto-after-review-v2:" + r["id"]))
    random_ids = {r["id"] for r in sample}
    yield from (("random", r) for r in sample)
    short = collections.defaultdict(list)
    for r in records(db):
        if r["id"] in random_ids:
            continue
        group = classify(r)
        if group:
            yield group, r
        else:
            en = normalize("NFKC", r["en"])
            if len(en) <= 75:
                short[en].append(r)
    for group in short.values():
        lengths = [len(r["ja"]) for r in group]
        if max(lengths) >= 15 and max(lengths) >= min(lengths) * 1.8:
            yield from (("same", r) for r in group)


def decision(row):
    pair = _REVIEW.get(row["work"], {}).get(str(row["ordinal"] + 1))
    if pair is None:
        return None
    if pair[:2] != (digest(row["ja"]), digest(row["en"])):
        raise DataError("Reviewed Kyoto pair changed")
    return pair[-1]


def replay(path, expected, emit):
    if sha256_file(path) != expected:
        raise DataError("Compiled database checksum mismatch")
    counts = collections.Counter()
    withheld = collections.Counter()
    hashes = collections.defaultdict(hashlib.sha256)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        for packet, row in packets(db):
            hashes[packet].update(canonical_json(row) + b"\n")
            reason = decision(row)
            if reason:
                withheld[packet] += 1
            emit(
                dict(
                    database_sha256=expected,
                    packet=packet,
                    index=counts[packet],
                    reason=reason,
                    **row,
                )
            )
            counts[packet] += 1
    return {
        k: dict(count=v, withheld=withheld[k], sha256=hashes[k].hexdigest())
        for k, v in counts.items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument(
        "--verify", type=Path, help="Check packet checksums and counts against an earlier report"
    )
    args = parser.parse_args()
    result = replay(args.database, args.sha256, lambda r: print(json.dumps(r, ensure_ascii=False)))
    report = dict(database_sha256=args.sha256, packets=result)
    print(json.dumps(report, sort_keys=True), file=sys.stderr)
    if args.verify and report != json.loads(args.verify.read_bytes()):
        raise DataError("Kyoto packet replay mismatch")


if __name__ == "__main__":
    main()
