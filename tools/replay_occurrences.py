"""Verify a frozen Japanese review against compiled databases, without emitting text.

Pass a JSON list of {path, sha256} objects in coverage inventory order, one per
immutable SQLite input. The report includes dependent translation counts.
"""

import argparse
import hashlib
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from release_screen import japanese_alert, load_holds

from manabi_sentence_db.reviewed_occurrences import DECISIONS_SHA256, load_decisions
from manabi_sentence_db.serialization import DataError, canonical_json, digest_json, sha256_file

PACKET_SHA256 = "e71623d7d62704b6e0f15ba3cd9415bb0706d765dba4dd0533b74f7af435f92d"
INVENTORY_SHA256 = "e6f6febdc36dc4f911ebe6aa9a594467da8d7eccb8d8bbea2355efbb75535c76"
IMPACT_SHA256 = "d7069447aff37f75d41e4feb00fb16205201682005438318090df3a347c36ce2"


def matches(db, decisions):
    # Probe the unique (language, text_sha256) index once per digest. Never
    # collapse occurrences or transfer decisions across owners of shared text.
    for digest in sorted({key[1] for key in decisions}):
        for source, text, identity, links in db.execute("""
            SELECT w.source_id,s.text,o.id,
              (SELECT count(*) FROM translations t
               WHERE t.sentence_id=s.id AND t.occurrence_id=o.id)
            FROM sentences s JOIN occurrences o ON o.sentence_id=s.id
            JOIN works w ON w.id=o.work_id WHERE s.language='ja' AND s.text_sha256=?
            ORDER BY o.id
        """, (digest,)):
            if hashlib.sha256(text.encode()).hexdigest() != digest:
                raise DataError("Reviewed occurrence text hash mismatch")
            if (source, digest) in decisions:
                signal, hold = decisions[source, digest]
                if japanese_alert(source, text) != signal:
                    raise DataError("Reviewed occurrence routing differs")
                yield (source, digest), text, identity, links, hold


def replay(inputs, inventory):
    if sha256_file(inventory) != INVENTORY_SHA256:
        raise DataError("Review inventory checksum mismatch")
    archives = json.loads(inventory.read_bytes())["archives"]
    if not isinstance(inputs, list) or len(inputs) != len(archives):
        raise DataError("Supply every reviewed database in inventory order")
    decisions = load_decisions()
    prior = load_holds()
    texts = {}
    report = []
    totals = Counter()
    for archive, entry in zip(archives, inputs, strict=True):
        path = Path(entry["path"]).resolve(strict=True)
        if sha256_file(path) != entry["sha256"]:
            raise DataError("Compiled database checksum mismatch")
        uri = path.as_uri() + "?mode=ro&immutable=1"
        counts = Counter()
        affected = hashlib.sha256()
        with closing(sqlite3.connect(uri, uri=True)) as db:
            manifest = json.loads(db.execute(
                "SELECT value FROM metadata WHERE key='manifest'").fetchone()[0])
            if any(manifest[k] != archive[k] for k in ("build_id", "counts")):
                raise DataError("Review database inventory mismatch")
            for key, text, identity, links, hold in matches(db, decisions):
                if (*key, "-") in prior or texts.setdefault(key, text) != text:
                    raise DataError("Conflicting reviewed occurrence")
                counts["matched"] += 1
                if hold:
                    counts["held"] += 1
                    counts["dependent_links"] += links
                    affected.update(canonical_json([*key, identity, links]) + b"\n")
        totals.update(counts)
        report.append(dict(archive=archive["sha256"], database=entry["sha256"],
                           affected_sha256=affected.hexdigest(), counts=dict(counts)))
    if texts.keys() != decisions.keys():
        raise DataError("Incomplete reviewed occurrence coverage")
    packet = [[i, key[0], texts[key]] for i, key in enumerate(decisions)]
    if (hashlib.sha256(canonical_json(packet)).hexdigest() != PACKET_SHA256
            or packet != sorted(packet, key=lambda r: hashlib.sha256(
                ("occurrence-v1/" + r[1] + "\0" + r[2]).encode()).digest())):
        raise DataError("Reviewed occurrence packet differs")
    # SQLite files may differ by SQLite version; freeze logical impact independently.
    impact = [{k: v for k, v in row.items() if k != "database"} for row in report]
    if digest_json(impact) != IMPACT_SHA256:
        raise DataError("Reviewed occurrence impact differs")
    return dict(packet=PACKET_SHA256, decisions=DECISIONS_SHA256,
                counts=dict(totals), archives=report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("--inventory", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(replay(json.loads(args.inputs.read_bytes()), args.inventory), sort_keys=True))
