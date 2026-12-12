"""Report similar Japanese examples for review, retaining original packet indices."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path

from manabi_sentence_db.serialization import canonical_json, parse_json


def bigrams(text):
    if not isinstance(text, str):
        raise ValueError("Expected text")
    clean = text.replace("、", "").replace("。", "")
    if len(clean) < 2:
        raise ValueError("Expected at least two characters after punctuation removal")
    return set(zip(clean, clean[1:]))


def overlaps(previous, candidates, threshold=0.55):
    """Yield all Dice matches against prior examples and earlier candidate rows."""
    if not 0 < threshold <= 1:
        raise ValueError("Threshold must be in (0, 1]")
    index = defaultdict(list)
    sizes = {}
    for group, texts in (("prior", previous), ("candidate", candidates)):
        if not isinstance(texts, list):
            raise ValueError("Expected a JSON array of sentence texts")
        for i, text in enumerate(texts):
            grams = bigrams(text)
            if group == "candidate":
                shared = Counter(key for gram in grams for key in index[gram])
                for key, count in sorted(shared.items()):
                    score = 2 * count / (len(grams) + sizes[key])
                    if score >= threshold:
                        yield dict(candidate=i, against=key[0], index=key[1], dice=score)
            key = (group, i)
            sizes[key] = len(grams)
            for gram in grams:
                index[gram].append(key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prior", type=Path, help="Earlier JSON array of Japanese strings")
    parser.add_argument("candidates", type=Path, help="New JSON array of Japanese strings")
    parser.add_argument("--threshold", type=float, default=0.55)
    args = parser.parse_args()
    prior = parse_json(args.prior.read_bytes())
    candidates = parse_json(args.candidates.read_bytes())
    for pair in overlaps(prior, candidates, args.threshold):
        print(canonical_json(pair).decode())


if __name__ == "__main__":
    main()
