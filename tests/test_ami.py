import gzip
import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from manabi_sentence_db import ami, snapshot
from manabi_sentence_db.build import build_corpus
from manabi_sentence_db.normalized import export_normalized
from manabi_sentence_db.serialization import DataError
from manabi_sentence_db.validation import load_source


@pytest.fixture
def release(tmp_path, monkeypatch):
    source = load_source(Path("sources/ami-meeting-ja.yaml"))
    turns = [
        {"no": 2, "ja_sentence": "会議は何時に始まりますか？", "en_sentence": "When is the meeting?"},
        {"no": 3, "ja_sentence": "午後三時に始まります。", "en_sentence": "It starts at three."},
        {"no": 4, "ja_sentence": "これは未選択の発話です。", "en_sentence": "Withheld."},
        {"no": 5, "ja_sentence": "議事録を送ってください。", "en_sentence": "Please send the minutes."},
    ]
    meeting = {"id": "M1", "original_language": "en", "conversation": turns}
    selection = {"revision": ami.REVISION, "turns": {"train": {"M1": [2, 3, 5]}, "test": {}}}
    monkeypatch.setattr(ami, "read_json", lambda path: selection)
    monkeypatch.setattr(ami, "SPLITS", {"train": (1, 4), "test": (1, 1)})
    monkeypatch.setattr(snapshot, "_download", lambda *a, **kw: pytest.fail("unexpected download"))

    def prepare():
        blobs = {
            "LICENSE.md": b"Synthetic CC BY 4.0",
            "README.md": b"Synthetic attribution",
            "train.json": json.dumps([meeting]).encode(),
            "test.json": json.dumps([dict(meeting, id="M2", conversation=turns[:1])]).encode(),
        }
        cache = tmp_path / "cache"
        cache.mkdir()
        for name, data in blobs.items():
            (cache / (name + ".gz")).write_bytes(gzip.compress(data))
        monkeypatch.setattr(ami, "FILES", {
            name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in blobs.items()
        })
        return snapshot.create_snapshot(source, tmp_path / "offline", "full", pinned_cache=cache)

    return source, meeting, selection, prepare


def test_gzip_cache_matches_fresh_pinned_acquisition(tmp_path, monkeypatch, release):
    source, _, _, prepare = release
    offline = snapshot.verify_snapshot(prepare())
    calls = []

    def download(staging, name, role, url, agent, *, expected_size, expected_sha256):
        calls.append(name)
        assert url == f"https://raw.githubusercontent.com/{ami.PROJECT}/{ami.REVISION}/{name}"
        assert (expected_size, expected_sha256) == ami.FILES[name]
        (staging / name).write_bytes(gzip.decompress((tmp_path / "cache" / (name + ".gz")).read_bytes()))

    monkeypatch.setattr(snapshot, "_download", download)
    fresh = snapshot.verify_snapshot(snapshot.create_snapshot(source, tmp_path / "fresh", "full"))
    assert sorted(calls) == sorted(ami.FILES)
    assert fresh["snapshot_id"] == offline["snapshot_id"]
    assert fresh["files"] == offline["files"] == list(ami.inventory())


@pytest.mark.parametrize("name", ["LICENSE.md", "README.md", "train.json"])
def test_bad_cache_never_falls_back_to_network_or_publishes(tmp_path, release, name):
    source, _, _, prepare = release
    prepare()
    cache = tmp_path / "cache"
    (cache / (name + ".gz")).write_bytes(gzip.compress(b"x" * ami.FILES[name][0]))
    with pytest.raises(DataError, match="hash or size mismatch"):
        snapshot.create_snapshot(source, tmp_path / "bad", "full", pinned_cache=cache)
    assert not (tmp_path / "bad").exists()


@pytest.mark.parametrize(("change", "message"), [
    (lambda m, s: m.update(original_language="ja"), "language direction"),
    (lambda m, s: m["conversation"][1].update(no=2), "strictly increasing"),
    (lambda m, s: m["conversation"][0].update(ja_sentence="お昼です。休みましょう。"), "one Japanese"),
    (lambda m, s: m["conversation"][0].update(en_sentence=" "), "one Japanese"),
    (lambda m, s: s.update(revision="other"), "revision"),
    (lambda m, s: s["turns"]["test"].update(unknown=[2]), "meeting is missing"),
    (lambda m, s: s["turns"]["test"].update(M2=[1]), "selection"),
    (lambda m, s: s["turns"]["train"].update(M1=[3, 2]), "selection"),
    (lambda m, s: s["turns"]["train"].update(M1=[2, 2]), "selection"),
])
def test_invalid_release_or_selection_fails_before_first_document(release, change, message):
    _, meeting, selection, prepare = release
    change(meeting, selection)
    path = prepare()
    with pytest.raises(DataError, match=message):
        next(ami.iter_documents(snapshot.verify_snapshot(path), path.parent))


def test_build_rechecks_license_and_file_pins(release):
    _, _, _, prepare = release
    path = prepare()
    manifest = snapshot.verify_snapshot(path)
    manifest["source"]["license"]["id"] = "CC0-1.0"
    with pytest.raises(DataError, match="CC BY"):
        next(ami.iter_documents(manifest, path.parent))
    manifest = snapshot.verify_snapshot(path)
    manifest["files"][0]["sha256"] = "0" * 64
    with pytest.raises(DataError, match="inventory"):
        next(ami.iter_documents(manifest, path.parent))


def test_normalized_export_preserves_turns_direction_credit_and_context_gaps(tmp_path, release):
    source, meeting, _, prepare = release
    build = tmp_path / "build"
    build_corpus([prepare()], build, record_format="jsonl", shard_compression="zstd")
    with zipfile.ZipFile(export_normalized(build, tmp_path / "normalized.zip")) as archive:
        def rows(name):
            return [json.loads(line) for line in archive.read(name + ".jsonl").splitlines()]

        work, = rows("works")
        occurrences = rows("occurrences")
        translations = rows("translations")
        texts = {row["id"]: row["text"] for row in rows("sentences")}

    assert work["native_id"] == "M1" and "split:train" in work["tags"]
    assert work["authorship"] == "human" and work["language_origin"] == "human_translation"
    assert ami.TRANSFORMATION in work["transformations"]
    assert work["url"] == f"{ami.HOMEPAGE}/blob/{ami.REVISION}/train.json"
    assert [o["ordinal"] for o in occurrences] == [1, 2, 4]
    assert [(o["previous_id"], o["next_id"]) for o in occurrences] == [
        (None, occurrences[1]["id"]), (occurrences[0]["id"], None), (None, None)]
    selected = [turn for turn in meeting["conversation"] if turn["no"] != 4]
    for turn, o, t in zip(selected, occurrences, translations, strict=True):
        assert o["native_id"] == str(turn["no"])
        assert o["source_range"] == {"unit": "utterance", "start": turn["no"] - 1, "end": turn["no"]}
        assert texts[o["sentence_id"]] == turn["ja_sentence"]
        assert o["review_state"] == "unreviewed" and o["generation"] == {"kind": "human"}
        assert {"translation:from-english", "english:original-source"} <= set(o["tags"])
        assert t["occurrence_id"] == o["id"] and t["text"] == turn["en_sentence"]
        assert t["language"] == "en" and t["alignment"] == "human"
        assert t["license"] == work["license"] == source["license"]
        assert t["attribution"] == work["attribution"] == source["attribution"]
