# Exact Japanese learner-selection holds

This optional pass covers a 65-archive inventory containing 3,789,637
occurrences. The inventory SHA-256 is
`e6f6febdc36dc4f911ebe6aa9a594467da8d7eccb8d8bbea2355efbb75535c76`.
It is a subset of the research corpus. The research total does not change.

Models read all 4,121 distinct source and text pairs routed to four queues
after excluding previously held Japanese keys. The original screen emitted
20,590 occurrence alerts. Deduplication within source and removal of prior
holds left 19,112 pairs. The other 14,991 alerts remain outside this review.
These are targeted samples and cannot estimate corpus-wide error rates.

| Initial signal | Read | Hold | No new hold |
|---|---:|---:|---:|
| Repetition | 1,969 | 1,847 | 122 |
| Boundary | 1,914 | 1,053 | 861 |
| Broken gloss | 203 | 180 | 23 |
| Unbalanced | 35 | 31 | 4 |
| Total | 4,121 | 3,111 | 1,010 |

The signal records why the example reached the queue. Model review considered
the complete Japanese text, including sentence endings, missing arguments,
list formatting and punctuation. For consistency the learner selection holds
repeated full stops even in informal chat, where they can convey hesitation.
It preserves valid readings such as ががく and particle boundaries such as
けがが. Parentheses used as notation received separate consideration.
Decisions leave review states unchanged. They imply neither native-speaker
approval nor factual verification.

## Reproduce the review

Run `tools/release_screen.py` on each verified database. Select Japanese
occurrence alerts in these four queues without a prior hold. Deduplicate
by source ID and exact Japanese text, then sort by the SHA-256 of UTF-8
`occurrence-v1/`, source ID, NUL and text concatenated together.
The packet contains zero-based index, source ID and text triples. Its
canonical JSON SHA-256 is
`d50ff0670602967bd4debdaf265a4ca91e75edd7dea14046ffd9f94bad92b7cc`.
The committed decision array follows this order, storing source ID, text
SHA-256, signal and hold boolean. It contains no source text.

For an indexed replay, supply a JSON array of objects with `path` and
`sha256` fields for the immutable compiled SQLite files in inventory order.
Use the inventory at this revision if archives have since been replaced.

```sh
PYTHONPATH=src python tools/replay_occurrences.py inputs.json \
  --inventory tools/coverage-20261212.json
```

The replay checks the packet and every stored signal and binds the
per-archive impact independently of SQLite file layout. It found 4,447
matching occurrences, of which 3,352 in 57 archives were held, including
2,161 Wikipedia and 222 Kyoto occurrences. Those holds affect 223 dependent
translation links. A later revision may have already withheld some links.

## Make a derived ZIP

Under the existing producer lock with scratch space for staging, run

```sh
sentence-db refine-reviewed-occurrences --archive input.zip --output learner.zip \
  --review-output omitted.json.zst
```

The optional review output contains attributed omission samples. Use fresh
sibling paths. The pass applies only the frozen holds to exact Japanese
source and text matches, including repeated positions. It does not rerun
Wikipedia heuristics or apply earlier review lists. Other owners retain
their occurrences and translations. Surviving context ends at each gap.
The receipt binds the policy module and data, converter, input ZIP and
manifest. Retain the source archives and receipts for reproducibility.
