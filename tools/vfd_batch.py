"""Prepare offline VFD review packets once, then compile selected text hashes to pins."""

import argparse
import csv
import hashlib
import io
import json
import re
import unicodedata
import zipfile
from collections import defaultdict
from pathlib import Path

from manabi_sentence_db import vfd
from manabi_sentence_db.normalized_database import _check_text, _manifest, _rows
from manabi_sentence_db.serialization import DataError, read_json
from manabi_sentence_db.text import assess_sentence

ROLES = ("utterance", "verbal_response")


def comparison_key(text):
    # Review convenience only. Never change corpus identity or output spelling.
    return unicodedata.normalize("NFKC", text).rstrip("。?!、.…〜~ ").replace("、", "").replace(" ", "")


def text_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def candidates(path):
    """Group identical spoken units with their occurrences. Ignore all other TSV fields."""
    if path.stat().st_size != vfd.ARCHIVE_BYTES or vfd.sha256_file(path) != vfd.SHA256:
        raise DataError("Expected the pinned VFD publisher ZIP")
    taken = vfd._selected_fields()
    grouped = defaultdict(list)
    blocked = set()
    with zipfile.ZipFile(path) as archive, archive.open(vfd.PREFIX + "vfd.tsv") as raw:
        with io.TextIOWrapper(raw, encoding="utf-8", newline="") as stream:
            reader = csv.reader(stream, delimiter="\t", strict=True)
            if next(reader, None) != list(vfd.HEADER):
                raise DataError("Invalid VFD TSV header")
            count = 0
            for count, row in enumerate(reader, 1):
                if len(row) != len(vfd.HEADER):
                    raise DataError("Invalid VFD row")
                for role, raw_text in zip(ROLES, (row[0], row[3]), strict=True):
                    text = unicodedata.normalize("NFC", raw_text.strip())
                    if ((count, role) in taken or vfd.is_complete_sentence(text, "ja")
                            or vfd.is_polite_turn(text)):
                        blocked.add(comparison_key(text))
                        continue
                    try:
                        vfd._check_selected_turn(text)
                    except DataError:
                        continue
                    accepted, flags, _ = assess_sentence(text, "ja")
                    if accepted and not flags:
                        grouped[text].append((count, role))
    if count != vfd.ROW_COUNT:
        raise DataError("Incomplete VFD release")
    return {t: positions for t, positions in grouped.items() if comparison_key(t) not in blocked}


def _hashes(path):
    values = read_json(path)
    if (not isinstance(values, list)
            or any(not isinstance(h, str) or not re.fullmatch("[0-9a-f]{64}", h) for h in values)
            or len(set(values)) != len(values)):
        raise DataError("Expected a JSON list of unique SHA-256 hashes")
    return set(values)


def _save(path, data):
    with path.open("x", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
        out.write("\n")


def _fresh(path):
    if path.is_symlink() or path.resolve() != path.absolute() or path.exists():
        raise DataError("Choose a fresh output path outside symlinks")


def prepare(grouped, output, baselines, skip, size):
    """Compare all candidates in a single streaming pass, then split by distinct text."""
    _fresh(output)
    if type(size) is not int or not 1 <= size <= 5000:
        raise DataError("Expected a packet size between 1 and 5000")
    omitted = set().union(*(_hashes(path) for path in skip))
    by_key = {}
    for t in sorted(grouped, key=text_hash):
        if text_hash(t) not in omitted:
            by_key.setdefault(comparison_key(t), t)
    tables = {}
    for path in baselines:
        with zipfile.ZipFile(path) as archive:
            manifest = _manifest(archive)
            digest = manifest["members"]["sentences.jsonl"]
            for row in _rows(archive, "sentences", manifest):
                if digest not in tables:
                    _check_text(row, sentence=True)
                    if row["language"] == "ja":
                        by_key.pop(comparison_key(row["text"]), None)
            tables[digest] = manifest["counts"]["sentences"]
    output.mkdir(mode=0o700)
    entries = list(by_key.values())
    packets = {}
    for offset in range(0, len(entries), size):
        path = output / f"packet-{offset // size:04d}.jsonl"
        with path.open("x", encoding="utf-8") as file:
            for t in entries[offset:offset + size]:
                row, role = grouped[t][0]
                item = dict(text=t, sha256=text_hash(t), row=row, field=role, copies=len(grouped[t]))
                file.write(json.dumps(item, ensure_ascii=False) + "\n")
        packets[path.name] = vfd.sha256_file(path)
    report = dict(archive_sha256=vfd.SHA256, packets=packets, texts=len(entries), baselines=tables)
    _save(output / "manifest.json", report)
    return report


def _available(grouped, packets):
    report = read_json(packets / "manifest.json")
    if report["archive_sha256"] != vfd.SHA256:
        raise DataError("Stale VFD review release")
    available = {}
    for name, digest in report["packets"].items():
        if not re.fullmatch(r"packet-[0-9]{4,}\.jsonl", name):
            raise DataError("Invalid VFD packet name")
        path = packets / name
        if path.is_symlink() or vfd.sha256_file(path) != digest:
            raise DataError("Changed VFD review packet")
        with path.open(encoding="utf-8") as file:
            for line in file:
                entry = json.loads(line)
                t = entry["text"]
                if t not in grouped or entry["sha256"] != text_hash(t) or text_hash(t) in available:
                    raise DataError("Unknown or stale VFD review item")
                available[text_hash(t)] = t
    if len(available) != report["texts"]:
        raise DataError("Incorrect VFD packet count")
    return available


RISK = re.compile(
    "写真|画像|画面|あそこ|そこに|あれ|それ|こっち|こいつ|あいつ|見える|これ|この人|あの人|あの子|ここ|あっち|裸|尻|殺|銃|死|痛|"
    "怖|怪我|やば|お前|バカ|馬鹿|(?:[ぁ-ゖ]){17}"
)
DAILY = re.compile(
    "家|駅|仕事|明日|朝|学校|宿題|遊|走|忘|宿|買|食|飲|聞|思|楽|嬉|電車|今日|傘|雨|暑|洗|料理|勉強|週末|寝|眠|帰|持|道|"
    "待|疲|寒|遅|友達|子供|電話|時間|約束|久し|弁当|昼|夕|晩|店|風呂|靴|鞄|服|犬|猫|公園|美味|旅行|財布|車|休|誕生|迎|昨日|"
    "映画|練習|掃除|お願い|大丈夫|予約|手伝"
)


def sample(grouped, packets, output, size=200):
    """Prioritize blind reading. An alert is not a rejection or an approval."""
    _fresh(output)
    if type(size) is not int or size < 1:
        raise DataError("Expected a positive sample size")
    available = _available(grouped, packets)

    def ordered(pool, seed):
        return sorted(pool, key=lambda h: hashlib.sha256(seed + bytes.fromhex(h)).digest())

    random = ordered(available, b"conversation")[:size]
    remaining = available.keys() - set(random)
    alerts = {h for h in remaining if RISK.search(available[h])}
    everyday = {h for h in remaining - alerts if DAILY.search(available[h])}
    groups = {
        "random": random,
        "risk": ordered(alerts, b"alerts")[:size],
        "practice": ordered(everyday, b"practice"),
    }
    output.mkdir(mode=0o700)
    for name, hashes in groups.items():
        _save(output / f"{name}.json", hashes)
        _save(output / f"{name}-text.json", [available[h] for h in hashes])
    return {name: len(hashes) for name, hashes in groups.items()}


def compile_selection(grouped, packets, decisions, output):
    """Recheck the release and packet bindings. Never edit the live selection."""
    _fresh(output)
    available = _available(grouped, packets)
    chosen = set()
    for path in decisions:
        more = _hashes(path)
        if more & chosen or not more <= available.keys():
            raise DataError("Duplicate or unknown VFD decision")
        chosen.update(more)
    if not chosen:
        raise DataError("No VFD approvals supplied")
    selected = vfd._selected_fields()
    for digest in chosen:
        selected.update(grouped[available[digest]])
    result = dict(policy=vfd.TRANSFORMATION, archive_sha256=vfd.SHA256)
    for role in ROLES:
        result[role] = sorted(n for n, field in selected if field == role)
    _save(output, result)
    return len(chosen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    mode = parser.add_subparsers(dest="mode", required=True)
    prepare_parser = mode.add_parser("prepare")
    prepare_parser.add_argument("--baseline", type=Path, nargs="+", required=True)
    prepare_parser.add_argument("--skip", type=Path, action="append", default=[])
    prepare_parser.add_argument("--size", type=int, default=1000)
    sample_parser = mode.add_parser("sample")
    sample_parser.add_argument("--packets", type=Path, required=True)
    sample_parser.add_argument("--size", type=int, default=200, help="Random and alert caps")
    compile_parser = mode.add_parser("compile")
    compile_parser.add_argument("--packets", type=Path, required=True)
    compile_parser.add_argument("--approved", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    grouped = candidates(args.archive)
    if args.mode == "prepare":
        result = prepare(grouped, args.output, args.baseline, args.skip, args.size)
        print(f"{result['texts']} texts across {len(result['packets'])} packets")
    elif args.mode == "sample":
        print(sample(grouped, args.packets, args.output, args.size))
    else:
        count = compile_selection(grouped, args.packets, args.approved, args.output)
        print(f"{count} distinct approvals compiled into a draft selection")


if __name__ == "__main__":
    main()
