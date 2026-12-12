import hashlib
import importlib
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import pytest
from test_normalized_admission import fixture_tables, write_archive

from manabi_sentence_db.normalized_database import build_normalized_database
from manabi_sentence_db.serialization import DataError


@pytest.fixture
def review(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    return importlib.import_module("release_screen")


def test_review_inventory(review):
    holds = review.load_holds()
    assert Counter(label.split("/")[0] for label in holds.values()) == {
        "wiki-random": 30, "other-random": 38, "wiki-risk": 176, "other-risk": 100, "pairs": 90,
        "year-check": 47,
    }


@pytest.mark.parametrize("fault", ["ja", "en", "repeat", "position", "index", "short"])
def test_reject_invalid_holds(review, tmp_path, fault):
    path = tmp_path / "holds.tsv"
    header, *rows = review.HOLDS.read_text().splitlines()
    first = next(row for row in rows if "\tother-risk\t" in row)
    second = next(row for row in rows if "\tpairs\t" in row)
    fields = second.split("\t")
    if fault == "ja":
        fields[1] = "A" * 64
    if fault == "en":
        fields[2] = "-"
    if fault == "repeat":
        fields = first.split("\t")
    if fault == "position":
        fields[2:] = first.split("\t")[2:]
    if fault == "index":
        fields[-1] = "350"
    if fault == "short":
        fields.pop()
    path.write_text("\n".join([header, first, "\t".join(fields)]))
    with pytest.raises(DataError):
        review.load_holds(path)


@pytest.mark.parametrize(("text", "reason"), [
    ("天和_(日本)元年に移転した。", "possible-title-label"),
    ("その名は（、古い呼称）に由来する。", "broken-gloss"),
    ("英語ではあるいは、とも呼ばれる。", "broken-gloss"),
    ("この人物がが登場した。", "repetition"),
    ("図書館の場所は下図を参照のこと。", "list"),
    ("二人は仲良くなった]。", "unbalanced"),
    ("その後、弟は自転車で帰宅した。", None),
    ("雨が降っている。", None),
])
def test_review_signals(review, text, reason):
    assert review.japanese_alert("wikipedia-ja", text) == reason


def test_signals_do_not_generalize_article_rules_to_chat(review):
    assert review.japanese_alert("dialogue", "以下の通りです。") is None
    assert review.english_alert("1869年に建てられた。", "Built in 1969.") == "different-numerals"
    assert review.english_alert("一度もない。", "Never (once.") == "english-format"
    assert review.english_alert("犬が一匹。", "One dog.") is None


def test_exact_pair_never_suppresses_another_translation_or_occurrence(review, tmp_path):
    tables = fixture_tables()
    original = tables["translations"][0]
    other = "A dog is playing in the yard."
    tables["translations"].append(dict(original, id="second", text=other,
                                       text_sha256=hashlib.sha256(other.encode()).hexdigest()))
    database = tmp_path / "corpus.sqlite"
    build_normalized_database(write_archive(tmp_path, tables), database)
    ja = tables["sentences"][0]["text_sha256"]
    holds = {("fixture", ja, original["text_sha256"]): "pairs/0",
             ("other", ja, "-"): "other-random/1"}
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
        alerts = []
        counts = review.screen(db, holds, alerts.append)
        assert counts == {"occurrence": 1, "translation": 2, "translation_alerts": 1,
                          "translation_holds": 1}
        assert alerts == [dict(id="t", source_id="fixture", kind="translation",
                               signal=None, hold="pairs/0")]
        emitted = []
        review.screen(db, {("fixture", ja, "-"): "other-risk/7"}, emitted.append)
        assert [r["id"] for r in emitted] == ["o"]


@pytest.mark.parametrize(("ja", "en", "expected"), [
    ("明治2年（１８６９年）に100石を賜った。", "In 1969 he was granted 100-koku.", "check-year"),
    ("1886年8月に開いた。", "Opened in August 1866.", "check-year"),
    ("1886年8月に開いた。", "Opened in August.", "possible-year-omission"),
    ("明治5年（1872年）12月に生まれた。", "Born in January 1873.", None),
    ("昭和15年、日本紀元2600年のことだった。", "In 1940, the 2,600th anniversary.", None),
    ("平成21年（皇紀2669年）に開いた。", "It opened in 2009 (the 2,669th year).", None),
    ("1990年代に始まった。", "It began in the nineties.", None),
])
def test_calendar_review(review, ja, en, expected):
    assert review.english_alert(ja, en) == expected
