import hashlib
import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from manabi_sentence_db.serialization import DataError

TEXT = "地球や金星と比べて火星の質量は小さい。"


@pytest.fixture
def screen(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    return importlib.import_module("wiki_recovery_screen")


def tagged(end="終止形-一般", start="名詞"):
    def token(s, pos):
        return SimpleNamespace(surface=s, feature=SimpleNamespace(pos1=pos, cForm=end))

    return [
        token("地球", start),
        token("や", "助詞"),
        token("金星", "名詞"),
        token("小さい", "形容詞"),
        token("。", "補助記号"),
    ]


def test_predicate_and_particles(screen):
    assert screen.rejection(TEXT, lambda _: tagged()) is None
    assert screen.rejection(TEXT, lambda _: tagged("連用形-一般")) == "predicate"
    assert screen.rejection(TEXT, lambda _: tagged(start="助詞")) == "start"
    assert screen.rejection(TEXT, lambda _: tagged()[:-1]) == "segmentation"


@pytest.mark.parametrize("text", [
    "次のような例を挙げることができる。",
    "青い空には白い雲がが浮かんでいる。",
    "教科の成績や生活の記録などが記載される＊＊。",
    "この時期には夏の花が山に咲いている。",
    "気温は、山頂では十度も低くなる",
    "③季節ごとに展示が入れ替わるようになっている。",
])
def test_reject_before_tagging(screen, text):
    assert screen.rejection(text, None)


def test_sample_draws_are_stable_and_disjoint(screen):
    texts = [f"{y}年に北海道で発見された。" for y in range(1980, 2020)]
    a, b = screen.samples(texts * 2, 10, b"trial")
    assert (a, b) == screen.samples(reversed(texts), 10, b"trial")
    assert len(set(a + b)) == 20
    with pytest.raises(DataError):
        screen.samples(texts, 0, b"trial")


def test_hold_catches_missing_reference_and_compound_risk(screen):
    assert screen.hold("譜例を用いて楽曲の特徴を説明している。")
    assert screen.hold("1990年、駅舎完成、広場完成、店舗開業を記録した。")
    assert not screen.hold(TEXT)


def test_select_all_unflagged_occurrences_with_original_ordinals(screen):
    doc = dict(
        native_id="52", language="ja", revision={"id": "98"}, license={"id": "CC-BY-SA-4.0"},
        sentences=[
            dict(source_ordinal=i, text=TEXT, content_flags=flags)
            for i, flags in [(1, []), (2, ["flag"]), (8, [])]
        ],
    )
    sel = screen.selection([doc], "snapshot", {TEXT})
    key = hashlib.sha256(TEXT.encode()).hexdigest()
    assert sel["examples"]["52"] == {"revision_id": "98", "sentences": [[1, key], [8, key]]}
    assert sel["schema_version"] == 3
    with pytest.raises(DataError):
        screen.selection([doc, doc], "snapshot", {TEXT})


def test_screened_replay_checks_union_and_separate_review_holds(screen):
    from io import BytesIO

    a, b = "市場では朝から魚が売られている。", "野原では毎年春になると花が咲く。"
    items = [
        dict(source_ordinal=i, text=t, content_flags=[])
        for i, t in enumerate([TEXT, a, b, TEXT])
    ]
    doc = dict(native_id="3", language="ja", revision={"id": "5"},
               license={"id": "CC-BY-SA-4.0"}, sentences=items)
    union = hashlib.sha256(a.encode()).digest()
    expected = hashlib.sha256(union).hexdigest()
    holds = dict(pilot=[], sample=[], reading=[hashlib.sha256(b.encode()).hexdigest()])

    def run(blob):
        return screen.screened([doc], "snap", lambda _: tagged(), BytesIO(blob), expected, holds)

    assert run(union) == screen.selection([doc], "snap", {TEXT})
    with pytest.raises(DataError, match="Wrong research union"):
        run(bytes(32))
    with pytest.raises(DataError, match="Truncated"):
        run(union[:-1])
