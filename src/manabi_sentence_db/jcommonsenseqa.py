"""Question-only selection from the Japanese JGLUE training split."""

import hashlib
from collections import Counter
from pathlib import Path

from .pinned import read_pinned
from .serialization import DataError, parse_json, read_json

REVISION = "6f071c09316baae89c3d083a90985b4b1cb9968c"
HOMEPAGE = "https://github.com/yahoojapan/JGLUE"
TRANSFORMATION = "jcommonsenseqa-selected-questions-v1"
TRAIN = "datasets/jcommonsenseqa-v1.3/train-v1.3.json"
ROW_COUNT = 8939
FILES = {
    "README.md": (15237, "074910f88e26330a24c9a54285300a01a14103b8a4f9a97468bdc11e70e27a61"),
    "LICENSE": (20138, "3b2890eacd851373001c4a14623458e3adaf1b1967939aa9c38a318e28d61c00"),
    TRAIN: (1879961, "9b55fae5ecb3aedd6f8ce5bc09196c3b629864668ec6c18eee4d65c0aa48229e"),
}


def validate_source(source):
    if (source["id"] != "jcommonsenseqa-ja" or source["language"] != "ja"
            or source["homepage"] != HOMEPAGE
            or source["acquisition"] != {"revision": REVISION, "version": "1.3"}
            or source["license"] != {"id": "CC-BY-SA-4.0", "url": "https://creativecommons.org/licenses/by-sa/4.0/"}
            or source["attribution"]["url"] != f"{HOMEPAGE}/tree/{REVISION}"):
        raise DataError("JCommonsenseQA requires the reviewed release and CC BY-SA 4.0 credit")


def inventory():
    for name, (size, sha) in FILES.items():
        yield dict(path="jcommonsenseqa-v1.3-train-v1.3.json" if name == TRAIN else name,
                   role="jcommonsenseqa-" + ("train" if name == TRAIN else Path(name).stem.lower()),
                   size=size, sha256=sha,
                   url=f"https://raw.githubusercontent.com/yahoojapan/JGLUE/{REVISION}/{name}")


def iter_documents(manifest, snapshot_dir, *, stats=None):
    stats = stats if stats is not None else Counter()
    source = manifest["source"]
    validate_source(source)
    entries = list(inventory())
    if sorted(manifest["files"], key=lambda e: e["path"]) != sorted(entries, key=lambda e: e["path"]):
        raise DataError("JCommonsenseQA file inventory differs from the reviewed release")
    selection = read_json(Path(__file__).with_name("jcommonsenseqa_selection.json"))
    ids = selection["train_q_ids"]
    if (selection["revision"] != REVISION or not ids
            or any(type(i) is not int or not 0 <= i < ROW_COUNT for i in ids)
            or ids != sorted(set(ids))):
        raise DataError("Invalid JCommonsenseQA question selection")
    wanted = set(ids)
    questions = []
    for entry in entries:
        data = read_pinned(snapshot_dir, entry)
        if entry["role"] != "jcommonsenseqa-train":
            continue
        lines = data.splitlines()
        if len(lines) != ROW_COUNT:
            raise DataError("JCommonsenseQA training row count mismatch")
        for index, line in enumerate(lines):
            row = parse_json(line)
            if type(row.get("q_id")) is not int or row["q_id"] != index:
                raise DataError("JCommonsenseQA training question ID mismatch")
            if index in wanted:
                text = row["question"]
                if not isinstance(text, str) or not text.endswith(("?", "？")):
                    raise DataError("Incomplete selected JCommonsenseQA question")
                questions.append((index, text))
    stats["jcommonsenseqa_questions_seen"] += ROW_COUNT
    stats["jcommonsenseqa_unselected"] += ROW_COUNT - len(questions)
    for index, text in questions:
        url = f"{HOMEPAGE}/blob/{REVISION}/{TRAIN}#L{index + 1}"
        identity = f"train:{index}"
        yield {
            "native_id": identity, "language": "ja",
            "title": f"JCommonsenseQA · train {index}", "url": url,
            "revision": {"id": REVISION, "url": url},
            "license": source["license"], "attribution": source["attribution"],
            "source_text_hash": hashlib.sha256(text.encode()).hexdigest(),
            "authorship": "human", "language_origin": "original_japanese",
            "content_type": "question", "tags": ["question-answering", "split:train"],
            "sentences": [{"native_id": str(index), "text": text, "translations": []}],
        }
