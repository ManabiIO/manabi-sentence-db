import hashlib
import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from manabi_sentence_db.serialization import DataError

TOOLS = Path(__file__).resolve().parents[1] / "tools"
PREVIOUS = "春にはたくさんの鳥が集まってくる。"
TEXT = "また、公園では秋に多くの花が咲いている。"


@pytest.fixture
def additions(monkeypatch):
    monkeypatch.syspath_prepend(str(TOOLS))
    return importlib.import_module("wiki_reviewed_additions")


def digest(t):
    return hashlib.sha256(t.encode()).hexdigest()


def tagger(text):
    return [
        SimpleNamespace(surface=t, feature=SimpleNamespace(pos1=p, cForm="終止形-一般"))
        for t, p in zip(["多くの", "花", "が", "咲く", "。"],
                        ["形容詞", "名詞", "助詞", "動詞", "補助記号"], strict=True)
    ]


@pytest.mark.parametrize("text", [
    "1917年（大正7年）", "平成元年(1988年)", "１９８９年（昭和６４年）３月９日",
    "平成元年（1989年）1月7日", "令和元年（2019年）の4月", "明治46年（1913年）",
    "1926年（大正15年）12月26日", "令和5年（2023年）2月29日",
    "2019年（令和元年）5月から2020年（令和元年）まで",
])
def test_hold_conflicting_dates(additions, text):
    assert additions.calendar_hold(text)


@pytest.mark.parametrize("text", [
    "令和13年（2031年）", "1989年（平成元年）1月", "2019年（平成31年）4月30日",
    "1912年（明治45年）7月30日", "１９８９年（昭和６４年）１月７日",
    "大正元年（1912年）7月30日", "平成元年（1989年）1月8日",
    "令和元年（2019年）5月1日", "2019年の出来事", "昭和64年（1989年）",
])
def test_allow_ambiguous_months_and_transition_days(additions, text):
    assert not additions.calendar_hold(text)


def page():
    return dict(native_id="12", language="ja", license={"id": "CC-BY-SA-4.0"},
                revision={"id": "84"}, sentences=[
                    dict(text=PREVIOUS, source_ordinal=7, content_flags=[]),
                    dict(text=TEXT, source_ordinal=8, content_flags=[]),
                ])


def test_context_never_bridges_omissions_or_other_pages(additions):
    prior = additions._pins("snap", {bytes.fromhex(digest(PREVIOUS)): [("12", 7, "84")]})
    doc = page()
    keep = {digest(TEXT)}
    result = additions.reviewed_pins([doc], prior, keep, tagger)
    assert result["examples"]["12"]["sentences"] == [[7, digest(PREVIOUS)], [8, digest(TEXT)]]
    assert additions.reviewed_pins([doc], prior, set(), tagger) == prior
    doc["sentences"][1]["source_ordinal"] = 9
    other = dict(page(), native_id="13")
    assert additions.reviewed_pins([doc, other], prior, keep, tagger) == prior
    doc["revision"]["id"] = "85"
    with pytest.raises(DataError, match="revision"):
        additions.reviewed_pins([doc], prior, keep, tagger)


def test_prior_and_flags(additions):
    prior = additions._pins("snap", {bytes.fromhex(digest(PREVIOUS)): [("12", 7, "84")]})
    doc = page()
    doc["sentences"][1]["content_flags"] = ["sensitive"]
    assert additions.reviewed_pins([doc], prior, {digest(TEXT)}, tagger) == prior
    with pytest.raises(DataError, match="Missing prior page"):
        additions.reviewed_pins([], prior, set(), tagger)
    doc["sentences"][0]["text"] = TEXT
    with pytest.raises(DataError, match="changed"):
        additions.reviewed_pins([doc], prior, set(), tagger)


def test_frozen_additions():
    raw = (TOOLS / "wiki-additions.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "d3d2a6e29abf376b36f6f9b9f0ab46a51d22306d41c650912bc156c522f7d734"
    rows = json.loads(raw)
    assert len(rows) == 3511 and rows == sorted(set(rows))
