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


def test_ordinary_copy_has_priority_and_foreign_markup_stays_unresolved(audit):
    assert audit.recover("鳥が空を飛ぶ{{r|a}}。鳥が空を飛ぶ。") == []
    assert audit.recover("鳥が空を飛ぶ{{r|a}}、南へ向かう{{unknown}}。") == []
    assert audit.recover("鳥が空を飛ぶ{{r|a}}、南へ向かう{{r|b}}。") == [
        (0, "鳥が空を飛ぶ\ufffc、南へ向かう\ufffc。", "鳥が空を飛ぶ、南へ向かう。")
    ]


def test_footnotes_require_snapshot_bound_pins_and_keep_gaps(tmp_path, monkeypatch):
    import json
    import zipfile

    from manabi_sentence_db import demo
    from manabi_sentence_db.build import build_corpus, iter_records, verify_build
    from manabi_sentence_db.normalized import export_normalized
    from manabi_sentence_db.serialization import (
        DataError,
        digest_json,
        load_yaml,
        read_json,
        write_json,
    )
    from manabi_sentence_db.snapshot import snapshot_identity
    from manabi_sentence_db.validation import text_sha256
    from manabi_sentence_db.wikipedia_footnotes import TRANSFORMATION

    monkeypatch.setattr(demo, "XML", demo.XML.replace(
        "今日は公園まで歩きました。",
        "鳥が空を飛ぶ{{r|a}}。今日は公園まで歩きました。"
        "駅まで歩いた{{Sfn|田中|2020}}。鳥が空を飛ぶ{{r|b}}。",
    ))
    snapshot = demo.create_demo_snapshot(tmp_path / "source")
    m = read_json(snapshot)
    m["source"] = load_yaml(Path(__file__).resolve().parents[1] / "sources/wikipedia-ja.yaml")
    m["source_id"] = m["source"]["id"]
    m["source_config_sha256"] = digest_json(m["source"])
    m["snapshot_id"] = snapshot_identity(m)
    write_json(snapshot, m)
    base = dict(source_id=m["source_id"], snapshot_id=m["snapshot_id"], page_ids=["1"])
    path = tmp_path / "selection.json"
    write_json(path, dict(base, schema_version=1))
    before = tmp_path / "v1"
    build_corpus([snapshot], before, document_selection=path)
    original, = iter_records(before, verify_build(before))
    assert [r["ordinal"] for r in original["sentences"]] == [1, 4]
    pins = {"1": dict(revision_id="11", sentences=[
        [0, text_sha256("鳥が空を飛ぶ。")], [3, text_sha256("鳥が空を飛ぶ。")],
    ])}
    for i, options in enumerate([
        dict(schema_version=2), dict(schema_version=3, extraction="unknown"),
        dict(schema_version=3), dict(schema_version=2, extraction=TRANSFORMATION),
    ]):
        write_json(path, dict(base, examples=pins, **options))
        with pytest.raises(DataError):
            build_corpus([snapshot], tmp_path / f"invalid{i}", document_selection=path)
    write_json(path, dict(base, schema_version=3, extraction=TRANSFORMATION, examples=pins))
    out = tmp_path / "recovered"
    build_corpus([snapshot], out, document_selection=path, record_format="jsonl",
                 shard_compression="zstd")
    catalog = verify_build(out)
    record, = iter_records(out, catalog)
    assert TRANSFORMATION in record["transformations"]
    assert TRANSFORMATION not in original["transformations"]
    assert record["attribution"] == original["attribution"]
    assert record["tags"] == original["tags"]
    assert record["revision"] == original["revision"]
    assert [r["ordinal"] for r in record["sentences"]] == [0, 3]
    assert len({r["id"] for r in record["sentences"]}) == 2
    with zipfile.ZipFile(export_normalized(out, tmp_path / "out.zip")) as z:
        rows = list(map(json.loads, z.open("occurrences.jsonl")))
        assert len(rows) == 2
        assert all(not r["previous_id"] and not r["next_id"] for r in rows)
        assert all(r["review_state"] == "unreviewed" for r in rows)
