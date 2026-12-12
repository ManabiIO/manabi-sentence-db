import json
import zipfile

import pytest

from manabi_sentence_db import demo, wikimedia
from manabi_sentence_db.build import build_corpus, iter_records, verify_build
from manabi_sentence_db.document_selection import EXAMPLE_TRANSFORMATION, validate_selection
from manabi_sentence_db.normalized import export_normalized
from manabi_sentence_db.serialization import DataError, read_json, write_json
from manabi_sentence_db.validation import text_sha256


@pytest.fixture
def example(tmp_path, monkeypatch):
    repeated = "今日は公園まで歩きました。"
    other = "帰りに本屋に寄りました。"
    monkeypatch.setattr(demo, "XML", demo.XML.replace(
        repeated, repeated + other + repeated + "帰り道は雨でした。" + other
    ))
    snapshot = demo.create_demo_snapshot(tmp_path / "snapshot")
    manifest = read_json(snapshot)
    selection = {
        "schema_version": 2, "source_id": manifest["source_id"],
        "snapshot_id": manifest["snapshot_id"], "page_ids": ["1"],
        "examples": {"1": {"revision_id": "11", "sentences": [
            [2, text_sha256(repeated)], [4, text_sha256(other)],
        ]}},
    }
    return snapshot, manifest, selection


def test_exact_examples_keep_occurrence_identity_and_context(tmp_path, example):
    snapshot, _, selection = example
    path = tmp_path / "selection.json"
    write_json(path, selection)
    full = tmp_path / "full"
    build_corpus([snapshot], full)
    original = next(iter_records(full, verify_build(full)))
    build = tmp_path / "selected"
    build_corpus([snapshot], build, document_selection=path, record_format="jsonl",
                 shard_compression="zstd")
    catalog = verify_build(build)
    doc, = iter_records(build, catalog)
    assert catalog["scope"] == "sample" and catalog["statistics"]["sentences"] == 2
    assert catalog["statistics"]["wikimedia_sentences_unselected"] == 4
    assert doc["sentences"] == [original["sentences"][2], original["sentences"][4]]
    assert doc["sentences"][0]["id"] != original["sentences"][0]["id"]
    assert EXAMPLE_TRANSFORMATION in doc["transformations"]
    assert doc["revision"] == original["revision"] and doc["attribution"] == original["attribution"]
    with zipfile.ZipFile(export_normalized(build, tmp_path / "selected.zip")) as archive:
        rows = [json.loads(line) for line in archive.read("occurrences.jsonl").splitlines()]
        assert [o["ordinal"] for o in rows] == [2, 4]
        assert all(o["previous_id"] is o["next_id"] is None for o in rows)
    catalog["options"]["document_selection"]["examples"]["1"]["sentences"].pop()
    with pytest.raises(DataError, match="mismatch"):
        list(iter_records(build, catalog))


@pytest.mark.parametrize("mutate", [
    lambda s: s.pop("examples"),
    lambda s: s.update(schema_version=1),
    lambda s: s.update(examples={}),
    lambda s: s["examples"]["1"].update(revision_id=True),
    lambda s: s["examples"]["1"].update(sentences=[]),
    lambda s: s["examples"]["1"]["sentences"].reverse(),
    lambda s: s["examples"]["1"]["sentences"][1].__setitem__(0, 2),
    lambda s: s["examples"]["1"]["sentences"][0].__setitem__(0, False),
    lambda s: s["examples"]["1"]["sentences"][0].__setitem__(1, "non-hex"),
])
def test_malformed_example_selection(example, mutate):
    _, manifest, selection = example
    mutate(selection)
    with pytest.raises(DataError):
        validate_selection(selection, [manifest])


@pytest.mark.parametrize("fault", ["revision", "ordinal", "text", "empty"])
def test_drift_or_empty_page_does_not_publish(tmp_path, monkeypatch, example, fault):
    snapshot, _, selection = example
    page = selection["examples"]["1"]
    if fault == "revision":
        page["revision_id"] = "12"
    elif fault == "ordinal":
        page["sentences"][1][0] = 20
    elif fault == "text":
        page["sentences"][0][1] = "0" * 64
    else:
        monkeypatch.setattr(wikimedia, "_extract_prose_items", lambda *args: ([], []))
    path = tmp_path / "selection.json"
    write_json(path, selection)
    with pytest.raises(DataError, match="mismatch|exact examples"):
        build_corpus([snapshot], tmp_path / "build", document_selection=path)
    assert not (tmp_path / "build").exists()
