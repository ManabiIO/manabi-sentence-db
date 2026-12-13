import hashlib
import importlib
import json
from pathlib import Path

import pytest
from test_normalized_admission import fixture_tables, write_archive

from manabi_sentence_db.serialization import DataError, sha256_file


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    return importlib.import_module("reconcile_corpus")


def setup_archive(root, tables):
    archive = write_archive(root, tables)
    baseline = root / "baseline.bin"
    baseline.write_bytes(hashlib.sha256("猫がいる。".encode()).digest())
    asset = dict(path=archive.name, bytes=archive.stat().st_size, sha256=sha256_file(archive),
                 build_id="fixture", counts={k: len(v) for k, v in tables.items()})
    keys = {baseline.read_bytes(), *(bytes.fromhex(r["text_sha256"]) for r in tables["sentences"])}
    inventory = dict(schema_version=1, baseline_sha256=sha256_file(baseline), archives=[asset],
                     union_ja=len(keys), union_sha256=hashlib.sha256(b"".join(sorted(keys))).hexdigest())
    return root, inventory, baseline, root / "union.bin"


def example(ordinal=1):
    tables = fixture_tables()
    row = tables["occurrences"][0]
    row["next_id"] = "p" if ordinal == 1 else None
    tables["occurrences"].append(dict(row, id="p", ordinal=ordinal, next_id=None,
                                      previous_id="o" if ordinal == 1 else None))
    return tables


@pytest.mark.parametrize("ordinal", [1, 15])
def test_repeated_text_preserves_ownership_and_gaps(audit, tmp_path, ordinal):
    args = setup_archive(tmp_path, example(ordinal))
    result = audit.reconcile(*args)
    assert result["index"]["union_ja"] == 2
    assert result["archives"] == [dict(path="corpus.zip", occurrences=2, flagged=0,
                                      links=int(ordinal == 1), gaps=int(ordinal != 1))]
    with pytest.raises(DataError, match="fresh"):
        audit.reconcile(*args)


@pytest.mark.parametrize("fault", [
    "gap", "backward", "dangling", "forward", "cross-work", "orphan", "checksum",
    "repeat", "count", "identity", "path", "ordinal", "digest", "size", "truncated", "descriptor",
])
def test_bad_evidence_does_not_publish(audit, tmp_path, fault):
    tables = example()
    first, second = tables["occurrences"]
    if fault == "gap":
        second["ordinal"] = 3
    if fault == "backward":
        second["previous_id"] = None
    if fault == "forward":
        first["next_id"] = None
    if fault == "dangling":
        second["next_id"] = "not-in-archive"
    if fault == "cross-work":
        tables["works"].append(dict(tables["works"][0], id="w2"))
        second["work_id"] = "w2"
    if fault == "orphan":
        tables["occurrences"].clear()
        tables["translations"].clear()
    if fault == "ordinal":
        second["ordinal"] = True
    args = setup_archive(tmp_path, tables)
    asset = args[1]["archives"][0]
    if fault == "digest":
        args[1]["union_sha256"] = "a" * 64
    if fault == "size":
        args[1]["union_ja"] += 1
    if fault == "truncated":
        args[1]["archives"].clear()
    if fault == "descriptor":
        del asset["counts"]
    if fault == "checksum":
        asset["sha256"] = "0" * 64
    if fault == "repeat":
        args[1]["archives"].append(asset)
    if fault == "count":
        asset["counts"]["works"] += 1
    if fault == "identity":
        asset["build_id"] = "other"
    if fault == "path":
        asset["path"] = "../corpus.zip"
    with pytest.raises(DataError):
        audit.reconcile(*args)
    assert not args[3].exists()


def test_reference_inventory():
    inventory = json.loads(
        (Path(__file__).resolve().parents[1] / "tools/coverage-20261212.json").read_bytes()
    )
    rows = inventory["archives"]
    assert len(rows) == len({r["sha256"] for r in rows}) == len({r["path"] for r in rows}) == 65
    assert sum(r["counts"]["occurrences"] for r in rows) == 3789637
    assert sum(r["counts"]["translations"] for r in rows) == 312710
    assert rows[-1]["counts"]["translations"] == 287176
    assert sum(r["bytes"] for r in rows) == 939561591
