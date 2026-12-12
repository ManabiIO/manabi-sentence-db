"""Sample an offline footnote audit against a SHA-256 research union."""

import argparse
import hashlib
import re
import struct
import sys
from pathlib import Path

import zstandard
from wiki_reading import BROKEN_END

from manabi_sentence_db.serialization import DataError, canonical_json, parse_json
from manabi_sentence_db.text import OMITTED_MARKUP

SUSPICIOUS = re.compile(
    r"以下の|本記事|本項では|後ほど説明|。{2}|など。|による。|^[をがの、]|[ぁ-ゖ]{16}|[一-龥]{10}"
    r"|この|その|さらに|また、|一方|当時|^同"
)


def sample(rows, union, expected, count, seed, exclude=()):
    """Keep the first source occurrence for sampling only. Preserve all input evidence."""
    if count < 1 or not seed:
        raise DataError("Supply a positive sample size and a nonempty seed")
    remaining = {}
    for row in rows:
        text = row["text"]
        h = hashlib.sha256(text.encode()).digest()
        original = row["original"]
        if (
            row["kind"] != "wikipedia-footnote-audit-v1"
            or row["review_state"] != "unreviewed"
            or row["source_id"] != "wikipedia-ja"
            or row["license"]["id"] != "CC-BY-SA-4.0"
            or h.hex() != row["text_sha256"]
            or OMITTED_MARKUP not in original
            or OMITTED_MARKUP in text
            or re.sub(OMITTED_MARKUP + r"(?=[、。])", "", original) != text
        ):
            raise DataError("Invalid proposal or footnote change")
        remaining.setdefault(h, row)
    digest = hashlib.sha256()
    while block := union.read(1024 * 1024):
        digest.update(block)
        if len(block) % 32:
            raise DataError("Truncated research union")
        for h, in struct.iter_unpack("32s", block):
            remaining.pop(h, None)
    if digest.hexdigest() != expected:
        raise DataError("Wrong research union")
    for h in exclude:
        remaining.pop(bytes.fromhex(h), None)
    ordered = sorted(remaining, key=lambda h: hashlib.sha256(seed + h).digest())
    random = [remaining[h] for h in ordered[:count]]
    alerts = []
    for h in ordered[count:]:
        row = remaining[h]
        if SUSPICIOUS.search(row["text"]) or BROKEN_END.search(row["text"]):
            alerts.append(row)
            if len(alerts) == count:
                break
    return dict(available=len(ordered), random=random, alerts=alerts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("union", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--count", type=int, default=250)
    parser.add_argument("--seed", default="footnote-v2")
    parser.add_argument("--exclude", type=Path, help="Earlier pilot JSONL with text_sha256 fields")
    args = parser.parse_args()
    exclude = set()
    if args.exclude:
        with args.exclude.open("rb") as f:
            exclude = {parse_json(line)["text_sha256"] for line in f}
    reader = zstandard.open if args.audit.suffix == ".zst" else open
    with reader(args.audit, "rt", encoding="utf-8") as f, args.union.open("rb") as union:
        result = sample(map(parse_json, f), union, args.sha256, args.count, args.seed.encode(), exclude)
    sys.stdout.buffer.write(canonical_json(result) + b"\n")


if __name__ == "__main__":
    main()
