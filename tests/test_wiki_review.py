import hashlib
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def review(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    return importlib.import_module("wiki_review")


def row(s):
    return {"text": s, "text_sha256": hashlib.sha256(s.encode()).hexdigest()}


@pytest.mark.parametrize(
    "text,reason",
    [
        ("次の各地区は繭の集散地として栄えた。", "list"),
        ("出典は右記のものを使用する。", "list"),
        ("記事には脚注がある。", "markup"),
        ("名前は、。", "boundary"),
        ("海をを見た。", "repetition"),
        ("日本では雨靴、ゴム長などと呼ばれる。", "missing_subject"),
        ("台湾の半導体産業は、同島で生産される電力の大きな割合を消費している。", "reference"),
        ("町の名は（旧名にちなむ。", "unbalanced"),
        ("季節によって風向きが変わる。", None),
    ],
)
def test_suspicion(review, text, reason):
    assert review.suspicion(text) == reason


def test_samples_are_distinct_stable_and_disjoint(review):
    rows = [row(f"次の各地区は繭の集散地として栄えた。{i}") for i in range(100)]
    kwargs = dict(seed="test", random_size=10, per_reason=100)
    sample, alerts = review.sample_review(rows + rows, **kwargs)
    assert (sample, alerts) == review.sample_review(reversed(rows), **kwargs)
    assert len(sample) == 10 and len(alerts) == 90
    assert len({r["text"] for r in sample + alerts}) == 100
    assert all(r["reason"] == "list" for r in alerts)
    with pytest.raises(ValueError):
        review.sample_review([dict(rows[0], text="changed")], **kwargs)


def test_flagged_in_population_only(review):
    rows = [dict(row(f"次のもの{i}"), content_flags=["violence"]) for i in range(20)]
    sample, alerts = review.sample_review(rows, seed="a", random_size=10, per_reason=20)
    assert len(sample) == 10 and not alerts


@pytest.mark.parametrize(
    "text,original,updated",
    [
        ("花の形は右図のようになる。", None, "list"),
        ("固定には以下のものが使われる。", None, "list"),
        ("北口からに至る。", None, "boundary"),
        ("と改め、再開した。", None, "boundary"),
        ("人々はまたは、別の種類である。", None, "repetition"),
        ("雨の日に使うもの。", "boundary", "nominal"),
        ("順番を守ること。", "boundary", "nominal"),
        ("、雨の日に使うもの。", "boundary", "boundary"),
        ("同店で使うもの。", "boundary", "reference"),
    ],
)
def test_follow_up(review, text, original, updated):
    assert review.suspicion(text) == original
    assert review.suspicion(text, version=2) == updated


def test_rule_change_preserves_random_arm(review):
    rows = [row(f"地図の記号{i}は右図のようになる。") for i in range(30)]
    kwargs = dict(seed="stable", random_size=5, per_reason=30)
    original, alerts = review.sample_review(rows, **kwargs)
    revised, new_alerts = review.sample_review(rows, version=2, **kwargs)
    assert original == revised and not alerts and len(new_alerts) == 25


def test_build_population_excludes_baseline_but_keeps_flags(review):
    prior = row("昔から残るもの。")
    items = [
        dict(r, ordinal=i, id=str(i), content_flags=flags)
        for i, (r, flags) in enumerate(
            [
                (prior, []),
                (row("初めて見るもの。"), []),
                (row("右図のように表す。"), ["violence"]),
            ]
        )
    ]
    doc = dict(
        language="ja",
        source_id="wikipedia-ja",
        native_id="5",
        revision={"id": "123"},
        sentences=items,
    )
    rows = list(review.build_rows([doc], {bytes.fromhex(prior["text_sha256"])}, "build"))
    assert [r["occurrence_id"] for r in rows] == ["1", "2"]
    assert rows[1]["content_flags"] == ["violence"]
    _, alerts = review.sample_review(rows[:1], seed="test", random_size=1, per_reason=1, version=2)
    assert not alerts  # Already in the random sample
    with pytest.raises(ValueError):
        list(review.build_rows([dict(doc, language="en")], set(), "build"))


@pytest.mark.parametrize("limit", ["60-70cm", "３歳", "五人", "1.5 kg", "10％", "20"])
def test_numerical_limit_is_not_a_list(review, limit):
    text = f"対象は{limit}以下のものが多い。"
    assert review.suspicion(text, version=2) == "list"
    assert review.suspicion(text, version=3) is None
    assert review.suspicion("右図では" + text, version=3) == "list"
    assert review.suspicion(text + "以下のものを選ぶ。", version=3) == "list"
    assert review.suspicion(text + "。", version=3) == "repetition"


@pytest.mark.parametrize(
    "text",
    [
        "仕様は以下の表の通りである。",
        "会場は以下の図に示す。",
        "順番はつぎのように決まる。",
        "規定は次の順序で配置される。",
        "詳細は各項目を参照。",
    ],
)
def test_additional_list_prompts(review, text):
    assert review.suspicion(text, version=2) is None
    assert review.suspicion(text, version=3) == "list"
    assert review.suspicion("小学生以下の表彰者も多い。", version=3) is None


@pytest.mark.parametrize(
    "text,reason",
    [
        ("面積は次の式で表される。", "list"),
        ("違いを以下に記す。", "list"),
        ("別の項目も参照のこと。", "list"),
        ("⇒開場時刻は午後六時である。", "markup"),
        ("（３）公園にある小さな池。", "markup"),
        ("(2)南側の入口。", "markup"),
        ("（2025）年の出来事。", None),
        ("次の駅で降りる。", None),
        ("水温は十度以下に保たれる。", None),
    ],
)
def test_formula_and_enumeration_alerts(review, text, reason):
    previous = "nominal" if text.endswith("参照のこと。") else None
    assert review.suspicion(text, version=3) == previous
    assert review.suspicion(text, version=4) == reason
