"""Measure Japanese text overlap across verified normalized bucket sentence tables."""

import argparse
import hashlib
import json
import struct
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


def extend_baseline(prior, expected_sha256, archives, output):
    """Merge a small set of normalized releases into a sorted exact Japanese index."""
    if output.is_symlink() or output.exists() or output.resolve() != output.absolute():
        raise DataError("Choose a fresh index outside symlinks")
    additions = sorted(baseline_hashes(archives))
    if not additions:
        raise DataError("Expected at least one Japanese text")
    width = hashlib.sha256().digest_size
    shared = 0
    with prior.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected_sha256:
            raise DataError("Baseline digest mismatch")
        stream.seek(0)
        previous = b""
        while block := stream.read(1024 * 1024):
            if len(block) % width:
                raise DataError("Incomplete baseline digest")
            for (key,) in struct.iter_unpack("32s", block):
                if key <= previous:
                    raise DataError("Baseline must be strictly sorted")
                previous = key
        stream.seek(0)
        with output.open("xb") as dest:
            i = 0
            while block := stream.read(1024 * 1024):
                start = 0
                while i < len(additions) and additions[i] <= block[-width:]:
                    key = additions[i]
                    lo, hi = start // width, len(block) // width
                    while lo < hi:
                        mid = (lo + hi) // 2
                        if block[mid * width:(mid + 1) * width] < key:
                            lo = mid + 1
                        else:
                            hi = mid
                    offset = lo * width
                    dest.write(block[start:offset])
                    start = offset
                    if block[start:start + width] == key:
                        shared += 1
                    else:
                        dest.write(key)
                    i += 1
                dest.write(block[start:])
            for key in additions[i:]:
                dest.write(key)
        prior_count = stream.tell() // width
    total = prior_count + len(additions) - shared
    if output.stat().st_size != total * width:
        raise DataError("Incorrect merged index length")
    return dict(baseline_ja=prior_count, distinct_ja=len(additions), shared_ja=shared,
                outside_baseline_ja=len(additions) - shared, union_ja=total,
                sha256=sha256_file(output))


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
