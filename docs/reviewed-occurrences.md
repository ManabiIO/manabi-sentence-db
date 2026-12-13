# Exact Japanese learner-selection holds

This optional pass covers a 65-archive inventory containing 3,789,637
occurrences. The inventory SHA-256 is
`e6f6febdc36dc4f911ebe6aa9a594467da8d7eccb8d8bbea2355efbb75535c76`.
It is a subset of the research corpus. The research total does not change.

The v2 packet covers 7,844 distinct source and text pairs in five queues
after excluding previously held Japanese keys. The original screen emitted
20,590 occurrence alerts. Deduplication within source and removal of prior
holds left 19,112 pairs. The other 11,268 alerts remain outside this review.
These are targeted samples and cannot estimate corpus-wide error rates.

| Initial signal | Read | Hold | No new hold |
|---|---:|---:|---:|
| Repetition | 1,969 | 1,847 | 122 |
| Boundary | 1,914 | 1,053 | 861 |
| Broken gloss | 203 | 180 | 23 |
| Unbalanced | 35 | 31 | 4 |
| List or external pointer | 3,723 | 3,583 | 140 |
| Total | 7,844 | 6,694 | 1,150 |

Models read the first four queues in full. For the list queue, models read
the first 2,940 rows and reviewed ambiguous matches among the rest. The
remaining clear references to absent figures, tables and other sections
were screened by pattern. Overlapping review on 310 rows produced one
disagreement, resolved in favor of retaining a mathematical expression.
The review retained numerical bounds, sports uses of 次節, names containing
次 and complete inline enumerations. Each decision is pinned to the owner
and text. No pattern applies automatically to future unseen material.
Revision `79575e9` reproduces the original four-queue v1 policy.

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
occurrence alerts in these five queues without a prior hold. Deduplicate
by source ID and exact Japanese text, then sort by the SHA-256 of UTF-8
`occurrence-v1/`, source ID, NUL and text concatenated together.
The packet contains zero-based index, source ID and text triples. Its
canonical JSON SHA-256 is
`e71623d7d62704b6e0f15ba3cd9415bb0706d765dba4dd0533b74f7af435f92d`.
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
per-archive impact independently of SQLite file layout. It found 8,267
matching occurrences, of which 7,032 in 57 archives were held, including
5,626 Wikipedia and 437 Kyoto occurrences. Those holds affect 438 dependent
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
