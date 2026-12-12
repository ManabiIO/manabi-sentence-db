"""Standalone Japanese questions from Yahoo Japan's Visual Genome annotations."""

import hashlib
import io
import re
import zipfile
from collections import Counter
from pathlib import Path

from .json_stream import array_values
from .pinned import read_pinned
from .serialization import DataError, read_json

PROJECT = "yahoojapan/ja-vg-vqa"
HOMEPAGE = f"https://github.com/{PROJECT}"
REVISION = "9a19236618563ca9b08d9f1e5cfa8b2869714063"
TRANSFORMATION = "visual-genome-selected-question-v1"
MEMBER = "question_answers.json"
MEMBER_SIZE = 229_708_444
ARCHIVE = MEMBER + ".zip"
FILES = {
    "README.md": (1341, "253ae71b9fd37a8f6134f91dc5483d019c11b76d5479376a65d772e5794f7154"),
    ARCHIVE: (19074701, "3d4c9235646704f8622adf5f00c7322637294bb780714448909323d0f454b5f1"),
}
FIRST_ID = 10_000_000
GROUP_COUNT = 99_208
GROUP_SIZE = 8


def validate_source(source):
    if (source["id"] != "yahoo-visual-genome-ja" or source["language"] != "ja"
            or source["adapter"] != "visual-genome" or source["homepage"] != HOMEPAGE
            or source["acquisition"] != {"revision": REVISION}
            or source["license"] != {"id": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}
            or f"{HOMEPAGE}/blob/{REVISION}/README.md#license" not in source["license_evidence"]
            or source["attribution"]["url"] != f"{HOMEPAGE}/tree/{REVISION}"
            or "Nobuyuki Shimizu, Na Rong and Takashi Miyazaki" not in source["attribution"]["text"]
            or "Yahoo Japan Corporation and contributing crowdworkers" not in source["attribution"]["text"]):
        raise DataError("Japanese Visual Genome requires the pinned release and CC BY 4.0 credit")


def inventory():
    for name, (size, sha) in FILES.items():
        role = "annotations" if name == ARCHIVE else "readme"
        yield dict(path=name, role=f"visual-genome-{role}", size=size, sha256=sha,
                   url=f"https://raw.githubusercontent.com/{PROJECT}/{REVISION}/{name}")


def _select(stream, wanted):
    selected = {}
    expected = FIRST_ID
    for group in array_values(stream):
        if (not isinstance(group, dict) or type(group.get("id")) is not int
                or not isinstance(group.get("qas"), list) or len(group["qas"]) != GROUP_SIZE):
            raise DataError("Invalid Visual Genome question group")
        for row in group["qas"]:
            if (not isinstance(row, dict) or type(row.get("qa_id")) is not int
                    or row["qa_id"] != expected or row.get("image_id") != group["id"]):
                raise DataError("Unexpected Visual Genome question identity")
            expected += 1
            if row["qa_id"] not in wanted:
                continue
            text = row.get("question")
            if (not isinstance(text, str) or not re.fullmatch(r"[一-龥ぁ-ゖァ-ヺー々、]{8,55}？", text)
                    or text in selected):
                raise DataError("Expected a distinct standalone Japanese question")
            selected[text] = row["qa_id"]
    if expected != FIRST_ID + GROUP_COUNT * GROUP_SIZE or set(selected.values()) != wanted:
        raise DataError("Visual Genome question count or selection mismatch")
    return selected


def iter_documents(manifest, snapshot_dir, *, stats=None):
    stats = stats if stats is not None else Counter()
    source = manifest["source"]
    validate_source(source)
    if sorted(manifest["files"], key=lambda e: e["path"]) != list(inventory()):
        raise DataError("Visual Genome inventory differs from the pinned release")
    selection = read_json(Path(__file__).with_name("visual_genome_selection.json"))
    ids = selection.get("qa_ids") if isinstance(selection, dict) else None
    count = GROUP_COUNT * GROUP_SIZE
    if (not isinstance(ids, list) or not ids or selection.get("revision") != REVISION
            or any(type(i) is not int or not FIRST_ID <= i < FIRST_ID + count for i in ids)
            or ids != sorted(set(ids))):
        raise DataError("Invalid Visual Genome question selection")

    pinned = {entry["path"]: read_pinned(snapshot_dir, entry) for entry in inventory()}
    try:
        with zipfile.ZipFile(io.BytesIO(pinned[ARCHIVE])) as archive:
            if archive.namelist() != [MEMBER] or archive.getinfo(MEMBER).file_size != MEMBER_SIZE:
                raise DataError("Unexpected Visual Genome archive inventory")
            with archive.open(MEMBER) as member, io.TextIOWrapper(member, encoding="utf-8") as stream:
                selected = _select(stream, set(ids))
    except (zipfile.BadZipFile, UnicodeError) as error:
        raise DataError("Invalid Visual Genome annotation archive") from error

    stats["visual_genome_questions_seen"] += count
    stats["visual_genome_questions_unselected"] += count - len(selected)
    url = f"{HOMEPAGE}/blob/{REVISION}/{ARCHIVE}"
    # Questions prompted by the same image are independent, never dialogue turns.
    for text, qa_id in selected.items():
        yield {
            "native_id": f"qa:{qa_id}", "language": "ja",
            "title": f"Japanese Visual Genome VQA · qa_id {qa_id}",
            "url": url, "revision": {"id": REVISION, "url": url},
            "license": source["license"], "attribution": source["attribution"],
            "authorship": "human", "language_origin": "original_japanese",
            "source_text_hash": hashlib.sha256(text.encode()).hexdigest(),
            "content_type": "question", "tags": ["crowdwritten", "image-prompted"],
            "sentences": [{"native_id": "question", "text": text, "generation": {"kind": "human"},
                           "tags": ["question"], "translations": []}],
        }
