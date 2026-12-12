"""Standalone crowdwritten remarks, without the news or summary fields."""

import hashlib
import re
from collections import Counter
from pathlib import Path

from .pinned import read_pinned
from .serialization import DataError, read_json

PROJECT = "yahoojapan/yj-ci-dataset"
HOMEPAGE = f"https://github.com/{PROJECT}"
REVISION = "5419a5be7a06ea37cb4aa99919955f9fed8dc0ae"
TRANSFORMATION = "conversation-initiation-selected-field-2-v1"
TRAIN = "tgt-sep_train.tsv"
ROW_COUNT = 90_000
FILES = {
    "README.md": (3023, "6abeae889c53f30255260726276b2a333194214d7f293a11afd9459cfbf9504b"),
    TRAIN: (14102811, "04279202647a70d276c6a6240e1d23f6d690b78e186a348c3198a05b8c6ef290"),
}


def validate_source(source):
    if (source["id"] != "yahoo-conversation-ja" or source["language"] != "ja"
            or source["homepage"] != HOMEPAGE or source["acquisition"] != {"revision": REVISION}
            or source["license"] != {"id": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}
            or source["attribution"]["url"] != f"{HOMEPAGE}/tree/{REVISION}"
            or "Satoshi Akasaki and Nobuhiro Kaji" not in source["attribution"]["text"]):
        raise DataError("Conversation Initiation requires the pinned revision and CC BY 4.0 credit")


def inventory():
    for name, (size, sha) in FILES.items():
        role = "train" if name == TRAIN else "readme"
        yield dict(path=name, role=f"conversation-{role}", size=size, sha256=sha,
                   url=f"https://raw.githubusercontent.com/{PROJECT}/{REVISION}/{name}")


def iter_documents(manifest, snapshot_dir, *, stats=None):
    stats = stats if stats is not None else Counter()
    source = manifest["source"]
    validate_source(source)
    entries = list(inventory())
    if sorted(manifest["files"], key=lambda e: e["path"]) != sorted(entries, key=lambda e: e["path"]):
        raise DataError("Conversation Initiation inventory differs from the pinned release")
    selection = read_json(Path(__file__).with_name("conversation_initiation_selection.json"))
    rows = selection.get("lines")
    if (selection.get("revision") != REVISION or not isinstance(rows, list) or not rows
            or any(type(i) is not int or not 1 <= i <= ROW_COUNT for i in rows)
            or rows != sorted(set(rows))):
        raise DataError("Invalid Conversation Initiation training line selection")
    wanted = set(rows)
    selected = {}
    for entry in entries:
        data = read_pinned(snapshot_dir, entry)
        if entry["path"] != TRAIN:
            continue
        lines = data.splitlines()
        if len(lines) != ROW_COUNT:
            raise DataError("Conversation Initiation training row count mismatch")
        for index, line in enumerate(lines, start=1):
            fields = line.split(b"\t")
            if len(fields) != 2:
                raise DataError("Expected two Conversation Initiation columns")
            if index not in wanted:
                continue
            text = fields[1].decode("utf-8")
            if not re.fullmatch(r"[一-龥ぁ-ゖァ-ヺー々、]{8,55}。", text) or text in selected:
                raise DataError("Expected a distinct complete conversational field")
            selected[text] = index

    stats["conversation_rows_seen"] += ROW_COUNT
    stats["conversation_rows_unselected"] += ROW_COUNT - len(selected)
    # Adjacent training lines respond to unrelated prompts. Never link them.
    for text, index in selected.items():
        url = f"{HOMEPAGE}/blob/{REVISION}/{TRAIN}#L{index}"
        yield {
            "native_id": f"train:{index}", "language": "ja",
            "title": f"Conversation Initiation · train {index}",
            "url": url, "revision": {"id": REVISION, "url": url},
            "license": source["license"], "attribution": source["attribution"],
            "authorship": "human", "language_origin": "original_japanese",
            "source_text_hash": hashlib.sha256(text.encode()).hexdigest(),
            "content_type": "conversation-starter",
            "tags": ["crowdwritten", "news-prompted", "split:train"],
            "sentences": [{"native_id": "field:2", "text": text, "generation": {"kind": "human"},
                           "tags": ["conversation-starter"], "translations": []}],
        }
