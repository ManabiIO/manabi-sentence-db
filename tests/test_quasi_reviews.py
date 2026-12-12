import gzip
import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from manabi_sentence_db import quasi_reviews as reviews
from manabi_sentence_db import snapshot
from manabi_sentence_db.build import build_corpus
from manabi_sentence_db.normalized import export_normalized
from manabi_sentence_db.serialization import DataError
from manabi_sentence_db.validation import load_source


@pytest.fixture
def release(tmp_path, monkeypatch):
    source = load_source(Path("sources/quasi-reviews-ja.yaml"))
    doc = "quasi_japanese_reviwes.spot.00007"
    row = {"docid": {"id": doc}, "purpose": "dev", "utterances": [
        {"name": "user", "text": text} for text in (
            "朝から雨が降っていました。", "バス停で友達と会いました。",
            "小さな美術館に入りました。", "●●で休みました。", "帰り道で虹を見つけました。",
        )
    ]}
    selection = {"revision": reviews.REVISION, "units": {doc: [1, 2, 4]}}
    monkeypatch.setattr(reviews, "read_json", lambda _: selection)
    monkeypatch.setattr(snapshot, "_download", lambda *a, **kw: pytest.fail("unexpected download"))

    def prepare():
        first = dict(row, docid={"id": "quasi_japanese_reviwes.spot.00000"})
        blobs = {
            "LICENSE.txt": b"Synthetic license", "README.md": b"Credits",
            "data/vanilla/spot/quasi_spot.VanillaUtterance.jsonl":
                (json.dumps(first) + "\n" + json.dumps(row) + "\n").encode(),
        }
        cache = tmp_path / "cache"
        cache.mkdir()
        for remote, data in blobs.items():
            path = cache / Path(remote).name
            if remote.endswith("jsonl"):
                path.with_suffix(".jsonl.gz").write_bytes(gzip.compress(data))
            else:
                path.write_bytes(data)
        monkeypatch.setattr(reviews, "FILES", {
            name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in blobs.items()
        })
        return snapshot.create_snapshot(source, tmp_path / "offline", "full", pinned_cache=cache)

    return source, row, selection, prepare


def test_pinned_review_cache_and_nested_acquisition_match(tmp_path, monkeypatch, release):
    source, _, _, prepare = release
    path = prepare()
    manifest = snapshot.verify_snapshot(path)

    def download(staging, name, role, url, agent, *, expected_size, expected_sha256):
        remote = url.removeprefix(f"https://raw.githubusercontent.com/{reviews.PROJECT}/{reviews.REVISION}/")
        assert (expected_size, expected_sha256) == reviews.FILES[remote]
        assert Path(remote).name == name
        (staging / name).write_bytes((path.parent / name).read_bytes())

    monkeypatch.setattr(snapshot, "_download", download)
    fresh = snapshot.verify_snapshot(snapshot.create_snapshot(source, tmp_path / "fresh", "full"))
    assert manifest["snapshot_id"] == fresh["snapshot_id"]
    assert manifest["files"] == list(reviews.inventory())


@pytest.mark.parametrize(("change", "error"), [
    (lambda r, s: r["utterances"][2].update(text="道に迷いました。雨が降りました。"), "one complete"),
    (lambda r, s: r["utterances"][2].update(text="町の●●で道に迷いました。"), "unmasked"),
    (lambda r, s: r.update(purpose="unknown"), "split"),
    (lambda r, s: r["docid"].update(id="quasi_japanese_reviwes.hotel.00007"), "category"),
    (lambda r, s: s.update(revision="wrong"), "revision"),
    (lambda r, s: s["units"].update(unknown=[0]), "absent"),
    (lambda r, s: s["units"].update({r["docid"]["id"]: [2, 1]}), "unordered"),
    (lambda r, s: s["units"].update({r["docid"]["id"]: [1, 1]}), "duplicate"),
    (lambda r, s: s["units"].update({r["docid"]["id"]: [True]}), "Invalid"),
    (lambda r, s: s["units"].update({r["docid"]["id"]: [5]}), "Invalid"),
])
def test_review_selection_fails_closed(release, change, error):
    _, row, selection, prepare = release
    change(row, selection)
    path = prepare()
    with pytest.raises(DataError, match=error):
        next(reviews.iter_documents(snapshot.verify_snapshot(path), path.parent))


def test_recheck_review_pins_credit_and_cache(tmp_path, release):
    source, _, _, prepare = release
    path = prepare()
    manifest = snapshot.verify_snapshot(path)
    manifest["source"]["attribution"]["text"] = "Anonymous"
    with pytest.raises(DataError, match="credit"):
        next(reviews.iter_documents(manifest, path.parent))
    manifest = snapshot.verify_snapshot(path)
    manifest["files"][-1]["sha256"] = "0" * 64
    with pytest.raises(DataError, match="inventory"):
        next(reviews.iter_documents(manifest, path.parent))
    (tmp_path / "cache" / "LICENSE.txt").write_bytes(b"changed")
    with pytest.raises(DataError, match="hash or size"):
        snapshot.create_snapshot(source, tmp_path / "bad", "full", pinned_cache=tmp_path / "cache")


def test_normalized_simulated_reviews_retain_gaps_and_line_credit(tmp_path, release):
    source, row, _, prepare = release
    output = tmp_path / "output"
    catalog = build_corpus([prepare()], output, record_format="jsonl", shard_compression="zstd")
    stats = json.loads(catalog.read_text())["statistics"]
    assert stats["review_units_seen"] == 10 and stats["review_units_unselected"] == 7
    with zipfile.ZipFile(export_normalized(output, tmp_path / "normalized.zip")) as archive:
        def rows(name):
            return [json.loads(line) for line in archive.read(name + ".jsonl").splitlines()]

        work, = rows("works")
        occurrences = rows("occurrences")
        texts = {r["id"]: r["text"] for r in rows("sentences")}
        assert not rows("translations")

    assert work["native_id"] == row["docid"]["id"]
    assert work["url"].endswith("/data/vanilla/spot/quasi_spot.VanillaUtterance.jsonl#L2")
    assert work["license"] == source["license"] and work["attribution"] == source["attribution"]
    assert work["authorship"] == "human" and work["language_origin"] == "original_japanese"
    assert {"simulated-review", "topic:spot", "split:dev"} <= set(work["tags"])
    assert reviews.TRANSFORMATION in work["transformations"]
    assert [(o["previous_id"], o["next_id"]) for o in occurrences] == [
        (None, occurrences[1]["id"]), (occurrences[0]["id"], None), (None, None)]
    for o, i in zip(occurrences, [1, 2, 4], strict=True):
        assert texts[o["sentence_id"]] == row["utterances"][i]["text"]
        assert o["ordinal"] == i and o["native_id"] == str(i)
        assert o["source_range"] == {"unit": "utterance", "start": i, "end": i + 1}
        assert o["review_state"] == "unreviewed" and o["generation"] == {"kind": "human"}
