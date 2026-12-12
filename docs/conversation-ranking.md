# Ranking Japanese conversation starters, 12 December 2026

This [follow-up](talk-and-travel-followup.md) adds 150 Japanese remarks
from field two of Yahoo Japan Conversation Initiation's separate training
file. The exact research union grew from 16,804,892 to **16,805,042**.
The replacement archive has 719 conversation starters and the same 1,663
simulated review sentences. Both sources retain CC BY 4.0 attribution
and the unreviewed state. No translations or serving changes were made.

## Screening results

The previous 4,399 screening decisions included 406 selected texts.
Smoothed bigram and trigram frequencies from these decisions prioritized
the remaining pool. The [previous run](talk-and-travel-followup.md)
also limited repeated beginnings and endings and screened for overlap.
A separate sample took the first 150 of 37,741 by UTF-8 SHA-256 before
ranking. The alerts included possible missing antecedents, long character
runs, names and topical references. All three samples were read in full.

| Group | Read | Shortlisted | Selected | Yield |
| --- | ---: | ---: | ---: | ---: |
| Random | 150 | 6 | 4 | 2.7% |
| Ranked with diversity checks | 442 | 66 | 57 | 12.9% |
| Ranked alerts | 547 | 40 | 33 | 6.0% |
| Additional grammar and topic screen | 1,511 | 81 | 56 | 3.7% |
| Total | 2,650 | 193 | 150 | 5.7% |

The ranked group yielded about 4.8 times as many selections per reading
as the small random sample. This measures the combined filters and ranking.
The groups differed in topic mix, and only four random lines survived.
These yields should not be extrapolated to the full corpus.

Text-only packets interleaved groups by SHA-256 of the UTF-8 prefix
blind3 followed by the text. An Astra reviewer read all 1,500 in packet
zero. The main reviewer read the first 490 of packet one and additional
subsets of 274 and 386 from packets one and two, including every remaining
random, ranked and alert example. The remaining 1,850 grammar candidates
are still in the queue. A second reading checked all 193 shortlisted lines,
including bigram Dice pairs at 0.57 or above against the earlier archive
and within the shortlist. Two variants of the same convenience store
chain question were excluded because an earlier version already exists.

A separate ending check caught 28 clipped strings among 42,140 original
candidates, including lines ending in まし。 and ていま。 All 28 were
inspected. Six were already rejected and 22 are flagged in the remaining
queue. None are in the archive. This is a screening heuristic, since
some endings can be grammatical in other contexts.

## Verification

Clean revision 36fa0311be8bf47f1f6ee65db7d3e0ba5ef4dc2b produced
build_44eb4c8c5cff40cca0bf6d1c9eb1e190. The 1,357 works have 2,382
occurrences and distinct texts. All earlier positions and IDs survived.
There are still 430 adjacent pairs and 595 gaps with no cross-gap links.
Every text, position, credit and source revision was checked against the
two snapshots. Archive checksums, SQLite parity, integrity, foreign keys
and the complete ordered difference of the Japanese indexes passed.

Local run data/research/talk-rank-20261212-GSlRTL contains pack.py,
the packets, partial1, partial2, combine.py, rejected and queue.py.
Use decisions.jsonl for the 7,049 screened lines with 556 selections.
Use pending.jsonl for the 35,091 others and skip the 22 flagged lines.
These counts exclude 163 starter lines selected before the original pool.

| File | SHA-256 |
| --- | --- |
| talk.zip | 3dcb455bf64fead7edcd2ca08b7f652afc73dfce254a7f44fc8978cd5240cfed |
| talk.sqlite | 118e03789f9f897608d437a4012c5a6d8e82a090ca90a544bcb97ef2619fd016 |
| union.bin | 4bfc5497440a489924083d3c5373b38c66382b7ffba0cebc3cf40b7d111c0f99 |
