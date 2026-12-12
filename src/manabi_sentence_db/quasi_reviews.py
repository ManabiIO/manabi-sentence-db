"""Human-written simulated reviews, selected by stable document and unit."""

import re
from collections import Counter
from pathlib import Path

from .pinned import read_pinned
from .segments import CONTEXT_BREAK
from .serialization import DataError, digest_json, parse_json, read_json
from .text import sentence_spans

PROJECT = "megagonlabs/quasi_japanese_reviews"
HOMEPAGE = f"https://github.com/{PROJECT}"
REVISION = "2a69131592b85d30b33ebb99860b101e9f3c8d27"
TRANSFORMATION = "quasi-reviews-selected-units-v1"
FILES = {
    "LICENSE.txt": (18657, "9ba9550ad48438d0836ddab3da480b3b69ffa0aac7b7878b5a0039e7ab429411"),
    "README.md": (2437, "2dafed9738a8cd24235c7029b3ecc43f37ccf0b6d7e88579cd43526e7ebc8da1"),
    "data/vanilla/hotel/quasi_hotel.VanillaUtterance.jsonl":
        (672239, "d48a6af39767dddd3edf2b279c0786d0550a616f86ff17d57f2594600adf2328"),
    "data/vanilla/spot/quasi_spot.VanillaUtterance.jsonl":
        (319157, "322c8e0a34a7b1334bb6e03d2a61d9a1ee629ad5a79bb7b83b4e4559a8e8b7b5"),
}


def validate_source(source):
    if (source["id"] != "quasi-reviews-ja" or source["language"] != "ja"
            or source["homepage"] != HOMEPAGE or source["acquisition"].get("revision") != REVISION
            or source["license"] != {"id": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}
            or source["attribution"]["url"] != f"{HOMEPAGE}/tree/{REVISION}"
            or "Yuta Hayashibe" not in source["attribution"]["text"]):
        raise DataError("Quasi Japanese Reviews requires the pinned release and CC BY 4.0 credit")


def inventory():
    for remote, (size, sha) in FILES.items():
        path = Path(remote)
        role = path.parent.name if path.suffix == ".jsonl" else path.stem.lower()
        yield dict(path=path.name, role=f"quasi-{role}", size=size, sha256=sha,
                   url=f"https://raw.githubusercontent.com/{PROJECT}/{REVISION}/{remote}")


def _unit(utterance, index):
    text = utterance["text"]
    if (utterance["name"] != "user" or not isinstance(text, str)
            or not re.fullmatch(r"[一-龥ぁ-ゖァ-ヺー々、０-９0-9]{10,54}。", text)
            or len(sentence_spans(text)) != 1):
        raise DataError("Expected one complete, unmasked Japanese review sentence")
    return {
        "native_id": str(index), "text": text, "generation": {"kind": "human"},
        "source_range": {"unit": "utterance", "start": index, "end": index + 1},
        "tags": ["simulated-review"],
    }


def iter_documents(manifest, snapshot_dir, *, stats=None):
    stats = stats if stats is not None else Counter()
    source = manifest["source"]
    validate_source(source)
    entries = list(inventory())
    if sorted(manifest["files"], key=lambda e: e["path"]) != sorted(entries, key=lambda e: e["path"]):
        raise DataError("Quasi Japanese Reviews snapshot differs from pinned inventory")
    selection = read_json(Path(__file__).with_name("quasi_reviews_selection.json"))
    if (selection.get("revision") != REVISION or not isinstance(selection.get("units"), dict)
            or not selection["units"]):
        raise DataError("Invalid Quasi Japanese Reviews selection or revision")
    selected = selection["units"]
    seen = set()
    documents = []
    for entry in entries:
        data = read_pinned(snapshot_dir, entry)
        if not entry["path"].endswith(".jsonl"):
            continue
        category = entry["role"].removeprefix("quasi-")
        remote = f"data/vanilla/{category}/{entry['path']}"
        for line, raw in enumerate(data.splitlines(), start=1):
            row = parse_json(raw)
            # The transposition in 'reviwes' is part of the publisher's key.
            identity = row["docid"]["id"]
            if (not re.fullmatch(rf"quasi_japanese_reviwes\.{category}\.[0-9]{{5}}", identity)
                    or identity in seen or row["purpose"] not in {"train", "dev", "test"}):
                raise DataError("Duplicate or invalid review identity, category or split")
            seen.add(identity)
            units = row["utterances"]
            stats["review_units_seen"] += len(units)
            if identity not in selected:
                stats["review_units_unselected"] += len(units)
                continue
            wanted = selected[identity]
            if (not isinstance(wanted, list) or not wanted
                    or any(type(i) is not int or not 0 <= i < len(units) for i in wanted)
                    or wanted != sorted(set(wanted))):
                raise DataError("Invalid, unordered or duplicate selected review unit")
            stats["review_units_unselected"] += len(units) - len(wanted)
            url = f"{HOMEPAGE}/blob/{REVISION}/{remote}#L{line}"
            documents.append({
                "native_id": identity, "language": "ja", "title": f"Quasi Japanese Reviews · {identity}",
                "url": url, "revision": {"id": REVISION, "url": url},
                "license": source["license"], "attribution": source["attribution"],
                "source_text_hash": digest_json(row), "authorship": "human",
                "language_origin": "original_japanese", "content_type": "simulated-review",
                "tags": ["simulated-review", f"topic:{category}", f"split:{row['purpose']}"],
                "sentences": [_unit(unit, i) if i in wanted else CONTEXT_BREAK
                              for i, unit in enumerate(units)],
            })
    if selected.keys() - seen:
        raise DataError("Selected review document absent from pinned release")
    yield from documents
