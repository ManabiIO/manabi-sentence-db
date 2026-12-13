"""Screen additional Wikipedia prose while retaining the exact original text."""

import calendar
import hashlib
import re
import unicodedata

from wiki_reading import CONTEXT, HARM
from wiki_recovery_screen import _pins, rejection, risk

from manabi_sentence_db.serialization import DataError
from manabi_sentence_db.wikipedia_footnotes import TRANSFORMATION

ERA = {"明治": (1868, 1912), "大正": (1912, 1926), "昭和": (1926, 1989),
       "平成": (1989, 2019), "令和": (2019, None)}
ERA_YEAR = r"(" + "|".join(ERA) + r")(元|[1-9][0-9]?)年"
YEAR = r"([12][0-9]{3})年"
PAIR = re.compile(
    rf"(?<![0-9])(?:{YEAR}\({ERA_YEAR}\)|{ERA_YEAR}\({YEAR}\))"
)
GLOSS = re.compile(r"(?<=[一-龥々ァ-ヺー])\((?:[A-Z]{2,6}|[ぁ-ゖー]{2,9}|[一-龥々]{2,6})\)")
PREFIX = re.compile(r"^(?:また、|さらに、|しかし、|一方、|なお、|例えば、|特に、)")
EXCLUDE = re.compile(
    r"関連項目|参照|下の通り|次の|乃至|下式|すなわち|時点|住所|番地|丁目|"
    r"次に|後掲|同上|本文|別項|一覧|後段|他方|前記|以下|の通り|のとおり|"
    r"と言う|示唆させ|王位に着|が施行されると|など分裂|にに|等。"
)


def valid_pair(match):
    y, era, n, era2, n2, y2 = match.groups()
    start, end = ERA[era or era2]
    year = int(y or y2)
    return year == start + int((n or n2).replace("元", "1")) - 1 and (end is None or year <= end)


def eligible(text, tagger, previous):
    """Previous means a verified adjacent pin in this exact page revision."""
    if (len(text) > 65 or risk(text) > 1 or text.count("、") > 2
            or HARM.search(text) or CONTEXT.search(text) or EXCLUDE.search(text)):
        return False
    normalized = unicodedata.normalize("NFKC", text)
    if PREFIX.match(text):
        if not previous or "(" in normalized:
            return False
        base = PREFIX.sub("", text)
    else:
        pair = PAIR.search(normalized)
        if pair and valid_pair(pair):
            base = re.sub(r"[(（][^()（）]+[)）]", "", text, count=1)
        elif GLOSS.search(normalized) and not re.search("[0-9]", normalized):
            base = re.sub(r"[(（][^()（）]+[)）]", "", text, count=1)
        else:
            return False
    if base == text or rejection(base, tagger):
        return False
    tokens = list(tagger(base))
    return any(t.feature.pos1 == "助詞" and t.surface in {"は", "が"}
               and tokens[i-1].feature.pos1 == "名詞"
               for i, t in enumerate(tokens[1:14], 1))


# For 1912 and 1926 both labels occur on the day of imperial succession.
TRANSITIONS = {1912: ("大正", 730, 730), 1926: ("昭和", 1225, 1225),
               1989: ("平成", 108, 107), 2019: ("令和", 501, 430)}


def calendar_hold(text):
    """Check only adjacent modern year pairs. Leave lunar dates alone."""
    source = unicodedata.normalize("NFKC", text)
    for pair in PAIR.finditer(source):
        if not valid_pair(pair):
            return True
        y, era, _, era2, _, y2 = pair.groups()
        year = int(y or y2)
        stamp = re.match(r"の?(\d{1,2})月(?:(\d{1,2})日)?", source[pair.end():])
        if year < 1873 or not stamp:
            continue
        month, day = int(stamp[1]), int(stamp[2] or 1)
        try:
            last = calendar.monthrange(year, month)[1]
        except ValueError:
            return True
        if not 1 <= day <= last:
            return True
        if year in TRANSITIONS:
            newer, first_new, last_old = TRANSITIONS[year]
            if (era or era2) == newer:
                if month * 100 + (day if stamp[2] else last) < first_new:
                    return True
            elif month * 100 + day > last_old:
                return True
    return False


def reviewed_pins(documents, prior, approved, tagger):
    """Recheck all prior pins and admit only reviewed additions in this snapshot.

    A leading conjunction may depend on an earlier original occurrence. Never
    use a new candidate, another revision or a nearby ordinal across a gap.
    """
    return _reviewed_pins(documents, prior, approved, tagger, eligible)


def _reviewed_pins(documents, prior, approved, tagger, qualifies):
    if (prior.get("schema_version") != 3 or prior.get("source_id") != "wikipedia-ja"
            or prior.get("extraction") != TRANSFORMATION
            or sorted(prior["examples"], key=int) != prior["page_ids"]):
        raise DataError("Expected schema 3 recovery pins")
    positions = {}
    pages = set()
    for doc in documents:
        page = doc["native_id"]
        if (page in pages or doc["language"] != "ja" or doc["license"]["id"] != "CC-BY-SA-4.0"
                or doc.get("source_id", "wikipedia-ja") != "wikipedia-ja"):
            raise DataError("Expected unique Japanese Wikipedia pages")
        pages.add(page)
        revision = doc["revision"]["id"]
        old = prior["examples"].get(page, {"revision_id": revision, "sentences": []})
        expected = dict(old["sentences"])
        if revision != old["revision_id"] or len(expected) != len(old["sentences"]):
            raise DataError("Prior revision or ordinal mismatch")
        seen = set()
        for item in doc["sentences"]:
            i = item["source_ordinal"]
            if i in seen:
                raise DataError("Repeated source ordinal")
            seen.add(i)
            text = item["text"]
            key = hashlib.sha256(text.encode()).digest()
            if i in expected:
                if item["content_flags"] or key.hex() != expected[i]:
                    raise DataError("Prior occurrence changed")
            elif (item["content_flags"] or key.hex() not in approved
                  or calendar_hold(text) or not qualifies(text, tagger, i - 1 in expected)):
                continue
            positions.setdefault(key, []).append((page, i, revision))
        if not seen.issuperset(expected):
            raise DataError("Missing prior occurrence")
    if not pages.issuperset(prior["examples"]):
        raise DataError("Missing prior page")
    return _pins(prior["snapshot_id"], positions)
