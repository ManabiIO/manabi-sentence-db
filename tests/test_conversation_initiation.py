import gzip
import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from manabi_sentence_db import conversation_initiation as ci
from manabi_sentence_db import snapshot
from manabi_sentence_db.build import build_corpus
from manabi_sentence_db.normalized import export_normalized
from manabi_sentence_db.serialization import DataError, read_json
from manabi_sentence_db.validation import load_source


@pytest.fixture
def release(tmp_path, monkeypatch):
    source = load_source(Path("sources/yahoo-conversation-ja.yaml"))
    selection = {"revision": ci.REVISION, "lines": [1, 2]}
    rows = ["見出し一\t朝ご飯はもう食べましたか。", "見出し二\t雨の日は図書館で本を読みます。",
            "見出し三\t選ばれなかった文章です。"]
    monkeypatch.setattr(ci, "ROW_COUNT", len(rows))
    monkeypatch.setattr(ci, "read_json", lambda _: selection)
    monkeypatch.setattr(snapshot, "_download", lambda *a, **kw: pytest.fail("unexpected download"))

    def prepare():
        cache = tmp_path / "cache"
        cache.mkdir()
        data = {"README.md": b"synthetic credit", ci.TRAIN: "\n".join(rows).encode()}
        (cache / "README.md").write_bytes(data["README.md"])
        (cache / (ci.TRAIN + ".gz")).write_bytes(gzip.compress(data[ci.TRAIN]))
        monkeypatch.setattr(ci, "FILES", {
            k: (len(v), hashlib.sha256(v).hexdigest()) for k, v in data.items()
        })
        return snapshot.create_snapshot(source, tmp_path / "offline", "full", pinned_cache=cache)

    return source, selection, rows, prepare


def test_conversation_only_works_with_no_neighbor_links(tmp_path, release):
    source, _, rows, prepare = release
    build = tmp_path / "build"
    catalog = read_json(build_corpus([prepare()], build, record_format="jsonl", shard_compression="zstd"))
    assert catalog["statistics"]["conversation_rows_seen"] == 3
    assert catalog["statistics"]["conversation_rows_unselected"] == 1
    with zipfile.ZipFile(export_normalized(build, tmp_path / "out.zip")) as archive:
        def table(name):
            return [json.loads(line) for line in archive.read(name + ".jsonl").splitlines()]

        works = table("works")
        occurrences = table("occurrences")
        texts = {r["id"]: r["text"] for r in table("sentences")}
        assert len(works) == len(occurrences) == len(texts) == 2
        assert not table("translations")
        for name in archive.namelist():
            assert "見出し".encode() not in archive.read(name)
            assert "選ばれなかった".encode() not in archive.read(name)
    for n, (w, o) in enumerate(zip(works, occurrences, strict=True), 1):
        assert w["url"].endswith(f"/{ci.TRAIN}#L{n}") and w["native_id"] == f"train:{n}"
        assert w["revision"]["id"] == ci.REVISION
        assert w["attribution"] == source["attribution"] and w["license"] == source["license"]
        assert w["language_origin"] == "original_japanese" and "news-prompted" in w["tags"]
        assert ci.TRANSFORMATION in w["transformations"]
        assert texts[o["sentence_id"]] == rows[n - 1].split("\t")[1]
        assert o["work_id"] == w["id"] and o["native_id"] == "field:2"
        assert o["previous_id"] is o["next_id"] is None
        assert o["review_state"] == "unreviewed" and o["generation"] == {"kind": "human"}


@pytest.mark.parametrize("change", [
    lambda s, r: s.update(revision="wrong"),
    lambda s, r: s.update(lines=[0]),
    lambda s, r: s.update(lines=[True]),
    lambda s, r: s.update(lines=[1, 1]),
    lambda s, r: s.update(lines=[2, 1]),
    lambda s, r: s.update(lines=[4]),
    lambda s, r: r.pop(),
    lambda s, r: r.__setitem__(1, "見出しだけ"),
    lambda s, r: r.__setitem__(1, "見出し\t見出し\t余分な欄"),
    lambda s, r: r.__setitem__(1, "見出し\t答えは何でしょうか?。"),
    lambda s, r: r.__setitem__(1, "見出し\t一つ目です。二つ目です。"),
    lambda s, r: r.__setitem__(1, r[0]),
])
def test_fail_before_emitting_bad_fields_or_pins(release, change):
    _, selection, rows, prepare = release
    change(selection, rows)
    path = prepare()
    with pytest.raises(DataError):
        next(ci.iter_documents(snapshot.verify_snapshot(path), path.parent))


def test_check_credit_and_release_pins(release):
    _, _, _, prepare = release
    path = prepare()
    manifest = snapshot.verify_snapshot(path)
    assert manifest["files"] == list(ci.inventory())
    manifest["source"]["license"]["id"] = "CC0-1.0"
    with pytest.raises(DataError, match="credit"):
        next(ci.iter_documents(manifest, path.parent))
    manifest = snapshot.verify_snapshot(path)
    manifest["files"].pop()
    with pytest.raises(DataError, match="inventory"):
        next(ci.iter_documents(manifest, path.parent))
    (path.parent / "README.md").write_bytes(b"altered")
    with pytest.raises(DataError, match="hash or size"):
        next(ci.iter_documents(read_json(path), path.parent))
