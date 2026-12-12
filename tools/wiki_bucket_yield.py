"""Measure Japanese text overlap across verified normalized bucket sentence tables."""

import argparse
import json
import zipfile
from pathlib import Path

from manabi_sentence_db.normalized_database import _check_text, _manifest, _rows
from manabi_sentence_db.serialization import DataError, read_json, safe_relative, sha256_file


def _japanese(archive, manifest):
    for row in _rows(archive, "sentences", manifest):
        _check_text(row, sentence=True)
        if row["language"] == "ja":
            yield bytes.fromhex(row["text_sha256"])


def baseline_hashes(paths):
    # Verify each distinct table once, even when releases repackage the same rows.
    seen = {}
    prior = set()
    for path in paths:
        with zipfile.ZipFile(path) as archive:
            manifest = _manifest(archive)
            digest = manifest["members"]["sentences.jsonl"]
            count = manifest["counts"]["sentences"]
            if digest in seen:
                if count != seen[digest]:
                    raise DataError("Conflicting baseline sentence counts")
                continue
            prior.update(_japanese(archive, manifest))
            seen[digest] = count
    return prior


def measure(index_path, prior):
    """Count distinct Japanese texts, regardless of occurrence flags or serving policy."""
    index = read_json(index_path)
    if (index.get("kind") != "normalized-corpus-buckets" or index.get("schema_version") != 1
            or index.get("complete") is not True or not index.get("archives")
            or not index.get("build_id")):
        raise DataError("Expected a completed normalized bucket index")
    seen, archives = set(), set()
    rows = shared = 0
    for entry in index["archives"]:
        path = safe_relative(index_path.parent, entry["name"])
        digest = entry["sha256"]
        if digest in archives:
            raise DataError("Repeated bucket archive")
        if path.stat().st_size != entry["bytes"] or sha256_file(path) != digest:
            raise DataError("Bucket size or digest mismatch")
        archives.add(digest)
        with zipfile.ZipFile(path) as archive:
            manifest = _manifest(archive)
            if (manifest.get("build_id") != index["build_id"]
                    or manifest["counts"] != entry["counts"]
                    or manifest.get("work_selection_sha256") != entry["work_selection_sha256"]):
                raise DataError("Bucket manifest disagrees with index")
            for key in _japanese(archive, manifest):
                rows += 1
                if key not in seen:
                    seen.add(key)
                    shared += key in prior
    return dict(build_id=index["build_id"], archives=len(archives), baseline_ja=len(prior),
                rows_ja=rows, distinct_ja=len(seen), repeated_ja=rows - len(seen),
                shared_ja=shared, outside_baseline_ja=len(seen) - shared)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("--baseline-list", required=True, type=Path,
                        help="One prior normalized ZIP path per line, relative to the working directory")
    args = parser.parse_args()
    paths = [Path(s) for s in args.baseline_list.read_text().splitlines() if s.strip()]
    if not paths:
        parser.error("Supply at least one baseline archive")
    print(json.dumps(measure(args.index, baseline_hashes(paths)), sort_keys=True))
