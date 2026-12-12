"""Prioritize Japanese review candidates using previous binary selection decisions.

Input JSONL has text and either a boolean selected (training) or a SHA-256
field text_sha256 or sha256 (queue). Preserve all original queue rows and
metadata in ranked order. An ordering is not an approval or a probability.
"""

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path


def features(text):
    padded = "^" + text + "$"
    return sorted(
        {
            padded[start : start + width]
            for width in range(1, 5)
            for start in range(len(padded) - width + 1)
        }
    )


def digest(row):
    text = row["text"]
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Expected nonempty text")
    key = hashlib.sha256(text.encode()).hexdigest()
    for field in ("text_sha256", "sha256"):
        if field in row and row[field] != key:
            raise ValueError("Text hash mismatch")
    return key


def ranked(decisions, candidates):
    """Return original rows in descending order, breaking ties by exact hash."""
    seen = set()
    total, positive = Counter(), Counter()
    count = 0
    for row in decisions:
        key = digest(row)
        if key in seen or type(row["selected"]) is not bool:
            raise ValueError("Expected unique texts with boolean decisions")
        seen.add(key)
        grams = features(row["text"])
        total.update(grams)
        if row["selected"]:
            positive.update(grams)
            count += 1
    if not 0 < count < len(seen):
        raise ValueError("Need both selected and rejected examples")
    rate = count / len(seen)
    # Shrink rare character sequences toward the overall selection rate.
    weights = {
        gram: math.log((positive[gram] + 8 * rate) / ((n + 8) * rate)) for gram, n in total.items()
    }
    queue = []
    for row in candidates:
        key = digest(row)
        if key in seen:
            raise ValueError("Repeated or previously screened text")
        if "selected" in row or not ("text_sha256" in row or "sha256" in row):
            raise ValueError("Expected undecided candidates with text hashes")
        seen.add(key)
        grams = features(row["text"])
        score = math.fsum(weights.get(g, 0) for g in grams) / math.sqrt(len(grams))
        queue.append((-score, key, row))
    return [row for _, _, row in sorted(queue)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decisions", type=Path)
    parser.add_argument("pending", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    target = args.output.absolute()
    if target.resolve() != target or target.is_symlink():
        parser.error("Expected output without symlinks")
    with args.decisions.open("rb") as decisions, args.pending.open("rb") as pending:
        rows = ranked(map(json.loads, decisions), map(json.loads, pending))
    with target.open("x", encoding="utf-8") as out:
        for row in rows:
            print(json.dumps(row, ensure_ascii=False), file=out)


if __name__ == "__main__":
    main()
