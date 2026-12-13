"""Exact Japanese learner-selection decisions. A pass confers no approval."""

import hashlib
import json
import re
from pathlib import Path

from .serialization import DataError

POLICY_VERSION = "reviewed-occurrences-v1"
DECISIONS = Path(__file__).with_suffix(".json")
DECISIONS_SHA256 = "5ec9aa9419553ae2928742797984068cce8477029c304b5c53f24ca772e49ac6"
SIGNALS = ("boundary", "broken-gloss", "repetition", "unbalanced")


def load_decisions():
    data = DECISIONS.read_bytes()
    if hashlib.sha256(data).hexdigest() != DECISIONS_SHA256:
        raise DataError("Reviewed occurrence checksum mismatch")
    rows = json.loads(data)
    if not isinstance(rows, list) or len(rows) != 4121:
        raise DataError("Incomplete reviewed occurrence packet")
    result = {}
    for row in rows:
        if not isinstance(row, list) or len(row) != 4:
            raise DataError("Invalid reviewed occurrence record")
        source, digest, signal, hold = row
        if (not isinstance(source, str) or not re.fullmatch(r"[a-z0-9-]+-ja", source)
                or not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest)
                or signal not in SIGNALS or type(hold) is not bool or (source, digest) in result):
            raise DataError("Invalid or repeated reviewed occurrence decision")
        result[source, digest] = (signal, hold)
    return result


def holds_by_digest():
    """Index only reviewed holds and match the owner separately at each occurrence."""
    result = {}
    for (source, digest), (signal, hold) in load_decisions().items():
        if hold:
            result.setdefault(digest, {})[source] = "reviewed-" + signal
    return result
