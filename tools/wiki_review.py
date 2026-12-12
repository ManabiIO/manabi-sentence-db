"""Reproducibly sample distinct Japanese texts and route separate anomaly reviews."""

import hashlib
import re
from heapq import heappush, heappushpop

# These are reasons to read an example in context, never automatic corrections.
RULES = {
    "list": re.compile(
        r"次の(?:通り|とおり|よう|[一二三四五六七八九十]|各)|次に挙げ|次のもの|左記|右記|下表|次表|下図|後掲|次節|一覧を参照|を参照のこと|に示す通り"
    ),
    "markup": re.compile(
        r"\{\{|\}\}|\[\[|\]\]|&(?:nbsp|amp|lt|gt);|https?://|<[^>]{1,30}>|[◆■※→↑]|(?:脚注|出典|要出典|画像提供|リンク切れ)"
    ),
    "boundary": re.compile(
        r"^(?:[、，。．・：）】〕]|を[、。]|[はがでにと]、|[はをが](?:含|除|指|示|いう|言う))|(?:[、，：・]|であり|であって|については|に関しては|により|によって|を含むが|であるが|[をはがのとへ])。$"
    ),
    "repetition": re.compile(
        r"(?:をを|にはには|によるによる|であるである|としてとして|によってによって|されているされている|ているている|はは、|、、|[。、]。)"
    ),
    "missing_subject": re.compile(
        r"^(?:日本語で(?:は|も)|日本では|英語では|一般には|現地では|中国語では|別名|略して|和名は|名称は|名前は|日本名は|正式には).{0,35}(?:と呼ばれ|と称さ|とも呼|ともい|といわれ|と訳|と表記|と書|という。|とされる。|とも言|と呼ぶ。)"
    ),
    "reference": re.compile(
        r"同日|同月|両国|両校|同店|同所|同島|同村|同町|同館|翌日|同時期|上述|その後|これら|当該|同作品|先ほど|かかる事情|このため|これにより|前項|同様の理由|後者|前者"
    ),
}


# Keep the initial audit reproducible. These follow-up patterns were found by
# reading both the random sample and high-ranked false negatives.
FOLLOW_UP = {
    "list": re.compile(r"右図|左図|上図|右表|左表|以下の(?:もの|通り|とおり)|当該記事参照"),
    "boundary": re.compile(r"からに至る。$|^と改め、|^ぐらいである。$"),
    "repetition": re.compile(r"はまたは、"),
}


# A numerical upper bound such as 70cm以下のもの doesn't introduce a list.
LIMIT = re.compile(
    r"[0-9０-９一二三四五六七八九十百千万億]+\s*"
    r"(?:[kmcμ]?m|[mk]?g|[m]?l|[％%]|人|歳|年|日|円|個|本|点|キロ|センチ|メートル)?"
    r"以下のもの",
    re.IGNORECASE,
)


MORE_LISTS = re.compile(
    r"以下の(?:[表図](?=[をのにでがは、。])|人物)|つぎの(?:ように|とおり)|次の順序で|各項目を参照"
)

POINTER = re.compile(
    r"次の(?:式で|様な|河川が|数式|方程式)|以下に(?:記す|示す|述べる|掲げる)"
    r"|(?:も|を)参照の事。$|参照のこと。$"
)
LIST_MARKER = re.compile(r"^(?:⇒|[（(][0-9０-９]{1,3}[）)])")


def suspicion(text, *, version=1):
    if version not in (1, 2, 3, 4):
        raise ValueError("Unknown review version")
    if version == 4:
        if LIST_MARKER.search(text):
            return "markup"
        if POINTER.search(text):
            return "list"
    if version >= 3 and MORE_LISTS.search(text):
        return "list"
    if version >= 2:
        for reason, pattern in FOLLOW_UP.items():
            candidate = text
            if version >= 3 and reason == "list" and "以下のもの" in text:
                candidate = LIMIT.sub(" ", text)
            if pattern.search(candidate):
                return reason
    nominal = False
    for reason, pattern in RULES.items():
        match = pattern.search(text)
        if match:
            # A noun ending in の or と need not be a hanging particle.
            if (
                version >= 2
                and reason == "boundary"
                and match.start() > 0
                and text.endswith(("もの。", "こと。"))
            ):
                nominal = True
                continue
            return reason
    if any(
        text.count(left) != text.count(right)
        for left, right in ("（）", "()", "【】", "［］", "[]")
    ):
        return "unbalanced"
    return "nominal" if nominal else None


def priority(seed, digest):
    return hashlib.sha256(seed.encode() + b"\0" + digest).digest()


class Sample:
    """Bottom-k with stable text priorities. Caller supplies a distinct text stream."""

    def __init__(self, seed, size):
        if size < 1:
            raise ValueError("Positive sample size required")
        self.seed = seed
        self.size = size
        self.heap = []

    def add(self, digest, row):
        score = -int.from_bytes(priority(self.seed, digest), "big")
        item = (score, digest, row)
        if len(self.heap) < self.size:
            heappush(self.heap, item)
        elif score > self.heap[0][0]:
            heappushpop(self.heap, item)

    def rows(self):
        return [item[2] for item in sorted(self.heap, reverse=True)]


def build_rows(records, excluded, build_id):
    """Include even flagged or specialist occurrences before deduplication."""
    for doc in records:
        if doc["language"] != "ja" or doc["source_id"] != "wikipedia-ja":
            raise ValueError("Expected Japanese Wikipedia documents")
        for item in doc["sentences"]:
            if bytes.fromhex(item["text_sha256"]) not in excluded:
                yield dict(
                    build_id=build_id,
                    page_id=doc["native_id"],
                    revision_id=doc["revision"]["id"],
                    ordinal=item["ordinal"],
                    occurrence_id=item["id"],
                    text_sha256=item["text_sha256"],
                    text=item["text"],
                    content_flags=item["content_flags"],
                )


def sample_review(rows, *, seed, random_size, per_reason, version=1):
    """Sample once per text. Resolve overlaps in favor of the random arm."""
    random = Sample(seed + "-random-v1", random_size)
    targeted = {key: Sample(seed + "-risk-v1", per_reason) for key in (*RULES, "unbalanced")}
    if version >= 2:
        targeted["nominal"] = Sample(seed + "-risk-v1", per_reason)
    seen = set()
    for row in rows:
        digest = hashlib.sha256(row["text"].encode()).digest()
        if digest.hex() != row["text_sha256"]:
            raise ValueError("Review text hash mismatch")
        if digest in seen:
            continue
        seen.add(digest)
        random.add(digest, row)
        if not row.get("content_flags"):
            reason = suspicion(row["text"], version=version)
            if reason:
                targeted[reason].add(digest, row)
    sample = random.rows()
    used = {row["text_sha256"] for row in sample}
    alerts = [
        dict(row, reason=reason)
        for reason in sorted(targeted)
        for row in targeted[reason].rows()
        if row["text_sha256"] not in used
    ]
    return sample, alerts


def main():
    import argparse
    from pathlib import Path

    import zstandard

    from manabi_sentence_db.serialization import canonical_json, parse_json

    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("queue", nargs="?", type=Path, help="Zstandard JSONL from wiki_reading.py")
    source.add_argument("--build", type=Path, help="Sample the full verified Wikipedia build")
    parser.add_argument(
        "--baseline-list", type=Path, help="Prior ZIP paths, one per line, for --build"
    )
    parser.add_argument("--seed", required=True)
    parser.add_argument("--random-size", type=int, default=500)
    parser.add_argument("--per-reason", type=int, default=150)
    parser.add_argument(
        "--version",
        type=int,
        choices=(1, 2, 3, 4),
        default=1,
        help="Anomaly rules only. Random priorities stay fixed.",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.absolute()
    if output.resolve() != output or output.is_symlink() or output.exists():
        parser.error("Use a fresh directory outside symlinks")
    options = dict(
        seed=args.seed,
        random_size=args.random_size,
        per_reason=args.per_reason,
        version=args.version,
    )
    if args.build:
        from wiki_bucket_yield import baseline_hashes

        from manabi_sentence_db.build import iter_records, verify_build

        excluded = set()
        if args.baseline_list:
            paths = [Path(s) for s in args.baseline_list.read_text().splitlines() if s.strip()]
            if not paths:
                parser.error("Empty baseline list")
            excluded = baseline_hashes(paths)
        catalog = verify_build(args.build)
        records = iter_records(args.build, catalog, "wikipedia-ja")
        rows = build_rows(records, excluded, catalog["build_id"])
        sample, alerts = sample_review(rows, **options)
    else:
        if args.baseline_list:
            parser.error("--baseline-list requires --build")
        with zstandard.open(args.queue, "rt", encoding="utf-8") as f:
            sample, alerts = sample_review((parse_json(line) for line in f), **options)
    output.mkdir()
    for name, rows in (("random", sample), ("alerts", alerts)):
        for suffix, data in (("", rows), ("-text", [row["text"] for row in rows])):
            with (output / f"{name}{suffix}.json").open("xb") as dest:
                dest.write(canonical_json(data) + b"\n")
        print(name, len(rows))


if __name__ == "__main__":
    main()
