import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    return importlib.import_module("wiki_footnotes")


def test_only_footnote_markers_change(audit):
    text = "他の文章がある。山には雪が積もる{{sfn|田中|1999|p=15}}、春まで残る{{R|abc}}。"
    assert audit.recover(text) == [
        (1, "山には雪が積もる\ufffc、春まで残る\ufffc。", "山には雪が積もる、春まで残る。")
    ]


@pytest.mark.parametrize("note", [
    "{{R|x|page=15}}", "{{r|a|b}}", "{{Sfn|a|p=1|p=2}}", "{{sfn|{{y}}}}",
    "{{Sfn|a|text=foo}}", "{{sfn|x|pp=3|p=2}}", "{{SFN|a}}", "{{sfn|}}", "{{要出典|date=2026}}",
])
def test_uncertain_template_is_an_omission(audit, note):
    assert not audit.recover("冬には山に雪が積もる" + note + "。")


@pytest.mark.parametrize("text", [
    "冬には山に{{R|a}}雪が積もる。", "冬には{{unknown}}雪が積もる{{r|x}}。",
    "「冬には山に雪が積もる{{r|x}}。」", "*冬には山に雪が積もる{{r|x}}。",
    "{{削除依頼}}冬には山に雪が積もる{{r|x}}。",
    "==脚注==\n冬には山に雪が積もる{{r|x}}。",
    "冬には山に雪が積もる{{r|x}}\n。",
])
def test_preserve_exclusions(audit, text):
    assert not audit.recover(text)


def test_audit_retains_source_and_rejects_other_wikis(audit):
    page = dict(title="雪 (冬)", native_id="9", revision_id="15", timestamp="2026-12-01T00:00:00Z",
                text="冬には山に雪が積もる{{r|note}}。")
    source = dict(id="wikipedia-ja", title="Japanese Wikipedia", language="ja",
                  license={"id": "CC-BY-SA-4.0"})
    manifest = dict(source=source, snapshot_id="demo")
    row, = audit.proposals(page, manifest)
    assert row["ordinal"] == 0 and row["review_state"] == "unreviewed"
    assert row["revision"]["url"].endswith("oldid=15")
    assert row["revision"]["history_url"] == row["attribution"]["url"]
    assert row["license"] == source["license"]
    assert row["text"] == row["original"].replace("\ufffc", "")
    with pytest.raises(ValueError):
        list(audit.proposals(page, dict(manifest, source=dict(source, id="wikibooks-ja"))))


def test_review_deduplication_and_disjoint_alerts(audit):
    import hashlib
    import io

    review = importlib.import_module("wiki_footnote_review")
    source = dict(id="wikipedia-ja", title="Japanese Wikipedia", language="ja",
                  license={"id": "CC-BY-SA-4.0"})
    rows = []
    for i in range(6):
        page = dict(title="雪", native_id=str(i), revision_id="15", timestamp="2026-12-01T00:00:00Z",
                    text=f"この地域では冬の積雪は{i}メートルになる{{{{r|x}}}}。")
        rows.extend(audit.proposals(page, dict(source=source, snapshot_id="demo")))
    assert len(rows) == 6
    union = bytes.fromhex(rows[0]["text_sha256"])
    expected = hashlib.sha256(union).hexdigest()
    result = review.sample(rows + rows, io.BytesIO(union), expected, 2, b"x", [rows[1]["text_sha256"]])
    assert result["available"] == 4
    assert len(result["random"]) == len(result["alerts"]) == 2
    assert {r["text"] for r in result["random"] + result["alerts"]} == {r["text"] for r in rows[2:]}
    with pytest.raises(ValueError, match="Wrong research union"):
        review.sample(rows, io.BytesIO(b""), expected, 2, b"x")
    with pytest.raises(ValueError, match="Invalid proposal"):
        review.sample([dict(rows[0], original="雪。")], io.BytesIO(union), expected, 2, b"x")
