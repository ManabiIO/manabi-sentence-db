import importlib
from pathlib import Path

import pytest


@pytest.fixture
def overlaps(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    return importlib.import_module("wiki_overlap").overlaps


def test_match_indices_and_threshold(overlaps):
    prior = ["花が咲く。", "犬が走る。"]
    new = ["花が、咲く。", "山の道", "山の中"]
    assert list(overlaps(prior, new, 0.5)) == [
        dict(candidate=0, against="prior", index=0, dice=1.0),
        dict(candidate=2, against="candidate", index=1, dice=0.5),
    ]
    assert len(list(overlaps(prior, new))) == 1
    assert not list(overlaps(prior + prior, []))


def test_repeated_grams_are_sets(overlaps):
    assert list(overlaps(["ああああ"], ["ああ"]))[0]["dice"] == 1


@pytest.mark.parametrize(
    "prior,new,threshold",
    [([], ["雨。"], 1), ([], [1], 1), ("花", [], 1), ([], [], 0), ([], [], 1.1)],
)
def test_bad_inputs(overlaps, prior, new, threshold):
    with pytest.raises(ValueError):
        list(overlaps(prior, new, threshold))
