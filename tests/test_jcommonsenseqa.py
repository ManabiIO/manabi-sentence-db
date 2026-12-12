import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from manabi_sentence_db import cli, snapshot
from manabi_sentence_db import jcommonsenseqa as qa
from manabi_sentence_db.build import build_corpus
from manabi_sentence_db.normalized import export_normalized
from manabi_sentence_db.serialization import DataError


@pytest.fixture
def release(tmp_path, monkeypatch, capsys):
    rows = [
        {"q_id": i, "question": text, "choice0": "非公開の選択肢", "label": 0}
        for i, text in enumerate([
            "明日は何時に集合しますか？", "未選択の質問は何ですか？", "駅まで歩いて何分かかりますか？",
        ])
    ]
    selection = {"revision": qa.REVISION, "train_q_ids": [0, 2]}
    monkeypatch.setattr(qa, "read_json", lambda path: selection)
    monkeypatch.setattr(qa, "ROW_COUNT", len(rows))
    monkeypatch.setattr(snapshot, "_download", lambda *a, **kw: pytest.fail("unexpected download"))

    def prepare(*, corrupt=False):
        cache = tmp_path / "cache"
        cache.mkdir()
        blobs = {
            "LICENSE": b"Synthetic license", "README.md": b"Synthetic credit",
            qa.TRAIN: b"".join((json.dumps(row) + "\n").encode() for row in rows),
        }
        monkeypatch.setattr(qa, "FILES", {
            name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in blobs.items()
        })
        for name, data in blobs.items():
            path = "jcommonsenseqa-v1.3-train-v1.3.json" if name == qa.TRAIN else name
            (cache / path).write_bytes(b"x" * len(data) if corrupt and name == qa.TRAIN else data)
        output = tmp_path / "snapshot"
        status = cli.main(["snapshot", "--source", "jcommonsenseqa-ja", "--mode", "full",
                           "--pinned-cache", str(cache), "--output", str(output)])
        captured = capsys.readouterr()
        if corrupt:
            assert status == 2 and "hash or size mismatch" in captured.err
            assert not output.exists()
            return
        assert status == 0, captured.err
        return Path(captured.out.strip())

    return rows, selection, prepare


def test_offline_cache_tamper_fails_closed(release):
    _, _, prepare = release
    prepare(corrupt=True)


@pytest.mark.parametrize(("change", "error"), [
    (lambda rows, s: s.update(train_q_ids=[0, 3]), "selection"),
    (lambda rows, s: s.update(train_q_ids=[0, 0]), "selection"),
    (lambda rows, s: s.update(revision="other"), "selection"),
    (lambda rows, s: rows[1].update(q_id=2), "question ID"),
    (lambda rows, s: rows.pop(), "row count"),
    (lambda rows, s: rows[2].update(question="末尾が欠けた質問"), "Incomplete"),
])
def test_invalid_inputs_fail_before_first_question(release, change, error):
    rows, selection, prepare = release
    change(rows, selection)
    path = prepare()
    with pytest.raises(DataError, match=error):
        next(qa.iter_documents(snapshot.verify_snapshot(path), path.parent))


def test_question_only_normalized_export(tmp_path, release):
    questions, selection, prepare = release
    path = prepare()
    source = snapshot.verify_snapshot(path)["source"]
    build = tmp_path / "build"
    build_corpus([path], build, record_format="jsonl", shard_compression="zstd")
    with zipfile.ZipFile(export_normalized(build, tmp_path / "questions.zip")) as archive:
        def rows(name):
            return [json.loads(line) for line in archive.read(name + ".jsonl").splitlines()]

        works = {w["id"]: w for w in rows("works")}
        texts = {s["id"]: s["text"] for s in rows("sentences")}
        occurrences = rows("occurrences")
        assert not rows("translations")
        for name in archive.namelist():
            data = archive.read(name)
            assert b'"choice0"' not in data and b'"label"' not in data
            assert "非公開の選択肢".encode() not in data

    assert len(works) == len(texts) == len(occurrences) == 2
    assert sorted(int(o["native_id"]) for o in occurrences) == selection["train_q_ids"]
    for item in occurrences:
        q_id = int(item["native_id"])
        work = works[item["work_id"]]
        assert work["native_id"] == f"train:{q_id}" and "split:train" in work["tags"]
        assert work["url"] == f"{qa.HOMEPAGE}/blob/{qa.REVISION}/{qa.TRAIN}#L{q_id + 1}"
        assert work["content_type"] == "question" and qa.TRANSFORMATION in work["transformations"]
        assert work["authorship"] == "human" and work["language_origin"] == "original_japanese"
        assert work["license"] == source["license"] and work["license"]["id"] == "CC-BY-SA-4.0"
        assert work["attribution"] == source["attribution"]
        assert texts[item["sentence_id"]] == questions[q_id]["question"]
        assert item["previous_id"] is item["next_id"] is None
