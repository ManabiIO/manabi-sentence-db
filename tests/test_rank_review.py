import hashlib
import importlib
import json
import sys
from pathlib import Path

import pytest


@pytest.fixture
def ranking(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    return importlib.import_module("rank_review")


def row(text, field="text_sha256"):
    return {"text": text, field: hashlib.sha256(text.encode()).hexdigest(), "ordinal": 0}


TRAIN = [
    {"text": "駅から歩ける。", "selected": True},
    {"text": "この場合である。", "selected": False},
]


def test_preserves_both_formats_and_stable_order(ranking):
    good = row("駅から歩けます。")
    bad = row("その場合である。", "sha256")
    assert ranking.ranked(TRAIN, [bad, good]) == [good, bad]
    ties = [row("雪"), row("旅")]
    assert ranking.ranked(TRAIN, ties) == ranking.ranked(reversed(TRAIN), reversed(ties))
    assert len(ranking.features("雨雨雨雨")) == len(set(ranking.features("雨雨雨雨")))


@pytest.mark.parametrize("train", [[], TRAIN[:1], TRAIN * 2, TRAIN + [dict(text="朝", selected=1)]])
def test_invalid_training(ranking, train):
    with pytest.raises(ValueError):
        ranking.ranked(train, [])


@pytest.mark.parametrize(
    "queue",
    [
        [row("駅から歩ける。")],
        [row("春")] * 2,
        [dict(text="春")],
        [dict(row("春"), sha256="wrong")],
        [dict(row("春"), selected=False)],
        [row("")],
    ],
)
def test_rejects_leakage_and_bad_rows(ranking, queue):
    with pytest.raises(ValueError):
        ranking.ranked(TRAIN, queue)


def test_cli_writes_once(ranking, tmp_path, monkeypatch):
    root = tmp_path.resolve()
    train, pending, out = [root / name for name in ("train", "pending", "out")]
    train.write_text("\n".join(map(json.dumps, TRAIN)))
    pending.write_text(json.dumps(row("駅に近い。")))
    monkeypatch.setattr(sys, "argv", ["rank_review", str(train), str(pending), str(out)])
    ranking.main()
    assert json.loads(out.read_bytes()) == row("駅に近い。")
    with pytest.raises(FileExistsError):
        ranking.main()
