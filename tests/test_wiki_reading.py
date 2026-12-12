import hashlib
import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from manabi_sentence_db.serialization import DataError


@pytest.fixture
def reading(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    return importlib.import_module("wiki_reading")


def token(surface, pos1, pos2="", pos3=""):
    return SimpleNamespace(
        surface=surface, feature=SimpleNamespace(pos1=pos1, pos2=pos2, pos3=pos3)
    )


def tokens(text):
    return [
        token("流氷", "名詞"),
        token("は", "助詞", "係助詞"),
        token(text[3:-3], "名詞"),
        token("いる", "動詞"),
        token("。", "補助記号"),
    ]


TEXT = "流氷は、日本のオホーツク海沿岸の観光資源ともなっている。"


def test_title_priority_and_grammar(reading):
    assert reading.rank(TEXT, "流氷", tokens) == 4
    assert reading.rank(TEXT, "観光", tokens) == 2
    for index, value in [
        (1, token("は", "名詞")),
        (-2, token("海岸", "名詞")),
        (0, token("流氷", "名詞", "固有名詞", "人名")),
    ]:
        parsed = tokens(TEXT)
        parsed[index] = value
        assert reading.rank(TEXT, "流氷", lambda _: parsed) == 0


@pytest.mark.parametrize("prefix", ["その", "これは", "事故", "また、", "123", "しかし"])
def test_exclusions(reading, prefix):
    assert reading.rank(prefix + TEXT, "流氷", tokens) == 0


def test_only_first_eligible_occurrence(reading):
    digest = hashlib.sha256(TEXT.encode()).hexdigest()
    item = dict(id="s", text=TEXT, text_sha256=digest, ordinal=6, tags=[], content_flags=[])
    doc = dict(
        source_id="wikipedia-ja",
        language="ja",
        title="流氷",
        native_id="8",
        revision={"id": "33"},
        tags=[],
        sentences=[
            dict(item, content_flags=["violence"]),
            dict(item, tags=["style:specialist-vocabulary"]),
            item,
            dict(item, id="repeat", ordinal=9),
        ],
    )
    rows = list(reading.candidates([doc], set(), tokens))
    assert rows == [
        dict(
            tier=4,
            page_id="8",
            revision_id="33",
            ordinal=6,
            occurrence_id="s",
            text_sha256=digest,
            text=TEXT,
        )
    ]
    assert not list(reading.candidates([doc], {bytes.fromhex(digest)}, tokens))
    assert not list(reading.candidates([dict(doc, tags=["category:テレビ番組"])], set(), tokens))
    with pytest.raises(DataError):
        list(reading.candidates([dict(doc, language="en")], set(), tokens))
