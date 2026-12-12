import hashlib
import importlib
from io import BytesIO
from pathlib import Path

import pytest

from manabi_sentence_db.serialization import DataError

A = "ワカメは養殖技術が確立されるまでは高級食材であった。"
B = "ちまきは地方によって形や中身が異なる。"
C = "噴水の周囲には、季節の花が植えられている。"


@pytest.fixture
def batch(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    module = importlib.import_module("wiki_recovery_batch")
    monkeypatch.setattr(module, "rank", lambda *a: 3)
    monkeypatch.setattr(module, "rejection", lambda *a: None)
    return module


def page(pid, *texts):
    return dict(native_id=pid, title="料理", language="ja", tags=[], revision={"id": "91"},
                license={"id": "CC-BY-SA-4.0"}, sentences=[
                    dict(text=t, content_flags=[], source_ordinal=2*i)
                    for i, t in enumerate(texts)
                ])


def sha(t):
    return hashlib.sha256(t.encode()).hexdigest()


def test_replay_and_preserve_evidence(batch):
    docs = [page("4", A, B, C, A, A, "今日は空がが青い。", "譜例を用いて説明している。"),
            page("7", A, C)]
    docs[0]["sentences"][3]["content_flags"] = ["alert"]
    known = bytes.fromhex(sha(B))
    checksum = hashlib.sha256(known).hexdigest()
    pool = batch.screen(docs, None, BytesIO(known), checksum, {sha(C)})
    assert list(pool) == [A]
    assert pool[A]["ordinal"] == 0
    pins = batch.finalize(docs, "snapshot", pool, [])
    assert pins["examples"]["4"]["sentences"] == [[0, sha(A)], [8, sha(A)]]
    assert pins["examples"]["7"]["sentences"] == [[0, sha(A)]]
    with pytest.raises(DataError, match="Wrong research union"):
        batch.screen(docs, None, BytesIO(bytes(32)), checksum, set())
    with pytest.raises(DataError, match="Truncated"):
        batch.screen(docs, None, BytesIO(known[:-1]), checksum, set())
    assert batch.prior_holds()


def test_manual_holds_are_bound_to_batch(batch):
    pool = {A: {}, B: {}}
    docs = [page("4", A, B)]
    assert batch.finalize(docs, "s", pool, [sha(B)])["examples"]["4"]["sentences"] == [[0, sha(A)]]
    for invalid in ([sha(C)], [sha(A), sha(A)], ["invalid"], None):
        with pytest.raises(DataError):
            batch.finalize(docs, "s", pool, invalid)
    with pytest.raises(DataError, match="Missing eligible"):
        batch.finalize([page("4", A)], "s", pool, [])


def test_packets_exclude_both_prior_draws(batch):
    pool = {t: dict(tier=3, text=t) for t in (f"{y}年に発見された。" for y in range(1980, 2010))}
    draws = batch.packets(pool, 5, b"seed")
    assert draws == batch.packets(dict(reversed(list(pool.items()))), 5, b"seed")
    assert list(map(len, draws.values())) == [5, 5, 20]
    assert len({r["text"] for group in draws.values() for r in group}) == 30
