"""Reconcile checksum-pinned normalized releases with a Japanese text digest index.

Selections describe requested works. Only validated text tables count toward
the union. Context and translation ownership are checked per archive, never
by joining identifiers from independent snapshots.
"""

import argparse
import json
import os
import re
import sqlite3
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

from wiki_bucket_yield import extend_baseline

from manabi_sentence_db.normalized_database import build_normalized_database
from manabi_sentence_db.serialization import DataError, read_json, safe_relative, sha256_file


def verify_context(db):
    """Require reciprocal links to the immediately adjacent retained ordinal."""
    if db.execute(
        "SELECT 1 FROM sentences s WHERE NOT EXISTS "
        "(SELECT 1 FROM occurrences o WHERE o.sentence_id=s.id) LIMIT 1"
    ).fetchone():
        raise DataError("Unowned normalized sentence")
    totals = Counter(links=0, gaps=0, occurrences=0, flagged=0)
    last = None
    for identity, work, ordinal, meta in db.execute(
        "SELECT id,work_id,ordinal,metadata_json FROM occurrences ORDER BY work_id,ordinal"
    ):
        row = json.loads(meta)
        if type(row.get("ordinal")) is not int or row["ordinal"] != ordinal or ordinal < 0:
            raise DataError("Invalid context ordinal")
        same = last is not None and last[0] == work
        joins = same and ordinal == last[1] + 1
        if row.get("previous_id") != (last[2] if joins else None) or (
            last is not None and last[3] != (identity if joins else None)
        ):
            raise DataError(f"Invalid context at {work} ordinal {ordinal}")
        last = work, ordinal, identity, row.get("next_id")
        totals["occurrences"] += 1
        totals["links"] += int(joins)
        totals["gaps"] += int(same and not joins)
        totals["flagged"] += int(bool(row.get("content_flags")))
    if last is not None and last[3] is not None:
        raise DataError("Dangling final context link")
    return dict(totals)


def reconcile(root, inventory, baseline, output):
    if (not isinstance(inventory, dict) or type(inventory.get("schema_version")) is not int
            or inventory["schema_version"] != 1 or not isinstance(inventory.get("archives"), list)
            or not inventory["archives"] or type(inventory.get("union_ja")) is not int
            or inventory["union_ja"] < 1
            or any(not isinstance(inventory.get(key), str)
                   or not re.fullmatch("[a-f0-9]{64}", inventory[key])
                   for key in ("baseline_sha256", "union_sha256"))):
        raise DataError("Invalid release inventory")
    if output.resolve() != output.absolute() or output.is_symlink() or output.exists():
        raise DataError("Choose a fresh digest index outside symlinks")
    paths, hashes = [], set()
    for item in inventory["archives"]:
        if (not isinstance(item, dict) or not isinstance(item.get("counts"), dict)
                or not isinstance(item.get("sha256"), str)
                or not re.fullmatch("[a-f0-9]{64}", item["sha256"])
                or not isinstance(item.get("build_id"), str)
                or type(item.get("bytes")) is not int
                or any(type(v) is not int for v in item["counts"].values())):
            raise DataError("Invalid release descriptor")
        p = safe_relative(root, item.get("path"))
        if item["sha256"] in hashes:
            raise DataError("Repeated normalized archive")
        if not p.is_file() or p.stat().st_size != item["bytes"] or sha256_file(p) != item["sha256"]:
            raise DataError("Release archive bytes or checksum differ")
        paths.append(p)
        hashes.add(item["sha256"])
    rows = []
    for path, item in zip(paths, inventory["archives"], strict=True):
        # Compile just one file at a time. Keep the source ZIP authoritative.
        with tempfile.TemporaryDirectory(dir=output.parent, prefix=".coverage-") as scratch:
            db_path = Path(scratch) / "check.sqlite"
            build_normalized_database(path, db_path)
            with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as db:
                manifest = json.loads(db.execute(
                    "SELECT value FROM metadata WHERE key='manifest'"
                ).fetchone()[0])
                if manifest["build_id"] != item["build_id"] or manifest["counts"] != item["counts"]:
                    raise DataError("Unexpected release build or table counts")
                rows.append(dict(path=item["path"], **verify_context(db)))
    # Recheck original bytes after compilation before publishing the digest index.
    if any(sha256_file(p) != item["sha256"]
           for p, item in zip(paths, inventory["archives"], strict=True)):
        raise DataError("Release changed during verification")
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".union-") as scratch:
        staging = Path(scratch) / "digest.bin"
        result = extend_baseline(baseline, inventory["baseline_sha256"], paths, staging)
        if (result["union_ja"] != inventory["union_ja"]
                or result["sha256"] != inventory["union_sha256"]):
            raise DataError("Unexpected release union")
        os.link(staging, output)
    return dict(index=result, archives=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(reconcile(args.root, read_json(args.inventory), args.baseline,
                               args.output.absolute()), sort_keys=True))


if __name__ == "__main__":
    main()
