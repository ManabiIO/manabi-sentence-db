"""Snapshot-bound Wikimedia page selection, optionally narrowed to exact examples."""

import re

from .serialization import DataError

EXAMPLE_TRANSFORMATION = "wikimedia-exact-examples-v1"


def validate_selection(value: dict, snapshots: list[dict]) -> frozenset[str]:
    version = value.get("schema_version") if isinstance(value, dict) else None
    if type(version) is not int or version not in {1, 2, 3}:
        raise DataError("Unsupported document selection schema")
    keys = {"schema_version", "source_id", "snapshot_id", "page_ids"}
    if version in {2, 3}:
        keys.add("examples")
    if version == 3:
        keys.add("extraction")
    if set(value) != keys:
        raise DataError("Unexpected or missing document selection fields")
    matches = [m for m in snapshots if m["source_id"] == value["source_id"]]
    if len(matches) != 1 or matches[0]["snapshot_id"] != value["snapshot_id"]:
        raise DataError("Document selection must match one input source and snapshot")
    if matches[0]["source"]["adapter"] != "wikimedia":
        raise DataError("Document selection supports Wikimedia snapshots only")
    if version == 3:
        from .wikipedia_footnotes import TRANSFORMATION

        source = matches[0]["source"]
        if (value["extraction"] != TRANSFORMATION or value["source_id"] != "wikipedia-ja"
                or source["language"] != "ja" or source["license"]["id"] != "CC-BY-SA-4.0"
                or source.get("acquisition", {}).get("wiki_id") != "jawiki"):
            raise DataError("Unknown extraction or incompatible Wikipedia source")
    ids = value["page_ids"]
    if not isinstance(ids, list) or not ids or any(
        not isinstance(item, str) or re.fullmatch(r"[1-9][0-9]*", item) is None
        for item in ids
    ):
        raise DataError("Document selection requires a nonempty list of positive page-ID strings")
    if len(set(ids)) != len(ids):
        raise DataError("Duplicate document selection page ID")
    if version in {2, 3}:
        examples = value["examples"]
        if not isinstance(examples, dict) or set(examples) != set(ids):
            raise DataError("Exact examples must cover precisely the selected Wikimedia pages")
        for page in examples.values():
            if (not isinstance(page, dict) or set(page) != {"revision_id", "sentences"}
                    or not isinstance(page["revision_id"], str)
                    or not re.fullmatch(r"[1-9][0-9]*", page["revision_id"])
                    or not isinstance(page["sentences"], list) or not page["sentences"]):
                raise DataError("Expected a Wikimedia revision and nonempty sentence pins")
            previous = -1
            for pair in page["sentences"]:
                if (not isinstance(pair, list) or len(pair) != 2
                        or type(pair[0]) is not int or pair[0] <= previous
                        or not isinstance(pair[1], str) or not re.fullmatch("[0-9a-f]{64}", pair[1])):
                    raise DataError("Expected strictly increasing source ordinals and SHA-256 pins")
                previous = pair[0]
    return frozenset(ids)


def check_examples(record, page):
    if (record.get("revision", {}).get("id") != page["revision_id"]
            or EXAMPLE_TRANSFORMATION not in record["transformations"]
            or [[s["ordinal"], s["text_sha256"]] for s in record["sentences"]] != page["sentences"]):
        raise DataError(f"Wikimedia example revision, ordinal or text mismatch: {record['native_id']}")


def select_examples(record, page, stats):
    # Filter after canonicalization. A repeated sentence must retain the same
    # occurrence ID as in the full article, even if the earlier copy is omitted.
    wanted = {ordinal for ordinal, _ in page["sentences"]}
    original = record["sentences"]
    record["sentences"] = [s for s in original if s["ordinal"] in wanted]
    record["transformations"].append(EXAMPLE_TRANSFORMATION)
    check_examples(record, page)
    omitted = len(original) - len(record["sentences"])
    stats["wikimedia_sentences_unselected"] += omitted
    stats["sentences"] -= omitted
