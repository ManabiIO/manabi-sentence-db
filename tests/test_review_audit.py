import hashlib
import importlib.util
from pathlib import Path

import pytest

from manabi_sentence_db.serialization import DataError

spec = importlib.util.spec_from_file_location(
    "review_audit", Path(__file__).resolve().parents[1] / "tools/review_audit.py"
)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def test_draw_and_compare():
    groups = {"a": ["甲", "乙", "丙"], "b": ["丁", "戊"]}
    accepted = [digest(t) for t in "甲乙丁"]
    texts, key = audit.sample(groups, accepted, 1, 1)
    assert len(texts) == 4 and set(texts) >= set("丙丁戊")
    reverse = {name: values[::-1] for name, values in reversed(groups.items())}
    assert audit.sample(reverse, accepted[::-1], 1, 1) == (texts, key)
    result = audit.compare(texts, key, [texts.index("丁"), texts.index("丙")])
    assert result["disagreements"] == sorted([texts.index("丁"), texts.index("戊")])
    assert result["counts"]["b"] == {
        "accepted": 1, "skipped": 1, "recheck_accepted": 1, "recheck_skipped": 1
    }
    with pytest.raises(DataError, match="entry"):
        audit.compare(texts[::-1], key, [])
    for held in [[-1], [4], [True], [0, 0]]:
        with pytest.raises(DataError, match="indices"):
            audit.compare(texts, key, held)


def test_bad_groups_and_decisions():
    with pytest.raises(DataError, match="distinct"):
        audit.sample({"a": ["雪"], "b": ["雪"]}, [])
    with pytest.raises(DataError, match="Unknown"):
        audit.sample({"a": ["雪"]}, [digest("雨")])
    with pytest.raises(DataError, match="Duplicate"):
        audit.sample({"a": ["雪"]}, [digest("雪")] * 2)
    with pytest.raises(DataError, match="positive"):
        audit.sample({"a": ["雪"]}, [], 0)
