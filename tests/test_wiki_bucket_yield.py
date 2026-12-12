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
