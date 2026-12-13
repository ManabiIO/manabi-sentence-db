import hashlib
import importlib
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from manabi_sentence_db.serialization import DataError

TOOLS = Path(__file__).resolve().parents[1] / "tools"


@pytest.fixture
def review(monkeypatch):
    monkeypatch.syspath_prepend(str(TOOLS))
    return importlib.import_module("wiki_gloss_review")


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def tagger(text):
    return [
        SimpleNamespace(surface=t, feature=SimpleNamespace(pos1=p, cForm="終止形-一般"))
        for t, p in zip(["庭", "で", "花", "が", "咲く", "。"],
                        ["名詞", "助詞", "名詞", "助詞", "動詞", "補助記号"], strict=True)
    ]


@pytest.mark.parametrize("label,year", [
    ("modern-year", "平成元年（1989年）1月8日"),
    ("historical-year", "１８５４年（安政元年）"),
    ("historical-year", "慶応4年(1868年)"),
    ("historical-year", "天正元年（1573年）"),
    (None, "1855年（安政元年）"),
    (None, "安政7年（1861年）"),
    (None, "明治元年（1869年）"),
    (None, "平成元年（1989年）1月7日"),
    (None, "1868年（不明元年）"),
    (None, "令和元年（2019年）4月30日"),
])
def test_year_labels(review, label, year):
    assert review.classify(f"{year}に大きな公園が町の中心に作られた。", tagger, False) == label


def test_context_and_unchanged_text(review):
    from wiki_recovery_screen import _pins

    first = "公園には大きな池があった。"
    note = "公園の桜（ソメイヨシノ）が今年も美しく咲いている。"
    lead = "また、公園では秋に多くの花が咲いている。"
    assert review.classify(note, tagger, False) == "gloss"
    assert not review.classify(note.replace("公園", "公園（庭園）"), tagger, True)
    assert not review.classify(note.replace("）", ")"), tagger, True)
    prior = _pins("snap", {bytes.fromhex(digest(first)): [("12", 7, "84")]})
    doc = dict(native_id="12", language="ja", license={"id": "CC-BY-SA-4.0"},
               revision={"id": "84"}, sentences=[
                   dict(text=t, source_ordinal=i, content_flags=[])
                   for i, t in enumerate([first, note, lead], 7)
               ])
    keep = {digest(note), digest(lead)}
    new = review.reviewed_pins([doc], prior, keep, tagger)
    assert new["examples"]["12"]["sentences"] == [[7, digest(first)], [8, digest(note)]]
    assert review.reviewed_pins([doc], new, keep, tagger)["examples"]["12"]["sentences"][-1] == [
        9, digest(lead)
    ]
    doc["sentences"][1]["content_flags"] = ["sensitive"]
    assert review.reviewed_pins([doc], prior, keep, tagger) == prior
    doc["sentences"][1].update(text="こうして" + note, content_flags=[], source_ordinal=12)
    keep.add(digest("こうして" + note))
    assert review.reviewed_pins([doc], prior, keep, tagger) == prior
    doc["revision"]["id"] = "99"
    with pytest.raises(DataError, match="revision"):
        review.reviewed_pins([doc], prior, keep, tagger)
    with pytest.raises(DataError, match="prior"):
        review.replay("oct", [], prior, {}, tagger)


def test_draw_order_and_frozen_inventory(review):
    rows = [f"{n}年には春の花が咲いた。" for n in range(1000, 2000)]
    order = review.review_order(iter(rows + rows))
    assert len(order) == 1000 and order == review.review_order(reversed(rows))
    assert set(order) == set(rows)
    data = review.inventory()
    assert data["schema_version"] == 1
    for key, n in [("approved", 6628), ("withheld", 658)]:
        keys = data[key]
        assert keys == sorted(set(keys)) and len(keys) == n
        assert all(re.fullmatch("[0-9a-f]{64}", h) for h in keys)
    assert set(data["approved"]).isdisjoint(data["withheld"])
    cohorts = data["cohorts"]
    assert set(cohorts) == {"first", "middle", "last", "oct", "gap"}
    assert sum(c["additional_positions"] for c in cohorts.values()) == 6704
    for c in cohorts.values():
        assert c["positions"] - c["prior_positions"] == c["additional_positions"]
        assert c["new_distinct"] <= c["additional_positions"]
