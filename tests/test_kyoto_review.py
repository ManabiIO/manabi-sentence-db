import importlib
import json
from pathlib import Path

import pytest

from manabi_sentence_db.serialization import DataError, sha256_file


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    return importlib.import_module("kyoto_review")


@pytest.mark.parametrize(("ja", "en", "expected"), [
    ("公園に行く。", "Please check the translation.", "editor"),
    ("その後。", "Others.", "short"),
    ("春になってから届いた手紙。", "Letter.", "tail"),
    ("今年は豊作だった。", "The the harvest was good.", "repeat"),
    ("今年は豊作だった。", "This year the harvest was good.", None),
    ("1956年に開業し、1960年に移転した。", "In 1960 the shop moved.", "years"),
    ("明治33年に開業した。", "The shop opened in 1990.", "era"),
    ("明治33年に開業した。", "The shop opened in 1900.", None),
    ("1930年4月2日に生まれた。", "He was born on April 3, 1930.", "date"),
    ("彼は13歳だった。", "He was 38 years old.", "age"),
    ("彼は13歳だった。", "He was 12 years old.", "numbers"),
    ("総額１億２０００万円だった。", "The total was 120 million yen.", None),
    ("総額１億２５００万円だった。", "The total was 125 million yen.", None),
    ("総額２００万円だった。", "The total was 20 million yen.", "numbers"),
    ("彼は17万石を与えられた。", "He was granted 170,000 koku.", None),
    ("彼は17万石を与えられた。", "He was granted 17,000 koku.", "numbers"),
])
def test_signals(audit, ja, en, expected):
    assert audit.classify(dict(id="fixture", ja=ja, en=en)) == expected


def test_review_replay(audit, tmp_path, monkeypatch):
    path = tmp_path / "source.sqlite"
    path.touch()
    rows = [dict(id=str(i), ja="昨年建立された。", en="Please check.", work="fixture", ordinal=i)
            for i in range(400)]
    monkeypatch.setattr(audit, "records", lambda db: iter(rows))
    row = rows[0]
    monkeypatch.setattr(audit, "_REVIEW", {"fixture": {"1": (
        audit.digest(row["ja"]), audit.digest(row["en"]), "editor-note")}})
    out = []
    with pytest.raises(DataError, match="checksum"):
        audit.replay(path, "0"*64, out.append)
    assert not out
    report = audit.replay(path, sha256_file(path), out.append)
    assert report["random"]["count"] == 360 and report["editor"]["count"] == 40
    assert len({r["id"] for r in out}) == 400
    assert [r["id"] for r in out if r["reason"]] == ["0"]
    rows.reverse()
    assert audit.replay(path, sha256_file(path), lambda r: None)["random"] == report["random"]
    row["en"] = "A replacement."
    with pytest.raises(DataError, match="pair changed"):
        audit.replay(path, sha256_file(path), lambda r: None)


def test_review_receipt(audit):
    path = Path(audit.__file__).with_name("kyoto-review-20261212.json")
    packets = json.loads(path.read_bytes())["packets"]
    assert sum(p["count"] for p in packets.values()) == 2336
    assert sum(p["withheld"] for p in packets.values()) == 625
    assert packets["random"]["withheld"] == 65
