"""Offline audit of Japanese Wikipedia prose withheld for inline footnotes.

Never write to a corpus. Compare both renderings and return only exact deletions
of unresolved markers at unchanged source ordinals. Callers retain page IDs,
revisions, source digests and history links alongside any proposed examples.
"""

import argparse
import hashlib
import re
import sys
from pathlib import Path
from urllib.parse import quote, urlencode

import mwparserfromhell
from mwparserfromhell import nodes

from manabi_sentence_db.serialization import canonical_json
from manabi_sentence_db.snapshot import verify_snapshot
from manabi_sentence_db.text import OMITTED_MARKUP, assess_sentence
from manabi_sentence_db.wikimedia import (
    MAX_WIKITEXT_CHARACTERS,
    _extract_prose_items,
    _snapshot_path,
    _xml_pages,
)
from manabi_sentence_db.wikipedia_quality import assess_wikipedia_sentence

POSSIBLE = re.compile(r"\{\{\s*(?:[Ss]fn|[Rr])\s*\|[^{}\n]{1,256}\}\}[、。]")
_VALUE = re.compile(r"[\w .,'’・:：、－–—-]{1,100}")
_END = re.compile(r"[ぁ-ゖァ-ヺー一-龥々0-9０-９）)]\Z")


def _footnote(node):
    if not isinstance(node, nodes.Template) or len(str(node)) > 260:
        return False
    name = str(node.name).strip()
    if name not in {"r", "R", "sfn", "Sfn"} or not node.params:
        return False
    keys = set()
    for param in node.params:
        value = str(param.value)
        if not value.strip() or not _VALUE.fullmatch(value):
            return False
        key = str(param.name).strip()
        if key in keys:
            return False
        keys.add(key)
        if param.showkey and key not in {"p", "pp", "loc"}:
            return False
    # R/ref can append visible page numbers. Accept one unnamed reference only.
    if name in {"r", "R"}:
        return keys == {"1"}
    return "1" in keys and len(keys) <= 6 and not {"p", "pp"} <= keys


def recover(text):
    """Return (ordinal, original marked prose, proposed text) for source review."""
    if len(text) > MAX_WIKITEXT_CHARACTERS or not POSSIBLE.search(text) or OMITTED_MARKUP in text:
        return []
    code = mwparserfromhell.parse(text)
    edits = []
    for i, node in enumerate(code.nodes):
        if i == 0 or i + 1 == len(code.nodes) or not _footnote(node):
            continue
        before, after = code.nodes[i - 1], code.nodes[i + 1]
        if (
            isinstance(before, nodes.Text) and _END.search(str(before))
            and isinstance(after, nodes.Text) and str(after).startswith(("、", "。"))
        ):
            edits.append(i)
    if not edits:
        return []
    # Never splice raw wikitext or strip arbitrary templates. A ref node has
    # existing renderer semantics, and no text can cross the punctuation.
    for i in edits:
        code.nodes[i] = nodes.Tag(tag="ref", self_closing=True)
    old, tags = _extract_prose_items(text, "ja")
    new, revised_tags = _extract_prose_items(str(code), "ja")
    if tags != revised_tags or len(old) != len(new):
        return []
    result = []
    for (i, original), (j, sentence) in zip(old, new, strict=True):
        if i != j:
            return []
        if original == sentence:
            continue
        if original.replace(OMITTED_MARKUP, "") != sentence:
            return []
        valid, flags, _ = assess_sentence(sentence)
        if valid and not flags and assess_wikipedia_sentence(sentence) == (None, []):
            result.append((i, original, sentence))
    return result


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
