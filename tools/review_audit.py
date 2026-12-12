"""Blind second readings for disjoint review batches, stratified by first decision."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from manabi_sentence_db.serialization import DataError, read_json


def _key(text):
    return hashlib.sha256(text.encode()).hexdigest()


def sample(groups, accepted, keep=40, skip=20):
    """Return blinded text and a separate answer key. Input units are exact texts."""
    if not groups or any(type(n) is not int or n <= 0 for n in (keep, skip)):
        raise DataError("Expected groups and positive sample sizes")
    if not isinstance(accepted, list) or not all(isinstance(x, str) for x in accepted):
        raise DataError("Expected a list of accepted hashes")
    chosen = set(accepted)
    if len(chosen) != len(accepted):
        raise DataError("Duplicate approval")
    seen = set()
    selected = []

    def priority(seed, digest):
        return hashlib.sha256(seed + bytes.fromhex(digest)).digest()

    for name, texts in groups.items():
        if not isinstance(texts, list) or not texts:
            raise DataError("Expected a nonempty text array")
        pools = {True: [], False: []}
        for text in texts:
            if not isinstance(text, str) or not text.strip():
                raise DataError("Expected nonempty text")
            digest = _key(text)
            if digest in seen:
                raise DataError("Review groups must contain distinct texts")
            seen.add(digest)
            pools[digest in chosen].append((digest, text))
        for decision, pool in pools.items():
            pool.sort(key=lambda pair: priority(b"calibration", pair[0]))
            for digest, text in pool[:keep if decision else skip]:
                selected.append((text, dict(group=name, sha256=digest, accepted=decision)))
    if not chosen <= seen:
        raise DataError("Unknown approved text")
    selected.sort(key=lambda pair: priority(b"blind", pair[1]["sha256"]))
    return [text for text, _ in selected], [key for _, key in selected]


def compare(texts, key, held):
    """Held indices are zero-based. Report disagreements without changing decisions."""
    if not isinstance(texts, list) or not isinstance(key, list) or len(key) != len(texts):
        raise DataError("Mismatched packet size")
    if (not isinstance(held, list)
            or any(type(i) is not int or not 0 <= i < len(key) for i in held)
            or len(held) != len(set(held))):
        raise DataError("Invalid held indices")
    counts = {}
    mismatches = []
    held = set(held)
    for i, (text, entry) in enumerate(zip(texts, key, strict=True)):
        if _key(text) != entry["sha256"] or type(entry["accepted"]) is not bool:
            raise DataError("Mismatched packet entry")
        group = counts.setdefault(entry["group"], Counter())
        first = entry["accepted"]
        group["accepted" if first else "skipped"] += 1
        if first == (i in held):
            group["recheck_accepted" if first else "recheck_skipped"] += 1
            mismatches.append(i)
    return dict(counts=counts, disagreements=mismatches)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    draw = modes.add_parser("sample")
    draw.add_argument("output", type=Path)
    draw.add_argument("accepted", type=Path)
    draw.add_argument("groups", nargs="+", type=Path)
    draw.add_argument("--keep", type=int, default=40)
    draw.add_argument("--skip", type=int, default=20)
    check = modes.add_parser("compare")
    check.add_argument("packet", type=Path)
    check.add_argument("held", type=Path)
    args = parser.parse_args()
    if args.action == "compare":
        print(json.dumps(compare(
            read_json(args.packet / "text.json"),
            read_json(args.packet / "key.json"),
            read_json(args.held),
        )))
        return
    groups = {p.stem: read_json(p) for p in args.groups}
    if len(groups) != len(args.groups):
        raise DataError("Choose distinct group file names")
    texts, key = sample(groups, read_json(args.accepted), args.keep, args.skip)
    path = args.output
    if path.resolve() != path.absolute() or path.is_symlink() or path.exists():
        raise DataError("Expected a fresh output directory outside symlinks")
    path.mkdir(mode=0o700)
    for name, values in (("text", texts), ("key", key)):
        with (path / f"{name}.json").open("x", encoding="utf-8") as out:
            json.dump(values, out, ensure_ascii=False)


if __name__ == "__main__":
    main()
