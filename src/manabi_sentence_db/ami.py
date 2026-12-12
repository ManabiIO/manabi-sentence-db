"""Selected human translations from the AMI Meeting Parallel Corpus."""

from collections import Counter
from pathlib import Path

from .pinned import read_pinned
from .serialization import DataError, digest_json, parse_json, read_json
from .text import sentence_spans

PROJECT = "tsuruoka-lab/AMI-Meeting-Parallel-Corpus"
HOMEPAGE = f"https://github.com/{PROJECT}"
REVISION = "3f72877bf50b8ca83df79eb8d729e2dd5d79bea5"
TRANSFORMATION = "ami-selected-meeting-turns-v1"
# Pin the entire inventory, including both rights notices. A selection is valid
# only for these exact bytes, even when a replacement snapshot is self-consistent.
FILES = {
    "LICENSE.md": (18650, "7e7170e3cebf88a9f60c7b8421418323c09304da1af4d5e90f4da1dc1c8a2661"),
    "README.md": (3039, "24e5a2902ee2fc77cb834a5a53dac0dbf3a5ef72d1a5abf456cf44ae91050f8e"),
    "train.json": (5616837, "425625c2e432089902abd80b4768a734e7bcdd545167caa65572f908d5803a3d"),
    "dev.json": (546524, "db46bbbc0847fab65d3b452050d51139ee2ea274587b044be64ba94940942b9d"),
    "test.json": (554417, "bfd73fb7fee5b8ee12aa368a3e4149372ff0573975aee4d0a42cd81055d691af"),
}
SPLITS = {"train": (30, 20000), "dev": (5, 2000), "test": (5, 2000)}


def validate_source(source):
    if (source["id"] != "ami-meeting-ja" or source["language"] != "ja"
            or source["homepage"] != HOMEPAGE or source["acquisition"].get("revision") != REVISION
            or source["license"] != {"id": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}
            or source["attribution"]["url"] != f"{HOMEPAGE}/tree/{REVISION}"):
        raise DataError("AMI requires the reviewed release and CC BY 4.0 attribution")


def inventory():
    for name, (size, sha) in FILES.items():
        yield dict(path=name, role=f"ami-{Path(name).stem.lower()}", size=size, sha256=sha,
                   url=f"https://raw.githubusercontent.com/{PROJECT}/{REVISION}/{name}")


def _pair(source, url, turn):
    no = turn["no"]
    ja, en = turn["ja_sentence"], turn["en_sentence"]
    if (not isinstance(ja, str) or not isinstance(en, str) or not en.strip()
            or len(sentence_spans(ja)) != 1):
        raise DataError("Selected AMI turn must contain one Japanese sentence and its English")
    return {
        "native_id": str(no),
        "source_ordinal": no - 1,
        "source_range": {"unit": "utterance", "start": no - 1, "end": no},
        "text": ja,
        "tags": ["translation:from-english", "english:original-source"],
        "generation": {"kind": "human"},
        "translations": [{
            "native_id": f"{no}:en-original", "language": "en", "text": en,
            "license": source["license"], "attribution": source["attribution"],
            "source_url": url, "alignment": "human",
        }],
    }


def iter_documents(manifest, snapshot_dir, *, stats=None):
    stats = stats if stats is not None else Counter()
    source = manifest["source"]
    validate_source(source)
    entries = list(inventory())
    if sorted(manifest["files"], key=lambda e: e["path"]) != sorted(entries, key=lambda e: e["path"]):
        raise DataError("AMI snapshot differs from the reviewed file inventory")
    selection = read_json(Path(__file__).with_name("ami_selection.json"))
    if selection["revision"] != REVISION or set(selection["turns"]) != set(SPLITS):
        raise DataError("AMI selection does not match the reviewed revision and splits")
    meetings = set()
    documents = []
    # Validate the complete selection before yielding even a limited sample.
    for entry in entries:
        data = read_pinned(snapshot_dir, entry)
        if not entry["path"].endswith(".json"):
            continue
        split = Path(entry["path"]).stem
        selected = selection["turns"][split]
        rows = parse_json(data)
        if (len(rows), sum(len(m["conversation"]) for m in rows)) != SPLITS[split]:
            raise DataError("AMI meeting or turn count mismatch")
        if not selected.keys() <= {m["id"] for m in rows}:
            raise DataError("Selected AMI meeting is missing from this split")
        url = f"{HOMEPAGE}/blob/{REVISION}/{entry['path']}"
        for meeting in rows:
            identity = meeting["id"]
            if identity in meetings or meeting["original_language"] != "en":
                raise DataError("Duplicate AMI meeting or unexpected language direction")
            meetings.add(identity)
            turns = meeting["conversation"]
            numbers = [t["no"] for t in turns]
            if any(type(n) is not int or n < 1 for n in numbers) or numbers != sorted(set(numbers)):
                raise DataError("AMI turn numbers must be positive and strictly increasing")
            wanted = selected.get(identity, [])
            if (any(type(n) is not int for n in wanted) or wanted != sorted(set(wanted))
                    or not set(wanted) <= set(numbers)):
                raise DataError("Unknown, unordered or duplicate AMI selection")
            stats["ami_pairs_seen"] += len(turns)
            stats["ami_pairs_unselected"] += len(turns) - len(wanted)
            if not wanted:
                continue
            documents.append({
                "native_id": identity, "language": "ja", "title": f"AMI · {identity}",
                "url": url, "revision": {"id": REVISION, "url": url},
                "license": source["license"], "attribution": source["attribution"],
                "source_text_hash": digest_json(meeting),
                "authorship": "human", "language_origin": "human_translation",
                "content_type": "dialogue",
                "tags": ["meeting", f"split:{split}", "translation:from-english",
                         "english:original-source"],
                "sentences": [_pair(source, url, t) for t in turns if t["no"] in wanted],
            })
    yield from documents
