# Japanese Wikipedia reading selection, 12 December 2026

The [seasons selection](../sources/wikipedia-everyday-seasons-20261001.json)
adds 146 distinct texts from 146 pages. Six of those pages already had
other examples. The combined collection now contains 2,752 texts from
2,474 articles. These texts were already in the 16,805,142-text research
union, so there is no change to that count.

## Screening

The [resolved queue](conversation-expansion.md) held 5,691 candidates.
Reconsider the earlier 32 provisional choices from the first 150.
Sort remaining texts by SHA-256 of the UTF-8 prefix wide4 followed by
the unchanged text. Take 120 for a random reading and then 120 matching
possible context problems such as reported speech, vague references,
long character runs and qualifications. Split the rest round-robin and
read the 278 matches for everyday topics including food, school, travel,
seasons and weather. This targeted group has a different distribution
from the two samples.

| Group | Read | Shortlisted | Selected |
| --- | ---: | ---: | ---: |
| Earlier reading | 150 | 32 | 25 |
| Random | 120 | 27 | 22 |
| Alerts | 120 | 23 | 18 |
| Topic matches | 278 | 94 | 81 |
| Total | 668 | 176 | 146 |

The second reading used the article titles and checked for missing
subjects, repetitive descriptions and awkward phrasing. For example,
the random sample contained ヨーロッパの歴史の中でもことが多い。
which lacks the predicate before こと. The alert group also contained
決勝は豪雨により中止になった。 which remains clear without context.

All selected texts passed the Wikipedia quality and content checks.
After comparing the shortlist with itself and the previous 2,606
examples, no retained pair involving a new sentence reached 0.55
Sørensen–Dice similarity on character bigram sets. These are model
screening decisions. The examples remain unreviewed and article claims
have not been independently fact-checked.

## Verification

Clean revision 12c90aa462cd7d28004ad7f79ae87bdd4163e3b3 rebuilt the
selection from cached pages of the October 1 snapshot. The build used
verified cache pieces and the standard article processor and sentence
selection checks. Build ID build_159ca8571c15d01556f7fde91fb86581.
The archive contains 146 works, positions and sentences, no translations
and no neighbor links. Every occurrence ID, ordinal, article revision,
title, history link and text was checked against the resolved records.
The combined archive comparison accounted for every pin across all
eleven selection files. SQLite integrity, foreign keys and row parity
with the standalone archive passed.

Preserve Japanese Wikipedia contributor attribution, permanent revision
and history links, extraction notice and CC BY-SA 4.0 terms. The combined
preview includes earlier examples. Both downloads contain this batch only.

The local run is data/research/wiki-read-20261212-7gjFst. See split.py,
focus.py, combine.py, reject and remaining.py for sampling and decisions.
The 5,023 rows in pending.jsonl retain article metadata and original
indices. The 668 rows in decisions.jsonl are disjoint from that queue.

| File | SHA-256 |
| --- | --- |
| standalone.zip | 68b6a8edd51062a2ee1382365c89f2ec4c14b69d2555d7164d587d2003b38fbd |
| standalone.sqlite | f112014436852197aa7884ab23f8044ef086260f646492e050dcba2b92b153d1 |
