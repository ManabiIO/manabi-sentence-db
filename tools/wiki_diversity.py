"""Build a diverse Japanese review packet without changing corpus records."""

import argparse
import hashlib
import re
import unicodedata
from collections import Counter
from pathlib import Path

import zstandard
from wiki_review import priority, suspicion

from manabi_sentence_db.serialization import canonical_json, parse_json

# Mask only the topic of an explicit Japanese sentence. A long shared tail
# across different pages is often a repeated gazetteer or biography pattern.
TOPIC = re.compile(r"^[^、。はが]{2,20}?(では|には|は|が)(.{10,}。)$")
NUMBER = re.compile(r"[0-9]+(?:[.,][0-9]+)*")
# These topics recur in species and location profiles without naming the
# subject. Limit each to one review slot, even if the predicate differs.
PROFILE = re.compile(
    r"^(食性|主な餌|餌|性格|運動量|主な繁殖期|繁殖期|降水量|降水|降雨|雨量|降雪)"
    r"(?:は|が|の大半は|のほとんどは)"
)
EVERYDAY = re.compile(
    r"朝食|夕食|ご飯|食べ|料理|作り方|果物|野菜|お茶|洗濯|家族|友達|子ども|"
    r"子供|手紙|買い物|財布|旅行|出かけ|散歩|歩く|泳ぐ|遊ぶ|眠る|起きる|"
    r"着る|読む|読書|話す|会話|練習|勉強|暮らし|季節|天気|雨が|雪が|風が|"
    r"春に|夏に|秋に|冬に|春の|夏の|秋の|冬の|香り|甘い|冷たい|温かい|柔らか"
)


def family(text, *, limit_profiles=False):
    normalized = unicodedata.normalize("NFKC", text)
    if limit_profiles and (profile := PROFILE.match(normalized)):
        return "profile:" + profile[1]
    match = TOPIC.fullmatch(normalized)
    if match:
        normalized = "□" + match[1] + match[2]
    return NUMBER.sub("#", normalized)


def review_packet(rows, *, seed, size, excluded=(), limit_profiles=False):
    """Return provenance rows and counts. Require unique text in the input queue."""
    if size <= 0:
        raise ValueError("Expected a positive packet size")
    seen = set()
    candidates = []
    counts = Counter()
    for row in rows:
        text = row["text"]
        digest = hashlib.sha256(text.encode()).digest()
        if digest.hex() != row["text_sha256"]:
            raise ValueError("Text hash mismatch")
        if digest in seen:
            raise ValueError("Duplicate text in ranked queue")
        seen.add(digest)
        counts["input"] += 1
        if row["text_sha256"] in excluded:
            counts["previously_selected"] += 1
        elif row.get("content_flags") or suspicion(text, version=4):
            counts["needs_context"] += 1
        else:
            score = (not EVERYDAY.search(text), len(text) > 40, -row["tier"])
            candidates.append((score, priority(seed, digest), row))

    pages, patterns, packet = set(), set(), []
    for _, _, row in sorted(candidates):
        pattern = family(row["text"], limit_profiles=limit_profiles)
        page = row["page_id"]
        if page in pages:
            counts["repeated_page"] += 1
        elif pattern in patterns:
            counts["repeated_pattern"] += 1
        else:
            pages.add(page)
            patterns.add(pattern)
            packet.append(row)
            if len(packet) == size:
                break
    counts["selected_for_review"] = len(packet)
    counts["not_reached"] = counts["input"] - sum(v for k, v in counts.items() if k != "input")
    return packet, dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("queue", type=Path, help="Distinct JSONL rows from wiki_reading.py")
    parser.add_argument("--size", type=int, default=500)
    parser.add_argument("--seed", required=True)
    parser.add_argument(
        "--limit-profiles", action="store_true", help="Cap repeated generic topics per packet"
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.absolute()
    if output.resolve() != output or output.is_symlink() or output.exists():
        parser.error("Expected a fresh directory without symlinks")
    with zstandard.open(args.queue, "rt", encoding="utf-8") as stream:
        packet, counts = review_packet(
            (parse_json(line) for line in stream),
            seed=args.seed,
            size=args.size,
            limit_profiles=args.limit_profiles,
        )
    output.mkdir()
    for name, value in (
        ("review", packet),
        ("blind", [r["text"] for r in packet]),
        ("counts", counts),
    ):
        with (output / (name + ".json")).open("xb") as f:
            f.write(canonical_json(value) + b"\n")
    print(counts)


if __name__ == "__main__":
    main()
