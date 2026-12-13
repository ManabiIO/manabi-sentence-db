"""Additional Japanese Wikipedia prose for review. Never edit source text."""
import hashlib
import re
from unicodedata import normalize

from release_screen import japanese_alert
from wiki_reading import CONTEXT, HARM
from wiki_recovery_screen import hold, rejection, risk
from wiki_reviewed_additions import EXCLUDE, PAIR, PREFIX, _reviewed_pins, calendar_hold

# Year labels only. Do not infer dates from the old lunisolar calendar.
EARLY_MODERN = {
    "天正": (1573, 1592), "文禄": (1592, 1596), "慶長": (1596, 1615),
    "元和": (1615, 1624), "寛永": (1624, 1644), "正保": (1644, 1648),
    "慶安": (1648, 1652), "承応": (1652, 1655), "明暦": (1655, 1658),
    "万治": (1658, 1661), "寛文": (1661, 1673), "延宝": (1673, 1681),
    "天和": (1681, 1684), "貞享": (1684, 1688), "元禄": (1688, 1704),
    "宝永": (1704, 1711), "正徳": (1711, 1716), "享保": (1716, 1736),
    "元文": (1736, 1741), "寛保": (1741, 1744), "延享": (1744, 1748),
    "寛延": (1748, 1751), "宝暦": (1751, 1764), "明和": (1764, 1772),
    "安永": (1772, 1781), "天明": (1781, 1789), "寛政": (1789, 1801),
    "享和": (1801, 1804), "文化": (1804, 1818), "文政": (1818, 1830),
    "天保": (1830, 1844), "弘化": (1844, 1848), "嘉永": (1848, 1854),
    "安政": (1854, 1860), "万延": (1860, 1861), "文久": (1861, 1864),
    "元治": (1864, 1865), "慶応": (1865, 1868),
}
OLD = r"(" + "|".join(EARLY_MODERN) + r")(元|[1-9][0-9]?)年"
WESTERN = r"(1[5-8][0-9]{2})年"
DUAL = re.compile(rf"(?<![0-9])(?:{WESTERN}\({OLD}\)|{OLD}\({WESTERN}\))")
LEAD = re.compile(r"^(?:かつては|一般に|通常、|基本的に|一部の|ほとんどの|多くの|通常は|主な|原則として)")
NOTE = re.compile(r"(?<=[一-龥々ァ-ヺーぁ-ゖ])\(([一-龥々ァ-ヺーぁ-ゖ・]{2,15}|[A-Za-z]{2,12})\)")
SUSPICIOUS = re.compile(
    r"をを|がが|をこと|とをして|ことよって|ことでき|を行なうた|していいる|同じく|"
    r"年月日|翌[0-9０-９]|前年|両国|前回|後者|の件|現役時代|下表|各項|別記|当該|"
    r"^[（(・、]|[（(]・|・[）)]|・・|現[在行]の形|などである。$"
)


def check_old(match):
    year, name, n, name2, n2, year2 = match.groups()
    start, end = EARLY_MODERN[name or name2]
    return start + int((n or n2).replace("元", "1")) - 1 == int(year or year2) <= end


def classify(text, tagger, previous):
    """Classify a review candidate, requiring existing context for dependent leads.

    Parenthetical removal and NFKC are diagnostic only. Unsupported year
    pairs must not take the gloss path, including an era's first year.
    """
    if (len(text) > 80 or risk(text) > 1 or text.count("、") > 3 or hold(text)
            or HARM.search(text) or CONTEXT.search(text) or EXCLUDE.search(text)
            or SUSPICIOUS.search(text) or japanese_alert("wikipedia-ja", text)
            or calendar_hold(text)):
        return
    normalized = normalize("NFKC", text)
    base = text
    if "(" in normalized:
        if normalized.count("(") != 1 or normalized.count(")") != 1:
            return
        early = DUAL.search(normalized)
        if early:
            if not check_old(early):
                return
            label = "historical-year"
        elif PAIR.search(normalized):
            label = "modern-year"
        elif NOTE.search(normalized) and "元年)" not in normalized:
            label = "gloss"
        else:
            return
        base = re.sub(r"\([^()]+\)|（[^（）]+）", "", text, count=1)
        if base == text:
            return
    elif LEAD.match(text):
        label = "general"
        base = LEAD.sub("", text, count=1)
    elif PREFIX.match(text):
        label = "connected"
    else:
        return
    if PREFIX.match(base):
        if not previous:
            return
        base = PREFIX.sub("", base, count=1)
    if rejection(base, tagger):
        return
    if not previous:
        tokens = list(tagger(base))
        if not any(t.feature.pos1 == "助詞" and t.surface in {"は", "が"}
                   and tokens[i-1].feature.pos1 == "名詞" for i, t in enumerate(tokens[1:], 1)):
            return
    return label


def reviewed_pins(documents, prior, approved, tagger):
    """Extend a verified schema 3 selection with the frozen second review."""
    def qualifies(text, tagger, previous):
        if not previous and text.startswith(("こうして", "以上")):
            return False
        return classify(text, tagger, previous)

    return _reviewed_pins(documents, prior, approved, tagger, qualifies)


def review_order(texts):
    """Replay random and disjoint risk-ranked draws, then the remaining texts."""
    from wiki_recovery_screen import samples

    texts = set(texts)
    draw, alerts = samples(texts, 360, b"gloss-expansion-v1")
    rest = texts.difference(draw, alerts)
    return draw + alerts + sorted(rest, key=lambda t: hashlib.sha256(("wiki-v3:" + t).encode()).digest())


def inventory():
    """Load the decisions and source bindings for this specific review."""
    from pathlib import Path

    from manabi_sentence_db.serialization import DataError, parse_json

    raw = Path(__file__).with_name("wiki-gloss-review.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != (
        "e226fa5db59a2162577894777ca9b7b912001fa4cd38c7bde26a1a8aa8e602f6"
    ):
        raise DataError("Changed Wikipedia review inventory")
    return parse_json(raw)


def replay(cohort, documents, prior, manifest, tagger):
    """Replay a frozen selection. Even a missing repeated position is an error."""
    from manabi_sentence_db.document_selection import validate_selection
    from manabi_sentence_db.serialization import DataError, digest_json

    review = inventory()
    receipt = review["cohorts"].get(cohort)
    if receipt is None or digest_json(prior) != receipt["prior"]:
        raise DataError("Incorrect prior Wikipedia selection")
    validate_selection(prior, [manifest])
    result = reviewed_pins(documents, prior, set(review["approved"]), tagger)
    validate_selection(result, [manifest])
    if digest_json(result) != receipt["updated"]:
        raise DataError("Wikipedia review did not reproduce all positions")
    return result
