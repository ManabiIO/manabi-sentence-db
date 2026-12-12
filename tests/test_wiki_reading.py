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


@pytest.mark.parametrize(
    "text",
    [
        "静的性質とは、静止壁を指する。",
        "一様分布からのわずかなずれが非線形性を示する。",
        "開口部から指状の仮足をの伸ばしている。",
        "小さな穴は外から空気を通する。",
        "複数の要素は新しい効果を生み出する。",
        "少女の顔は花とともに描かれいる。",
        "昔から幸運を招くと言われれている。",
        "原因は衝撃が伝達されたものよるものである。",
        "先頭の馬はほかの馬の走行を妨害しつつも。",
        "記事はまだ未整理のため、書きかけの項目です。",
    ],
)
def test_broken_endings_do_not_enter_reading_queue(reading, text):
    assert reading.BROKEN_END.search(text)
    assert reading.rank(text, "例", lambda _: pytest.fail("unexpected tokenization")) == 0


@pytest.mark.parametrize(
    "text",
    [
        "快速列車は隣の県まで直通する。",
        "博物館は古い道具を展示する。",
        "弦の構造は多くの楽器に共通する。",
        "果物は市場を通じて広く流通する。",
        "職人は伝統を守りつつも新しい技法を試している。",
    ],
)
def test_similar_valid_forms_remain_eligible(reading, text):
    assert reading.rank(text, "例", tokens) > 0


def test_references_to_missing_material(reading):
    for text in [
        "体育分野では、次の者が対象となる。",
        "試験不安は、次の要素からなる。",
        "調査結果は次の表にまとめた。",
        "ケーキは次の順序で包まれる。",
        "上に挙げた料理は、独特のアルゼンチンのニュアンスを発展させた。",
        "次の等式が成り立つことを確認できる。",
        "もう一つの重要な相違点は、次の問いに関わる。",
        "本記事では両方を併記している。",
        "一般的な事例については後ほど説明する。",
    ]:
        assert reading.rank(text, "例", tokens) == 0
    assert not reading.CONTEXT.search("次の表現方法を探している。")


def test_japan_is_not_a_context_reference(reading):
    for text in ["日本人は昔から温泉を活用してきた。", "日本文化には独自の特徴がある。"]:
        assert reading.rank(text, "例", tokens) > 0
    for text in ["本人は取材に応じなかった。", "本文には挿絵が添えられている。"]:
        assert reading.CONTEXT.search(text)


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


def test_doubled_okurigana_in_food_examples(reading):
    assert reading.rank("ソーセージは手掴かみでソースを付けて食べる。", "例", tokens) == 0
    for form in ("手掴み", "手づかみ"):
        assert reading.rank(f"ソーセージは{form}でソースを付けて食べる。", "例", tokens) > 0
