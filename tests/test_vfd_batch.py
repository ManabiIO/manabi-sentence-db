import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

from manabi_sentence_db.normalized import sentence_identity
from manabi_sentence_db.normalized_database import TABLES
from manabi_sentence_db.serialization import DataError, read_json

spec = importlib.util.spec_from_file_location(
    "vfd_batch", Path(__file__).resolve().parents[1] / "tools/vfd_batch.py"
)
batch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(batch)


def baseline(tmp_path, text, *, corrupt=False):
    path = tmp_path / "prior.zip"
    row = dict(text=text, text_sha256=batch.text_hash(text), language="ja",
               id=sentence_identity("ja", text))
    tables = {k + ".jsonl": b"" for k in TABLES}
    tables["sentences.jsonl"] = json.dumps(row).encode() + b"\n"
    manifest = dict(schema_version=2, kind="normalized-corpus",
                    counts={k: int(k == "sentences") for k in TABLES},
                    members={k: hashlib.sha256(v).hexdigest() for k, v in tables.items()})
    if corrupt:
        manifest["members"]["sentences.jsonl"] = "0" * 64
    with zipfile.ZipFile(path, "x") as z:
        for name, data in tables.items():
            z.writestr(name, data)
        z.writestr("manifest.json", json.dumps(manifest))
    return path


def test_batch_distinct_packets_and_all_occurrences(tmp_path, monkeypatch):
    grouped = {"明日は一緒に海へ行こう": [(1, "utterance"), (2, "verbal_response")],
               "もう少しで着きそうだよ": [(3, "utterance")],
               "もう少しで、着きそうだよ": [(4, "utterance")],
               "明日は晴れるといいね": [(5, "utterance")],
               "お茶をいれてくれるかな": [(6, "utterance")]}
    monkeypatch.setattr(batch.vfd, "_selected_fields", lambda: {(7, "utterance")})
    prior = baseline(tmp_path, "明日は晴れるといいね。")
    skip = tmp_path / "skip.json"
    skip.write_text(json.dumps([batch.text_hash("お茶をいれてくれるかな")]))
    folder = tmp_path / "review"
    manifest = batch.prepare(grouped, folder, [prior], [skip], 1)
    assert manifest["texts"] == len(manifest["packets"]) == 2
    packets = [folder / name for name in manifest["packets"]]
    rows = [read_json(p) for p in packets]
    assert sorted(r["copies"] for r in rows) == [1, 2]
    chosen = [r["sha256"] for r in rows if r["copies"] == 2]
    approved = tmp_path / "chosen.json"
    approved.write_text(json.dumps(chosen))
    draft = tmp_path / "draft.json"
    assert batch.compile_selection(grouped, folder, [approved], draft) == 1
    assert read_json(draft)["utterance"] == [1, 7]
    assert read_json(draft)["verbal_response"] == [2]
    with pytest.raises(DataError, match="fresh"):
        batch.compile_selection(grouped, folder, [approved], draft)
    other = tmp_path / "other.json"
    with pytest.raises(DataError, match="Duplicate"):
        batch.compile_selection(grouped, folder, [approved, approved], other)
    approved.write_text(json.dumps(["0" * 64]))
    with pytest.raises(DataError, match="unknown"):
        batch.compile_selection(grouped, folder, [approved], other)
    packets[0].write_text("{}")
    with pytest.raises(DataError, match="Changed"):
        batch.compile_selection(grouped, folder, [approved], other)
    assert not other.exists()


def test_bad_release_and_baseline_are_rejected(tmp_path):
    bad = baseline(tmp_path, "今日はいい天気ですね。", corrupt=True)
    with pytest.raises(DataError, match="pinned"):
        batch.candidates(bad)
    with pytest.raises(DataError, match="digest"):
        batch.prepare({}, tmp_path / "review", [bad], [], 2)
    assert not (tmp_path / "review").exists()


def test_candidate_scan_uses_only_unseen_whole_spoken_turns(tmp_path, monkeypatch):
    new = "明日の朝は一緒に歩こうよ"
    seen = "来週は図書館に行こうよ"
    selected = "明日は一緒に海へ行こうよ"
    rows = [
        batch.vfd.HEADER,
        (new, "private.jpg", "1", seen, "非公開の発話ではない動作"),
        (seen + "。", "x.jpg", "2", new, "x"),
        (selected, "x.jpg", "3", "今度一緒に旅行に行きましょう", "x"),
        ("青い空", "x.jpg", "4", "明日は家でゆっくり休もうよ", "x"),
    ]
    data = "\n".join("\t".join(row) for row in rows).encode()
    path = tmp_path / "test.zip"
    with zipfile.ZipFile(path, "x") as z:
        z.writestr(batch.vfd.PREFIX + "vfd.tsv", data)
    monkeypatch.setattr(batch.vfd, "ROW_COUNT", 4)
    monkeypatch.setattr(batch.vfd, "ARCHIVE_BYTES", path.stat().st_size)
    monkeypatch.setattr(batch.vfd, "SHA256", batch.vfd.sha256_file(path))
    monkeypatch.setattr(batch.vfd, "_selected_fields", lambda: {(3, "utterance")})
    assert batch.candidates(path) == {
        new: [(1, "utterance"), (2, "verbal_response")],
        "明日は家でゆっくり休もうよ": [(4, "verbal_response")],
    }


def test_blind_samples_are_disjoint_and_independent_of_packet_size(tmp_path):
    texts = ["これを明日までに返して", "ここで仕事をしています", "明日は雨が降りそう", "家に帰ります"]
    grouped = {t: [(n, "utterance")] for n, t in enumerate(texts, 1)}
    prior = baseline(tmp_path, "もうすぐ出発します。")
    runs = []
    for size in (1, 4):
        packets, out = tmp_path / f"queue{size}", tmp_path / f"blind{size}"
        batch.prepare(grouped, packets, [prior], [], size)
        counts = batch.sample(grouped, packets, out, 1)
        assert counts["random"] == counts["risk"] == 1
        groups = {}
        for name in counts:
            group = read_json(out / f"{name}-text.json")
            assert read_json(out / f"{name}.json") == [batch.text_hash(t) for t in group]
            groups[name] = group
        assert len(set().union(*groups.values())) == sum(counts.values())
        assert groups["risk"][0] in texts[:2]
        assert set(groups["practice"]) == set(texts[2:]) - set(groups["random"])
        runs.append(groups)
        with pytest.raises(DataError, match="fresh"):
            batch.sample(grouped, packets, out, 1)
    assert runs[0] == runs[1]
    with pytest.raises(DataError, match="positive"):
        batch.sample(grouped, packets, tmp_path / "bad", 0)
