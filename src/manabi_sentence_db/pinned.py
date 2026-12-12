"""Small, byte-pinned text inventories shared by acquisition and offline builds."""

import gzip
import hashlib
import zlib

from .serialization import DataError


def read_pinned(directory, entry, *, allow_gzip=False):
    name = entry["path"]
    path = directory / name
    compressed = allow_gzip and not path.exists() and not path.is_symlink()
    if compressed:
        path = directory / (name + ".gz")
    if path.is_symlink() or not path.is_file():
        raise DataError(f"Missing or unsafe pinned file: {name}")
    try:
        with (gzip.open(path, "rb") if compressed else path.open("rb")) as stream:
            data = stream.read(entry["size"] + 1)
    except (OSError, EOFError, zlib.error) as exc:
        raise DataError(f"Unreadable pinned file: {name}") from exc
    if len(data) != entry["size"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise DataError(f"Pinned release hash or size mismatch: {name}")
    return data


def acquire_pinned(entries, staging, cache, agent, download):
    """Use only the requested local cache, or fetch once from the reviewed URLs."""
    for entry in entries:
        name = entry["path"]
        if cache is None:
            download(staging, name, entry["role"], entry["url"], agent,
                     expected_sha256=entry["sha256"], expected_size=entry["size"])
        else:
            data = read_pinned(cache, entry, allow_gzip=True)
            with (staging / name).open("xb") as output:
                output.write(data)
    return entries
