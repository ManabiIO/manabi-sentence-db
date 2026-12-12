"""Opt-in, exact-pinned footnote recovery for Japanese Wikipedia only."""

import re

import mwparserfromhell
from mwparserfromhell import nodes

from .text import OMITTED_MARKUP, assess_sentence
from .wikimedia import MAX_WIKITEXT_CHARACTERS, _prose_parts, _prose_units
from .wikipedia_quality import assess_wikipedia_sentence

TRANSFORMATION = "wikipedia-inline-footnotes-v1"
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


def recover_items(text):
    """Compare two segmentations of one parse, retaining original source ordinals."""
    if (len(text) > MAX_WIKITEXT_CHARACTERS or not POSSIBLE.search(text)
            or OMITTED_MARKUP in text or re.match(r"\s*#(?:redirect|転送|リダイレクト)\b", text, re.I)):
        return [], []
    code = mwparserfromhell.parse(text)
    edits = set()
    for i, node in enumerate(code.nodes):
        if i == 0 or i + 1 == len(code.nodes) or not _footnote(node):
            continue
        before, after = code.nodes[i - 1], code.nodes[i + 1]
        if (isinstance(before, nodes.Text) and _END.search(str(before))
                and isinstance(after, nodes.Text) and str(after).startswith(("、", "。"))):
            edits.add(i)
    if not edits:
        return [], []
    # None is a recognized top-level footnote, never a string that user markup
    # can inject. Ordinary unresolved nodes still render as U+FFFC in both views.
    parts, tags = _prose_parts(code, edits)
    old = _prose_units("".join(OMITTED_MARKUP if x is None else x for x in parts), "ja")
    new = _prose_units("".join(x for x in parts if x is not None), "ja")
    if len(old) != len(new):
        return [], []
    existing = {sentence for _, sentence in old}
    result = []
    for (i, original), (j, sentence) in zip(old, new, strict=True):
        if i != j:
            return [], []
        if original == sentence:
            continue
        if re.sub(OMITTED_MARKUP + r"(?=[、。])", "", original) != sentence:
            # A mixed known/unknown omission remains ineligible.
            if OMITTED_MARKUP in sentence:
                continue
            return [], []
        # A newly recovered copy must not take an existing occurrence ID.
        if sentence in existing:
            continue
        valid, flags, _ = assess_sentence(sentence)
        if valid and not flags and assess_wikipedia_sentence(sentence) == (None, []):
            result.append((i, original, sentence))
    return result, tags


def recover(text):
    return recover_items(text)[0]
