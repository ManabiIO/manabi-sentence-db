# December revisions from the first Wikipedia file

The December 1 Japanese Wikipedia dump jawiki-2026-12-01-p1p2304941.xml.bz2
matches the official SHA-256
61f12223b43929dccbe175ac479d7a038e46d1b434322bc88f3a338bb5669904.
The partial snapshot is
c498b0ce2c1af8af41950ed995a1c27c73d7d577fa2cfa2094ccf43480169b3c.

Use the [middle file procedure](wikipedia-middle.md) with page IDs 1 through
2,304,941 and the same October 1 UTC timestamp cutoff. Of 732,150 articles,
144,966 qualified by revision. Build 884474d produced
build_49cb4ee2ccc88d085ad26e1f2049e6cc, with 140,374 works and 3,544,264
occurrences. Recheck the snapshot, each archive digest, every sentence hash,
CC BY-SA 4.0 license, revision history attribution, occurrence identity and
all previous and next pointers. There are 2,192,467 forward links and 19,263
flagged occurrences. These totals describe source evidence, independent of
serving eligibility.

| Distinct Japanese text accounting | Count |
| --- | ---: |
| Prior union | 17,271,832 |
| Distinct in the export | 3,466,082 |
| Already present | 2,771,721 |
| Additional | 694,361 |
| Current research union | 17,966,193 |

The independent overlap pass matched the merge. SHA-256 of the sorted
32-byte digest stream is
40969fee5e8b67f5277a4ee2b22690297a62ff79791f87c9203b2459a89816b8.

## Review boundary

Sort new digests by SHA-256 of ASCII first followed by the binary digest.
Set aside 300 random texts. The remaining risk screen found 21,428 alerts,
of which the first 300 were sampled. All 600 were read individually,
including the final 239 random texts and 242 alerts. Repeated stops,
missing lists, unintroduced subjects, employment dates, cross-references
and incomplete equations recur. For example, random index 86 repeats
まで and alerts 175 and 198 contain doubled sentence stops. Random indices
11 and 247 passed the second review. No alert from this file was selected.

The independent reading queue contains 35,625 candidates across four tiers
(29,912, 2,152, 2,949 and 612). Its ranking is for prioritizing review.
Do not infer standalone approval or automatic release from these counts.

## Reading selections

Read the first 1,100 ranked entries in this file. Recheck shortlisted
sentences against article titles and reject passages that generalize a
local fact or depend on a missing subject. The [first selection](../sources/wikipedia-everyday-first-20261201.json)
contains 65 ranked examples and two random examples from 59 pages.
The [middle selection](../sources/wikipedia-everyday-middle-20261201.json)
contains 16 ranked examples, two random examples and one alert from
18 pages of the [middle file](wikipedia-middle.md).

Together these add 86 distinct examples to the [earlier collection](wikipedia-ice.md)
for a total of 3,562 from 3,183 page IDs. None reached 0.55 character
bigram Dice overlap against earlier selections or another new example.
These texts already count in the research union. Use the matching partial
snapshot for each selection and keep normalized review state unreviewed.

## Inline footnote audit

Run `PYTHONPATH=src python tools/wiki_footnotes.py /path/to/manifest.json`
on a verified Japanese Wikipedia XML snapshot. Repeat `--page-id` to limit
the audit to specified pages. The JSONL stream is research evidence only.
It preserves unresolved input, candidate text, ordinal, revision, attribution
and license. The v4 processor and the research union remain unchanged.

[Template:Sfn](https://ja.wikipedia.org/wiki/Template:Sfn) invokes
[Module:Footnotes](https://ja.wikipedia.org/wiki/Module:Footnotes), whose
sfn function returns a ref tag. [Template:R](https://ja.wikipedia.org/wiki/Template:R)
invokes [R/ref](https://ja.wikipedia.org/wiki/Template:R/ref), which may add
visible page numbers. Restrict R to a single positional name. Only consider
top-level plain calls between prose and 、 or 。. Require unchanged ordinal
sequences, category lists and exact removal of unresolved markers. Template
definitions can change independently of article revisions. Recheck before
considering a versioned extraction change.

The December pilot sampled cache chunks 0, 4, 8, 12 and 14 in revision
order, 10,000 articles per full chunk. Among 44,966 pages, 6,829 had at
most 100,000 code points and matched POSSIBLE. Shuffle these pages with
Python Random seeded with footnote-v1. The first 500 yielded 1,007 candidate
occurrences. Of these, 935 distinct texts from 218 pages were absent from
the sorted research union. This sample deliberately favors citation-heavy
articles and cannot estimate corpus-wide yield.

Order the unseen texts by SHA-256 of ASCII footnote-v1 and their binary
digest. Individually compare the first 150 and the first 150 subsequent
alerts, including broken endings, unusual script runs and unresolved
references. No pair showed an unintended join. Profile fragments, missing
lists, awkward particles and a likely typo in a pickling article still
occurred. Do not count these candidates as approved or exported examples.

The expanded audit evaluated all 6,829 matching pages in those five
chunks, including the pilot. It found 14,395 proposed occurrences.
After subtracting the original union, 13,446 occurrences on 3,015 pages
remained, representing 13,424 distinct texts. The retained zstd JSONL
has SHA-256
75f4db82418b77ba8621699e8158d20e6b3ce0bd37232404c760cc0619c00375.
Every record was checked for the original revision, contributor history,
license, unchanged text except for markers and unique page/ordinal.
A separate streaming comparison found no digest in the research union.

Use the full audit and the pilot JSONL to reproduce the second sample.

```sh
PYTHONPATH=src python tools/wiki_footnote_review.py audit.jsonl.zst union.bin \
  --sha256 40969fee5e8b67f5277a4ee2b22690297a62ff79791f87c9203b2459a89816b8 \
  --exclude footnotes.jsonl --seed footnote-v2 --count 250
```

Excluding 935 pilot texts left 12,489. Individually checking another
250 random and 250 alert pairs brought coverage to 800 disjoint texts.
The second sample also showed no splicing. The original prose still
contained list numbers, missing subjects, doubled particles and references
to absent material. Keep both samples out of automatic admission.
