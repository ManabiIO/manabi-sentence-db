import gzip
import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest

from manabi_sentence_db import snapshot
from manabi_sentence_db import visual_genome as vg
from manabi_sentence_db.build import build_corpus
from manabi_sentence_db.normalized import export_normalized
from manabi_sentence_db.serialization import DataError, read_json
from manabi_sentence_db.validation import load_source


@pytest.fixture
def release(tmp_path, monkeypatch):
    source = load_source(Path("sources/yahoo-visual-genome-ja.yaml"))
    selection = {"revision": vg.REVISION, "qa_ids": [vg.FIRST_ID, vg.FIRST_ID + 1]}
    questions = ["次の電車は何時に出ますか？", "何時まで営業していますか？", "未選択"]
    rows = [{"image_id": 999, "qa_id": vg.FIRST_ID + n, "question": q,
             "answer": "非公開の答え", "q_objects": ["未収録の物体"]} for n, q in enumerate(questions)]
    monkeypatch.setattr(vg, "GROUP_COUNT", 1)
    monkeypatch.setattr(vg, "GROUP_SIZE", len(rows))
    monkeypatch.setattr(vg, "read_json", lambda _: selection)
    monkeypatch.setattr(snapshot, "_download", lambda *a, **kw: pytest.fail("unexpected download"))

    def prepare(*, extra=False, suffix=b""):
        cache = tmp_path / "cache"
        cache.mkdir()
        member = json.dumps([{"id": 999, "qas": rows}], ensure_ascii=False).encode() + suffix
        monkeypatch.setattr(vg, "MEMBER_SIZE", len(member))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(vg.MEMBER, member)
            if extra:
                archive.writestr("extra.jpg", b"unexpected member")
        data = {"README.md": b"synthetic credit", vg.ARCHIVE: buf.getvalue()}
        for name, content in data.items():
            (cache / (name + ".gz")).write_bytes(gzip.compress(content))
        monkeypatch.setattr(vg, "FILES", {
            k: (len(v), hashlib.sha256(v).hexdigest()) for k, v in data.items()
        })
        return snapshot.create_snapshot(source, tmp_path / "offline", "full", pinned_cache=cache)

    return source, selection, rows, prepare


def test_independent_questions_from_same_group(tmp_path, release):
    source, _, rows, prepare = release
    build = tmp_path / "build"
    catalog = read_json(build_corpus([prepare()], build, record_format="jsonl", shard_compression="zstd"))
    assert catalog["statistics"]["visual_genome_questions_seen"] == 3
    assert catalog["statistics"]["visual_genome_questions_unselected"] == 1
    with zipfile.ZipFile(export_normalized(build, tmp_path / "out.zip")) as archive:
        def table(name):
            return [json.loads(line) for line in archive.read(name + ".jsonl").splitlines()]

        works = table("works")
        occurrences = table("occurrences")
        texts = {r["id"]: r["text"] for r in table("sentences")}
        assert len(works) == len(occurrences) == len(texts) == 2
        assert not table("translations")
        for name in archive.namelist():
            data = archive.read(name)
            for omitted in ("未選択", "非公開の答え", "未収録の物体", "image_id"):
                assert omitted.encode() not in data
    for row, w, o in zip(rows[:2], works, occurrences, strict=True):
        assert w["native_id"] == f"qa:{row['qa_id']}"
        assert w["revision"]["id"] == vg.REVISION and w["url"].endswith("/" + vg.ARCHIVE)
        assert w["attribution"] == source["attribution"] and w["license"] == source["license"]
        assert w["language_origin"] == "original_japanese" and "image-prompted" in w["tags"]
        assert w["source_text_hash"] == hashlib.sha256(row["question"].encode()).hexdigest()
        assert vg.TRANSFORMATION in w["transformations"]
        assert texts[o["sentence_id"]] == row["question"]
        assert o["work_id"] == w["id"] and o["native_id"] == "question"
        assert o["previous_id"] is o["next_id"] is None
        assert o["review_state"] == "unreviewed" and o["generation"] == {"kind": "human"}


@pytest.mark.parametrize("change", [
    lambda s, r: s.update(revision="wrong"),
    lambda s, r: s.update(qa_ids=[]),
    lambda s, r: s.update(qa_ids=[True]),
    lambda s, r: s.update(qa_ids=[vg.FIRST_ID - 1]),
    lambda s, r: s.update(qa_ids=[vg.FIRST_ID + 3]),
    lambda s, r: s["qa_ids"].append(vg.FIRST_ID + 1),
    lambda s, r: s["qa_ids"].reverse(),
    lambda s, r: r.pop(),
    lambda s, r: r[-1].update(qa_id=vg.FIRST_ID),
    lambda s, r: r[-1].update(image_id=42),
    lambda s, r: r[1].update(question=None),
    lambda s, r: r[1].update(question="今日の予定は何ですか?"),
    lambda s, r: r[1].update(question="何時ですか？どこですか？"),
    lambda s, r: r[1].update(question=r[0]["question"]),
])
def test_bad_pins_or_rows_fail_before_yield(release, change):
    _, selection, rows, prepare = release
    change(selection, rows)
    path = prepare()
    with pytest.raises(DataError):
        next(vg.iter_documents(snapshot.verify_snapshot(path), path.parent))


@pytest.mark.parametrize("options", [{"extra": True}, {"suffix": b"[]"}])
def test_reject_extra_data(release, options):
    _, _, _, prepare = release
    path = prepare(**options)
    with pytest.raises(DataError):
        next(vg.iter_documents(snapshot.verify_snapshot(path), path.parent))


@pytest.mark.parametrize("name", ["README.md", vg.ARCHIVE])
def test_credit_inventory_and_cache_tampering(release, name):
    _, _, _, prepare = release
    path = prepare()
    manifest = snapshot.verify_snapshot(path)
    assert manifest["files"] == list(vg.inventory())
    manifest["source"]["license"]["id"] = "CC0-1.0"
    with pytest.raises(DataError, match="credit"):
        next(vg.iter_documents(manifest, path.parent))
    manifest = snapshot.verify_snapshot(path)
    manifest["files"].pop()
    with pytest.raises(DataError, match="inventory"):
        next(vg.iter_documents(manifest, path.parent))
    (path.parent / name).write_bytes(b"altered")
    with pytest.raises(DataError, match="hash or size"):
        next(vg.iter_documents(read_json(path), path.parent))
