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
