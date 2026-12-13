import hashlib
import importlib
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import pytest
from test_normalized_refinement import _corpus, _review_packet
from test_normalized_selection import _fixture, _read, _sentence

from manabi_sentence_db import normalized_refinement as refinement
from manabi_sentence_db import reviewed_occurrences as reviewed
from manabi_sentence_db.cli import main
from manabi_sentence_db.normalized_database import build_normalized_database
from manabi_sentence_db.serialization import DataError, sha256_file


def test_frozen_decisions():
    rows = reviewed.load_decisions()
    assert len(rows) == 7844
    assert Counter(signal for signal, held in rows.values() if held) == {
        "repetition": 1847, "boundary": 1053, "broken-gloss": 180, "unbalanced": 31, "list": 3583}
    holds = reviewed.holds_by_digest()
    for (source, digest), (signal, held) in rows.items():
        expected = "reviewed-" + signal if held else None
        assert holds.get(digest, {}).get(source) == expected


@pytest.mark.parametrize("fault", ["checksum", "duplicate", "short", "flag", "digest", "signal"])
def test_decision_integrity(fault, tmp_path, monkeypatch):
    rows = json.loads(reviewed.DECISIONS.read_bytes())
    if fault == "duplicate":
        rows[1] = rows[0]
    elif fault == "short":
        rows.pop()
    elif fault == "flag":
        rows[0][-1] = 1
    elif fault == "digest":
        rows[0][1] = "z" * 64
    elif fault == "signal":
        rows[0][2] = "new"
    path = tmp_path / "data.json"
    path.write_text(json.dumps(rows))
    monkeypatch.setattr(reviewed, "DECISIONS", path)
    if fault != "checksum":
        monkeypatch.setattr(reviewed, "DECISIONS_SHA256", sha256_file(path))
    with pytest.raises(DataError):
        reviewed.load_decisions()


def _shared(tables):
    _corpus(tables)
    tables["works"][0]["source_id"] = "fixture-ja"
    before = tables["sentences"][0]["id"]
    sentence = _sentence("猫がが眠っている。")
    tables["sentences"][0] = sentence
    for row in tables["occurrences"] + tables["translations"]:
        if row["sentence_id"] == before:
            row["sentence_id"] = sentence["id"]
    again = dict(tables["occurrences"][1], id="repeat", ordinal=4, previous_id=None, next_id=None)
    tables["occurrences"].append(again)


def test_reviewed_cli_preserves_other_owners_and_omission_barriers(tmp_path, monkeypatch):
    path, original, _ = _fixture(tmp_path, change=_shared)
    digest = original["sentences"][0]["text_sha256"]
    monkeypatch.setattr(reviewed, "holds_by_digest",
                        lambda: {digest: {"fixture-ja": "reviewed-repetition"}})
    output, review = tmp_path / "out.zip", tmp_path / "review.zst"
    assert main(["refine-reviewed-occurrences", "--archive", str(path), "--output", str(output),
                 "--review-output", str(review)]) == 0
    tables, manifest = _read(output)
    expected = original["occurrences"]
    expected[0]["next_id"] = expected[2]["previous_id"] = None
    assert tables == dict(original, occurrences=[expected[i] for i in (0, 2, 3)],
                          translations=original["translations"][1:])
    receipt = manifest["normalized_refinement_provenance"]
    assert receipt["transform"] == refinement.REVIEWED
    assert receipt["rejected_occurrences_by_reason"] == {"reviewed-repetition": 2}
    legacy = dict(receipt, policy_version="reviewed-occurrences-v1")
    refinement._validate_receipt(legacy, manifest["build_id"])
    with pytest.raises(DataError, match="Unknown reviewed"):
        refinement._validate_receipt(dict(legacy, policy_version="unknown"), manifest["build_id"])
    packet = _review_packet(review)
    assert packet["binding"]["policy_sha256"] == receipt["policy_sha256"]
    assert packet["cases"][0]["work"]["attribution"] == original["works"][0]["attribution"]
    assert not packet["human_review"]
    second = refinement.refine_reviewed_occurrences(output, tmp_path / "again.zip")
    repeated, chain = _read(second)
    assert repeated == tables
    assert chain["normalized_refinement_provenance"]["parent_receipt"] == receipt
    with closing(sqlite3.connect(build_normalized_database(output, tmp_path / "out.db"))) as db:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


@pytest.mark.parametrize("change", [_corpus, _shared])
def test_no_implicit_wiki_or_pattern_gate(tmp_path, change):
    path, original, _ = _fixture(tmp_path, change=change)
    output = refinement.refine_reviewed_occurrences(path, tmp_path / "exact.zip")
    assert _read(output)[0] == original


def test_replay_counts_each_owner_and_only_its_own_links(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    replay = importlib.import_module("replay_occurrences")
    path, original, _ = _fixture(tmp_path, change=_shared)
    text = original["sentences"][0]["text"]
    key = ("fixture-ja", hashlib.sha256(text.encode()).hexdigest())
    with closing(sqlite3.connect(build_normalized_database(path, tmp_path / "test.db"))) as db:
        assert list(replay.matches(db, {key: ("repetition", True)})) == [
            (key, text, "bad", 1, True), (key, text, "repeat", 0, True)]
        with pytest.raises(DataError, match="routing"):
            list(replay.matches(db, {key: ("boundary", True)}))
