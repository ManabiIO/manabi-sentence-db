"""Pinned crowdwritten Japanese spoken pairs, without images or action labels."""

import csv
import hashlib
import io
import re
import stat
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path

from .segments import CONTEXT_BREAK
from .serialization import DataError, canonical_json, read_json, safe_relative, sha256_file
from .text import is_complete_sentence

ROLE = "yahoo-vfd-zip"
REVISION = "5cb774f44d8fa64e288cbb9b8e96c7aa5959ad62"
HOMEPAGE = "https://github.com/yahoojapan/VFD-Dataset"
PREFIX = f"VFD-Dataset-{REVISION}/"
SHA256 = "d8f90ac159383813da5a79ead1883548356cc97f33fef0cd11a2cc0e737b17d3"
ARCHIVE_BYTES = 6576449
TEXT_BYTES = 34569789
ROW_COUNT = 314895
# The actual publisher file uses gf_id, despite gfid in its README.
HEADER = ("utterance", "image_path", "gf_id", "verbal_response", "non_verbal_response")
PUNCTUATED_ONLY = "vfd-punctuated-spoken-pairs-v1"
POLITE_POLICY = "vfd-spoken-pairs-v2"
TRANSFORMATION = "vfd-spoken-pairs-v3"
QUALITY_VERSION = "vfd-example-quality-v2"


def _reviewed_units():
    review = read_json(Path(__file__).with_name("vfd_reviewed_exclusions.json"))
    if (review["schema_version"] != 1 or review["policy"] != QUALITY_VERSION
            or review["archive_sha256"] != SHA256 or review["reviewer"] != "assistant"
            or not review["units"]):
        raise DataError("Unrecognized VFD review inventory")
    # The recorded row locates an example. Match every copy of the exact
    # publisher unit, before splitting, so siblings cannot re-expose it.
    units = {}
    for unit in review["units"]:
        sha = unit["sha256"]
        if (type(unit["row"]) is not int or not 1 <= unit["row"] <= ROW_COUNT
                or unit["field"] not in {"utterance", "verbal_response"}
                or unit["reason"] not in {"vfd-reviewed-wording", "vfd-reviewed-adult-context",
                                          "vfd-reviewed-punctuation"}
                or not re.fullmatch("[a-f0-9]{64}", sha) or sha in units):
            raise DataError("Invalid or duplicate VFD reviewed unit")
        units[sha] = unit["reason"]
    return units


REVIEWED_UNIT_EXCLUSIONS = _reviewed_units()


_POLITE_TURN = re.compile(
    r"[ぁ-ゖァ-ヺー一-鿿々〇0-9０-９]+(?:、[ぁ-ゖァ-ヺー一-鿿々〇0-9０-９]+)*"
    r"(?:です|でした|でしょう|ます|ました|ません(?:でした)?|ましょう)(?:か|ね|よ|よね)?"
)


def is_polite_turn(text):
    """Recognize one unpunctuated spoken unit, never the tail of several units."""
    text = text.strip()
    return 8 <= len(text) <= 64 and _POLITE_TURN.fullmatch(text) is not None


def _selected_fields():
    """Only explicit field positions in the immutable publisher TSV may opt in."""
    selection = read_json(Path(__file__).with_name("vfd_selection.json"))
    roles = ("utterance", "verbal_response")
    if (not isinstance(selection, dict) or selection.get("policy") != TRANSFORMATION
            or selection.get("archive_sha256") != SHA256
            or set(selection) != {"policy", "archive_sha256", *roles}):
        raise DataError("Invalid VFD spoken selection or release")
    selected = set()
    for role in roles:
        positions = selection[role]
        if (not isinstance(positions, list)
                or any(type(i) is not int or not 1 <= i <= ROW_COUNT for i in positions)
                or positions != sorted(set(positions))):
            raise DataError("Invalid VFD field positions")
        selected.update((n, role) for n in positions)
    if not selected:
        raise DataError("Empty VFD spoken selection")
    return selected


def _check_selected_turn(text):
    normalized = unicodedata.normalize("NFC", text.strip())
    if (not 10 <= len(normalized) <= 38 or is_polite_turn(normalized)
            or not re.fullmatch(r"[ぁ-ゖァ-ヺー一-鿿々]+(?:、[ぁ-ゖァ-ヺー一-鿿々]+)?", normalized)
            or assess_reviewed_unit(normalized)):
        raise DataError("Unexpected VFD selected turn")


def assess_reviewed_unit(text):
    """Withhold exact unchanged reviewed units; never correct their text."""
    normalized = unicodedata.normalize("NFC", text.strip())
    return REVIEWED_UNIT_EXCLUSIONS.get(hashlib.sha256(normalized.encode("utf-8")).hexdigest())


def validate_source(source):
    pin = source["acquisition"]
    if (source["id"] != "yahoo-vfd-ja" or source["language"] != "ja"
            or source["homepage"] != HOMEPAGE
            or source["license"] != {"id": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}
            or pin.get("spoken_unit_policy", PUNCTUATED_ONLY)
            not in (PUNCTUATED_ONLY, POLITE_POLICY, TRANSFORMATION)
            or pin.get("revision") != REVISION or pin.get("sha256") != SHA256
            or type(pin.get("size")) is not int or pin["size"] != ARCHIVE_BYTES
            or pin.get("url") != f"https://codeload.github.com/yahoojapan/VFD-Dataset/zip/{REVISION}"):
        raise DataError("VFD requires the reviewed publisher, revision, archive and text license")


def iter_documents(manifest, snapshot_dir, *, stats=None):
    stats = stats if stats is not None else Counter()
    source = manifest["source"]
    validate_source(source)
    policy = source["acquisition"].get("spoken_unit_policy", PUNCTUATED_ONLY)
    include_polite = policy in (POLITE_POLICY, TRANSFORMATION)
    entries = manifest["files"]
    if len(entries) != 1 or entries[0]["role"] != ROLE:
        raise DataError("Expected exactly one VFD publisher ZIP")
    path = safe_relative(snapshot_dir, entries[0]["path"])
    if path.stat().st_size != ARCHIVE_BYTES or sha256_file(path) != SHA256:
        raise DataError("VFD archive checksum or size mismatch")
    selected = _selected_fields() if policy == TRANSFORMATION else set()
    try:
        with zipfile.ZipFile(path) as archive:
            members = archive.infolist()
            expected = {PREFIX + name for name in (
                "README.md", "prepare_data_for_selection_task.py", "vfd.tsv")}
            files = [m for m in members if not m.is_dir()]
            if (len({m.filename for m in members}) != len(members)
                    or {m.filename for m in files} != expected
                    or any(m.is_dir() and m.filename != PREFIX for m in members)
                    or any(m.flag_bits & 1 or stat.S_IFMT(m.external_attr >> 16)
                           not in {0, stat.S_IFREG} for m in files)):
                raise DataError("Invalid VFD regular-file inventory")
            member = archive.getinfo(PREFIX + "vfd.tsv")
            if (member.file_size != TEXT_BYTES
                    or any(m.file_size > 64 * 1024 for m in files if m != member)):
                raise DataError("Invalid VFD member size")
            with archive.open(member) as raw, io.TextIOWrapper(raw, encoding="utf-8", newline="") as stream:
                rows = csv.reader(stream, delimiter="\t", strict=True)
                if next(rows, None) != list(HEADER):
                    raise DataError("Invalid VFD publisher TSV header")
                count = 0
                previous_line = rows.line_num
                for count, values in enumerate(rows, 1):
                    line_start, previous_line = previous_line + 1, rows.line_num
                    if (len(values) != len(HEADER) or any(len(v) > 20000 for v in values)
                            or not values[1].strip() or len(values[1]) > 256
                            or re.fullmatch(r"[0-9]{1,10}", values[2]) is None):
                        raise DataError("Invalid VFD publisher row")
                    if count > ROW_COUNT:
                        raise DataError("VFD publisher row count exceeds reviewed inventory")
                    stats["vfd_rows_seen"] += 1
                    row = dict(zip(HEADER, values, strict=True))
                    items = []
                    for role in ("utterance", "verbal_response"):
                        text = row[role]
                        selected_turn = (count, role) in selected
                        if selected_turn:
                            _check_selected_turn(text)
                        # This is a deliberately narrow text-only subset, not a
                        # claim that punctuation proves completeness/naturalness.
                        # Withheld turns reserve gaps; never join independent rows.
                        if text.strip().lower() in {"", "x"}:
                            stats["rejected:vfd-dummy-unit"] += 1
                            items.append(CONTEXT_BREAK)
                        elif reason := assess_reviewed_unit(text):
                            stats["rejected:" + reason] += 1
                            items.append(CONTEXT_BREAK)
                        else:
                            tags = ["role:" + role.replace("_", "-")]
                            if selected_turn:
                                stats["vfd_selected_spoken_units"] += 1
                                tags.append("form:unpunctuated-selected")
                            elif not is_complete_sentence(text, "ja"):
                                if not include_polite or not is_polite_turn(text):
                                    stats["rejected:vfd-incomplete-unit"] += 1
                                    items.append(CONTEXT_BREAK)
                                    continue
                                stats["vfd_unpunctuated_polite_units"] += 1
                                tags.append("form:unpunctuated-polite")
                            items.append({"native_id": role, "text": text,
                                          "tags": tags,
                                          "content_flags": [], "translations": []})
                    url = f"{HOMEPAGE}/blob/{REVISION}/vfd.tsv#L{line_start}"
                    yield {"native_id": f"row-{count}", "language": "ja",
                        "title": f"VFD · Image-grounded dialogue {count}", "url": url,
                        "license": source["license"], "attribution": source["attribution"],
                        "revision": {"id": REVISION, "url": f"{HOMEPAGE}/tree/{REVISION}"},
                        "authorship": "human", "language_origin": "original_japanese",
                        "content_type": "dialogue", "tags": ["crowdwritten", "visual-dialogue",
                                                               "context:image-not-included"],
                        "source_text_hash": hashlib.sha256(canonical_json(row)).hexdigest(),
                        "sentences": items}
                if count != ROW_COUNT:
                    raise DataError("VFD publisher row count differs from reviewed inventory")
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, UnicodeError, csv.Error) as exc:
        raise DataError("Malformed VFD compressed source or TSV") from exc
