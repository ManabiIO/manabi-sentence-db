import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

from manabi_sentence_db.normalized import sentence_identity
from manabi_sentence_db.normalized_database import TABLES
from manabi_sentence_db.serialization import DataError, sha256_file

spec = importlib.util.spec_from_file_location(
    "wiki_bucket_yield", Path(__file__).resolve().parents[1] / "tools/wiki_bucket_yield.py"
)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def bucket(root, name, texts, corrupt=False):
    path = root / name
    rows = [dict(id=sentence_identity(lang, t), language=lang, text=t,
                 text_sha256=hashlib.sha256(t.encode()).hexdigest()) for lang, t in texts]
    data = b"".join(json.dumps(r).encode() + b"\n" for r in rows)
    counts = {k: len(rows) if k == "sentences" else 0 for k in TABLES}
    members = {k + ".jsonl": data if k == "sentences" else b"" for k in TABLES}
    hashes = {k: hashlib.sha256(v).hexdigest() for k, v in members.items()}
    if corrupt:
        hashes["sentences.jsonl"] = "0" * 64
    manifest = dict(schema_version=2, kind="normalized-corpus", build_id="b", counts=counts,
                    members=hashes, work_selection_sha256="a" * 64)
    with zipfile.ZipFile(path, "x") as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        for key, value in members.items():
            archive.writestr(key, value)
    return dict(name=name, bytes=path.stat().st_size, sha256=sha256_file(path),
                counts=counts, work_selection_sha256="a" * 64)


def index(root, archives, complete=True):
    path = root / "index.json"
    path.write_text(json.dumps(dict(complete=complete, archives=archives, build_id="b",
                                    kind="normalized-corpus-buckets", schema_version=1)))
    return path


def test_global_overlap(tmp_path):
    a, b, c = [("ja", t) for t in ("朝です。", "昼です。", "夜です。")]
    bucket(tmp_path, "prior", [b, ("en", "Hello.")])
    prior = audit.baseline_hashes([tmp_path / "prior"] * 2)
    entries = [bucket(tmp_path, "one", [a, b]), bucket(tmp_path, "two", [b, c, ("en", "Hi.")])]
    assert audit.measure(index(tmp_path, entries), prior) == dict(
        build_id="b", archives=2, baseline_ja=1, rows_ja=4, distinct_ja=3,
        repeated_ja=1, shared_ja=1, outside_baseline_ja=2)


@pytest.mark.parametrize("fault", ["incomplete", "repeat", "size", "member", "selection", "path"])
def test_rejects_bad_evidence(tmp_path, fault):
    row = bucket(tmp_path, "one", [("ja", "朝です。")], corrupt=fault == "member")
    if fault == "size":
        row["bytes"] += 1
    if fault == "selection":
        row["work_selection_sha256"] = "0" * 64
    if fault == "path":
        row["name"] = "../one"
    entries = [row, row] if fault == "repeat" else [row]
    with pytest.raises(DataError):
        audit.measure(index(tmp_path, entries, complete=fault != "incomplete"), set())


def test_extend_baseline_merges_overlaps_and_multiple_blocks(tmp_path):
    texts = ["朝です。", "昼です。", "夜です。", "雨です。"]
    keys = sorted(hashlib.sha256(t.encode()).digest() for t in texts)
    baseline = tmp_path / "prior.bin"
    prior = sorted([i.to_bytes(32, "big") for i in range(32769)] + keys[1:3])
    baseline.write_bytes(b"".join(prior))
    bucket(tmp_path, "new", [("ja", t) for t in texts] + [("en", "Rain.")])
    output = tmp_path / "union.bin"
    result = audit.extend_baseline(baseline, sha256_file(baseline), [tmp_path / "new"] * 2, output)
    assert output.read_bytes() == b"".join(sorted(set(prior + keys)))
    assert result == dict(baseline_ja=len(prior), distinct_ja=4, shared_ja=2,
                          outside_baseline_ja=2, union_ja=len(prior) + 2, sha256=sha256_file(output))
    with pytest.raises(DataError, match="fresh"):
        audit.extend_baseline(baseline, sha256_file(baseline), [tmp_path / "new"], output)


@pytest.mark.parametrize("data", [b"a", b"a" * 64, b"b" * 32 + b"a" * 32])
def test_bad_baseline_never_published(tmp_path, data):
    baseline = tmp_path / "prior.bin"
    baseline.write_bytes(data)
    bucket(tmp_path, "new", [("ja", "雪です。")])
    output = tmp_path / "union.bin"
    for digest in ["0" * 64, sha256_file(baseline)]:
        with pytest.raises(DataError):
            audit.extend_baseline(baseline, digest, [tmp_path / "new"], output)
        assert not output.exists()
