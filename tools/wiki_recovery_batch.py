"""Reproduce the second Wikipedia recovery screen on opt-in adapter output."""

import hashlib
import re
import struct
from pathlib import Path

from release_screen import japanese_alert, load_holds
from wiki_reading import TOPIC, rank
from wiki_recovery_screen import hold, rejection, risk, samples, selection

from manabi_sentence_db.serialization import DataError, read_json

HERE = Path(__file__).resolve().parent
SOURCE = "wikipedia-ja"


def prior_holds():
    old = read_json(HERE / "wiki_footnote_holds.json")
    ignored = {h for group in old.values() for h in group}
    ignored.update(h for source, h, en in load_holds() if source == SOURCE and en == "-")
    return ignored


def screen(documents, tagger, union, expected, ignored):
    """Keep one representative per text for review, never for final pinning."""
    candidates = {}
    for doc in documents:
        if (doc["language"] != "ja" or doc["license"]["id"] != "CC-BY-SA-4.0"
                or doc.get("source_id", SOURCE) != SOURCE):
            raise DataError("Expected Japanese Wikipedia adapter output")
        skip = TOPIC.search("|".join([doc["title"], *doc["tags"]]))
        for item in doc["sentences"]:
            text = item["text"]
            digest = hashlib.sha256(text.encode()).digest()
            if (item["content_flags"] or digest in candidates or digest.hex() in ignored
                    or hold(text) or rejection(text, tagger) or japanese_alert(SOURCE, text)):
                continue
            candidates[digest] = dict(
                text=text, title=doc["title"], page=doc["native_id"],
                ordinal=item["source_ordinal"], risk=risk(text),
                tier=0 if skip else rank(text, doc["title"], tagger),
            )
    checksum = hashlib.sha256()
    while block := union.read(1024 * 1024):
        checksum.update(block)
        if len(block) % 32:
            raise DataError("Truncated research union")
        for digest, in struct.iter_unpack("32s", block):
            candidates.pop(digest, None)
    if checksum.hexdigest() != expected:
        raise DataError("Wrong research union")
    return {row["text"]: row for row in candidates.values()}


def packets(pool, size, seed):
    random, alerts = samples(pool, size, seed)
    sampled = set(random + alerts)
    reading = sorted(
        (r for t, r in pool.items() if r["tier"] >= 2 and t not in sampled),
        key=lambda r: (-r["tier"], hashlib.sha256(r["text"].encode()).digest()),
    )
    return dict(random=[pool[t] for t in random], risk=[pool[t] for t in alerts], reading=reading)


def finalize(documents, snapshot_id, pool, holds):
    """Fail on drift in either the review or source inputs, before corpus compilation."""
    if (not isinstance(holds, list)
            or any(not isinstance(h, str) or not re.fullmatch("[a-f0-9]{64}", h) for h in holds)
            or len(set(holds)) != len(holds)):
        raise DataError("Expected unique SHA-256 review holds")
    hashes = {hashlib.sha256(t.encode()).hexdigest(): t for t in pool}
    if not hashes.keys() >= set(holds):
        raise DataError("Review holds outside this batch")
    keep = hashes.keys() - set(holds)
    pins = selection(documents, snapshot_id, {hashes[h] for h in keep})
    found = {h for p in pins["examples"].values() for _, h in p["sentences"]}
    if found != keep:
        raise DataError("Missing eligible text on second pass")
    return pins
