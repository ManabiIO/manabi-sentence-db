# Japanese Wikipedia bulk extraction, December 12

The first 210,614-page selection yielded **2,363,315 distinct Japanese texts**
from 193,698 articles. This is an offline research corpus. Most of the growth
still needs evaluation before display. No consumer index was rebuilt or activated.

| Metric | Count |
| --- | ---: |
| Main-namespace articles scanned in the October 1 dump | 1,520,837 |
| Selected pages with no retained sentences | 16,916 |
| Candidate sentences seen by the canonical quality checks | 2,970,818 |
| Retained occurrences | 2,442,397 |
| Distinct Japanese texts across all buckets | 2,363,315 |
| Distinct Japanese texts in 56 local comparison archives | 3,662,244 |
| Texts shared with those archives | 14,979 |
| Texts outside those archives | 2,348,336 |
| Outside texts with at least one unflagged occurrence | 2,334,751 |
| Distinct texts in the combined local union | 6,010,580 |

The union includes historical versions, research exports and material that
may fail consumer policy. It cannot be added to the serving baseline. The
baseline comparison used 45 distinct sentence tables. Identities were checked
against NFC text and the Japanese language code, then counted across buckets
by SHA-256 of the UTF-8 text. Repeated text retains its separate occurrences.

## Selection and reproduction

The build used clean revision `b830726c3463aee33b1385b5c89e95af58f33ab8`
with Wikipedia quality v16. It used the saved metadata selection from
`wikipedia-scale-first-250k-20261124` with canonical SHA-256
`e18317863c0a9d5b6f4ba842f730848594deb22bc369e66507c46d62f0e79186`.
It has no page IDs in common with the 298,173 earlier pages, the 5,226
Wikipedia and JaQuAD batch pages, or the previous three everyday selections.
The [selection and pilot instructions](corpus-progress.md#reproducible-pilot-and-first-disjoint-cohort)
describe how to reconstruct the page sample.

For speed, the local run decoded the verified dump with indexed_bzip2 2.0.1,
cached selected pages in source order, then used five workers to run the
project Wikimedia adapter and canonicalization on batches of up to 250 pages.
Assembly checked page coverage, checksums, processor fingerprints, revision
IDs, order and counts before passing the prepared records through the build
writer and identity ledger. The normalized export revalidated the canonical
records. The cache and worker scripts were local to this run. Ordinary
reproduction can use the serial builder with the same snapshot and selection.

```sh
mise run build -- --snapshot "$WIKIPEDIA_MANIFEST" \
  --document-selection "$COHORT/selection.json" --output "$OUT/build" \
  --format jsonl --shard-compression zstd --progress
mise run verify-build -- --build "$OUT/build"
mise run export-normalized-buckets -- --build "$OUT/build" \
  --output "$OUT/archives" --works-per-archive 8000
uv run python tools/wiki_bucket_yield.py "$OUT/archives/normalized-buckets.json" \
  --baseline-list "$BASELINE_LIST"
```

The last command uses the new [yield tool](../tools/wiki_bucket_yield.py)
and one local normalized ZIP path per line. Use the same archives to compare
results. The local evidence directory is
`data/research/wiki-scale-20261212-lQL7PT`. It contains the baseline paths,
table digests, per-topic measurements, sampled IDs and export receipts.

## Quality and the standalone subset

The frozen pilot sampled 8,984 pages. Of these, 8,276 yielded 105,685
occurrences, 104,215 distinct texts and 102,455 texts outside the comparison
set. Of the distinct texts, 74,148 were 55 characters or shorter. Sorting by
SHA-256 of the ASCII prefix `wiki-pilot-read-v1` followed by the binary text
digest gave a reproducible sample. Of the first 60 texts, 35 passed the
length limit. I would select none of those 35 as an everyday example without
more context. Missing subjects, biographical fragments and specialized
terminology were common. This small sample supports further screening and
is insufficient to estimate the entire corpus's usable fraction.

A separate search favored short prose with an explicit topic, readable
punctuation and few context cues. An Astra 6.3 Medium reviewer selected 263
of 1,543 candidates from the first 70,000 pages. A second pass selected 39
of 132 high-scoring candidates from the remaining pages. Similarity screening
removed one more. The [301 exact examples](../sources/wikipedia-everyday-scale-20261001.json)
from 266 articles are **inside** the bulk corpus. All matched the original
occurrence IDs after extraction from the cached source pages. The same
serial build command with the exact selection reproduces this subset.
The four everyday Wikipedia selections now cover 1,553 examples on 1,346 pages.

All material remains unreviewed and untranslated. Keep the permanent revision,
article title, contributor history, CC BY-SA 4.0 license, changes, content flags
and attribution with the text. The bulk export includes sensitive topics and
13,608 flagged occurrences. Absence of flags does not certify suitability.
Native eligibility, live overlap, serving storage and search parity remain
unmeasured.

## Export verification

Build `build_199b7f4c4ca2fc4d6f9ff37cca4ec741` produced 25 normalized
v2 ZIPs. Their 2,397,266 Japanese sentence rows include 33,951 repeats
across archives. The independent export count matched the extraction pass.
All 1,517,547 consecutive pairs had reciprocal links and all 731,152 ordinal
gaps were unlinked. The bucket index SHA-256 is
`00b4a2b07f712887b5cfa22fc4b038981da247bedeba6eaa4ec86bc27de365a9`.
The 579,002,841-byte transport ZIP has SHA-256
`2f3c103194f0160c4d234ee2714aed98adcc4d9605d400a9abb2ceb255afe117`.

The standalone build is `build_88603c3a369aac631f825a1ffd5d0d80`.
Its normalized ZIP SHA-256 is
`d22c3730dd57e776e46040d2f632abfe165917e04087afd5faf28cff1a6a359a`.
The SQLite export passed integrity and foreign-key checks.

## Reading examples from the same bulk export

The [next selection](../sources/wikipedia-everyday-reading-20261001.json)
contains 218 more standalone sentences on 209 pages. The five everyday
selections now contain 1,771 distinct Japanese texts on 1,534 pages. Some
pages contribute different sentences to multiple selections. The 218 are
already counted in the 2,363,315 bulk texts.

The [review tool](../tools/wiki_reading.py) reads verified canonical records.
It excludes earlier Japanese text hashes, flagged occurrences and specialist
tags, then considers the first remaining occurrence per text. It checks the
page title and categories, sentence length and punctuation, explicit topic
or subject particles and predicate endings. Fugashi with UniDic distinguishes
particles from similar strings inside words. The rankings are review aids.
They cannot certify grammar, factual accuracy or safety.

| Tier | Review cue | Selected in first 40 |
| --- | --- | ---: |
| 4 | Short text with the title before the particle and an everyday keyword | 20 |
| 3 | Short text with the title before the particle | 10 |
| 2 | Short text with an everyday keyword and a simple subject phrase | 5 |
| 1 | Remaining candidates | 1 |

These are exploratory judgments from one assistant looking at sentence text
without article titles. They are neither independent ratings nor estimates
for the whole corpus. The first pass routed 57,471 candidates in deterministic
hash order within tiers. Screening covered all 362 tier 4 entries, the first
40 per remaining tier and 316 additional candidates on everyday topics.
Of 798 inspected texts, 218 were selected. Keep the `unreviewed` label.

The final rule set also excludes 200 more candidates containing terms such
as 事故 and 投与. Replaying it with both selections excluded produced 57,053
rows. After removing 572 previously inspected and declined occurrences,
56,481 candidates remain. Of those, 3,172 are tier 3 and 2,755 tier 2.
The local directory `data/research/wiki-filter-20261212-jueFAt` contains
`decisions.json` keyed by occurrence ID and the remaining `pending.jsonl.zst`.
These files are internal review material. Use the source build to recover
rights, links and context for any future selections.

Run the following from the repository root with the bulk build in
`$OUT/build`, the same 56-archive list and a fresh scratch directory.
The tokenizer dependencies are isolated from the project environment.

```sh
uv pip install --python .venv/bin/python --target "$SCRATCH/deps" \
  fugashi==1.5.2 unidic-lite==1.0.8
PYTHONPATH="$SCRATCH/deps:src" .venv/bin/python tools/wiki_reading.py \
  --build "$OUT/build" --baseline-list "$BASELINE_LIST" \
  --exclude-selection sources/wikipedia-everyday-scale-20261001.json \
  --exclude-selection sources/wikipedia-everyday-reading-20261001.json \
  --output "$SCRATCH/next.jsonl.zst"
```

For the 218-example export, use the serial build command above with the
new exact selection and a fresh output directory. The local build replayed
checksum-verified cached pages from the same XML scan through the Wikimedia
adapter. All 218 occurrence IDs, source ordinals and texts matched the
bulk records. The export retained one adjacent pair and left eight gaps
unlinked. SQLite integrity, foreign keys and text hashes passed.
Build `build_35d808976a9945d45edb27f831295959` produced the normalized ZIP
with SHA-256 `ffd378d69bb109657a2878ead413e536955e28dfad3ef3ab77194d1d32796f1e`.
