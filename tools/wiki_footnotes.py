"""Offline audit of Japanese Wikipedia prose withheld for inline footnotes.

Never write to a corpus. Compare both renderings and return only exact deletions
of unresolved markers at unchanged source ordinals. Callers retain page IDs,
revisions, source digests and history links alongside any proposed examples.
"""

import argparse
import hashlib
import sys
from pathlib import Path
from urllib.parse import quote, urlencode

from manabi_sentence_db.serialization import canonical_json
from manabi_sentence_db.snapshot import verify_snapshot
from manabi_sentence_db.wikimedia import _snapshot_path, _xml_pages
from manabi_sentence_db.wikipedia_footnotes import POSSIBLE as POSSIBLE
from manabi_sentence_db.wikipedia_footnotes import recover


def proposals(page, manifest):
    """Emit review evidence, keeping the original revision and contributor links."""
    source = manifest["source"]
    if (
        source["id"] != "wikipedia-ja"
        or source["language"] != "ja"
        or source["license"]["id"] != "CC-BY-SA-4.0"
    ):
        raise ValueError("Expected Japanese Wikipedia with CC BY-SA 4.0 attribution")
    if not page["title"] or not page["revision_id"].isdecimal() or not page["native_id"].isdecimal():
        return
    base = "https://ja.wikipedia.org/"
    title = page["title"]
    history = base + "w/index.php?" + urlencode({"title": title, "action": "history"})
    for ordinal, original, text in recover(page["text"]):
        yield {
            "kind": "wikipedia-footnote-audit-v1",
            "review_state": "unreviewed",
            "snapshot_id": manifest["snapshot_id"],
            "source_id": source["id"],
            "title": title,
            "native_id": page["native_id"],
            "url": base + "wiki/" + quote(title.replace(" ", "_"), safe="()"),
            "revision": {
                "id": page["revision_id"],
                "timestamp": page["timestamp"],
                "url": base + "w/index.php?oldid=" + page["revision_id"],
                "history_url": history,
            },
            "license": source["license"],
            "attribution": {
                "text": f"{title} — {source['title']} contributors; see revision history",
                "url": history,
            },
            "transformation": "Remove recognized inline footnotes before Japanese punctuation",
            "ordinal": ordinal,
            "original": original,
            "text": text,
            "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--page-id", type=int, action="append")
    args = parser.parse_args()
    manifest = verify_snapshot(args.manifest)
    inputs = [f["path"] for f in manifest["files"] if f["role"] == "mediawiki-xml"]
    if not inputs or manifest["source_id"] != "wikipedia-ja":
        parser.error("Supply a Japanese Wikipedia XML snapshot")
    requested = set(map(str, args.page_id or ()))
    missing = requested.copy()
    for relative in inputs:
        for page in _xml_pages(_snapshot_path(args.manifest.parent, relative)):
            if requested and page["native_id"] not in requested:
                continue
            missing.discard(page["native_id"])
            for row in proposals(page, manifest):
                sys.stdout.buffer.write(canonical_json(row) + b"\n")
    if missing:
        parser.error(f"Missing {len(missing)} requested pages. Discard partial output.")


if __name__ == "__main__":
    main()
