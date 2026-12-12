# Japanese Wikipedia research milestone, 12 December 2026

The local union reached **10,468,535 distinct Japanese texts**. This measures exact
UTF-8 text SHA-256 after canonical processing. It includes fragments, specialist
vocabulary, repeated patterns, context-dependent prose and sensitive material.
Serving, translations and production indexes were unchanged.

## Count reconciliation

| Measure | Count |
| --- | ---: |
| Previous union of 56 local archives and 25 earlier Wikipedia buckets | 6,010,580 |
| Newly selected pages | 319,377 |
| Works yielding sentences | 290,093 |
| Occurrences | 4,636,319 |
| Japanese sentence rows across 37 normalized buckets | 4,563,680 |
| Repeated rows across bucket boundaries | 66,396 |
| Distinct texts in this export | 4,497,284 |
| Already in the previous union | 39,329 |
| Net increase | 4,457,955 |

The October 1 snapshot ID is
`568d86489a4548dd848d6e703bb14e3948d612d79e6b5bbaf65512a1c7f721c0`.
The first 320,000 pages from the remaining page cache contained 623 previously
selected pages. The new batch excludes those pages. The bulk bundle includes
the exact page selection, index, checks and yield receipt.

- Bulk build `build_e8686e4ae8c43e79cee044d24134bf18` at `3daf977`
- Input selection SHA-256 `94b96cd40474ea6dc61c8ddae1801ff37fcbd4b94ae004451d7036ace7c43952`
- Sorted binary baseline digests SHA-256 `906ac6363ebb4c6baf061295f04cb4f39b23b5a6eb77cf4317b2caa5456b952d`
- Bulk ZIP SHA-256 `8733358ed04952ab0c8b4e6b553702e6256c738d7a025b7c65e6a03fd22643ca`

The canonical count matched a separate pass over exported sentence tables.
Work, attribution, history, license, occurrence and link checks found 2,892,546
adjacent pairs and 1,453,680 ordinal gaps. No links spanned gaps. Preserve
the 24,629 flagged occurrences and all review states. Credit Japanese Wikipedia
contributors via the included revision and history links under CC BY-SA 4.0.

## How examples were selected

The local run directory is `data/research/wiki-ten-20261212-39VujE`.
Use a fresh output path. Run from the repository root with the project environment.

```sh
run=data/research/wiki-ten-20261212-39VujE
python tools/wiki_bucket_yield.py "$run/archives/normalized-buckets.json" \
  --baseline-list "$run/baseline-paths.txt"
python tools/wiki_review.py --build "$run/build" --baseline-list "$run/baseline-paths.txt" \
  --seed ten --random-size 600 --per-reason 150 --version 1 --output "$run/review-v1"
```

For each new text the first occurrence represented the text. Random priorities
use SHA-256 of the seed with the arm suffix, a zero byte and the binary text
digest. The lowest 600 priorities were sampled before exclusions. Then 24,489
flagged first occurrences were set aside. The remaining first matches were
169,795 references, 12,095 possible boundary defects, 10,507 markup signals,
2,757 list signals, 1,128 repetitions, 827 possible missing subjects and 59
unbalanced delimiters. Up to 150 per group were drawn independently. Random
overlap took priority, leaving 958 targeted examples.

For the ranking pass, skip those alerts, specialist tags and excluded topics.
Use the 14–72 character gate, は or が, and the morphological and readability
checks in `tools/wiki_reading.py` with Fugashi and UniDic. This gave 120,567
candidates, with 859 in tier 4, 8,417 in tier 3, 5,789 in tier 2 and 105,502
in tier 1. A high score only establishes review priority.

| Model screening pass | Read individually | Pinned |
| --- | ---: | ---: |
| New random packet, all texts up to 55 characters | 402 of 600 | 8 |
| New anomaly packet, first 40 per reason plus remaining texts up to 27 characters | 476 of 958 | 0 |
| Highest ranked, including independent model screening | 859 of 859 | 186 |
| Earlier candidate queue, first 100 random texts | 100 of 500 | 8 |
| Earlier candidate queue, targeted | 150 of 150 | 6 |

The other 198 random texts were excluded by length. Screening favored natural
standalone examples with a clear referent. These are model judgments without
human certification or fact checking. The sample frames and length limits
differ, so selection rates cannot estimate corpus-wide accuracy.

The earlier queue supplied examples where both countries are named before
両国, or the subject follows 日本では. A second batch also found an explicit
subject after 日本では on page 1198850, ordinal 61, held for future review.
Repeated punctuation, broken brackets, table directions and bare aliases
were frequent reasons to withhold examples. No sentence was rewritten.

Use `--version 2` with a new output path to separate nominal もの。 and こと。
endings from likely breaks and catch additional figure references and malformed
particles. Two new alerts on the earlier queue both referred to a missing
diagram. The same rules caught two missed cases in tier 4. These checks reuse
the development samples, so they do not measure generalization.

Replaying version 2 over the checksum-verified canonical parts preserved all
600 random texts in order. Of 1,108 targeted texts, 177 were new to the
packet. Reading all 80 additions up to 32 characters found dangling particles,
list introductions and a useful ambiguity. In 60-70cm以下のもの the phrase
以下のもの expresses a size threshold. Keep the rule advisory. None of these
80 or the two extra alerts from the earlier queue entered the pinned selection.

## Exact selection

[The selection](../sources/wikipedia-everyday-ten-20261001.json) pins 208
examples from 199 pages by revision, original ordinal and text digest. All
are already included in the union. The separate build
`build_58999bb9bf39064f2000bee2141dbb08` at `e0f72f2` matched all original
occurrence IDs and texts, with no flags, translations or adjacent links.
SQLite integrity and foreign keys passed. All entries retain `unreviewed`.
The combined preview contains 1,979 distinct examples across 1,730 articles.

- Normalized selection ZIP SHA-256 `d54ef8e9f815245c6a85070a8173b020e0fcda16c6174d3952d54fcd325d5ef7`
- SQLite SHA-256 `9276ff2f0df4e0f25099b86e6aac2309776451d0b2b131b7ceec7e8512d665b2`

## Follow-up batch on 12 December

The next 40,000 cached pages (zero-based pieces 32–35) included 38 earlier
selections. The remaining 39,962 produced 37,043 works and 434,714 occurrences
with 2,402 flagged. Five normalized archives held 427,780 Japanese rows.
After collapsing 3,028 cross-bucket repeats, 424,752 distinct texts remained.
Of these, 10,608 were already in the previous 118 archives. The new union is
**10,882,679** (+414,144). The separate canonical and export counts agreed.
The link audit verified 278,355 adjacent pairs and 119,316 gaps.

The run directory is `data/research/wiki-next-20261212-WKWM6B`. For the
sampling command above use this build, the previous baseline list plus the
37 preceding buckets, seed `next`, and version 2. Random sampling precedes
flags and ranking. The model read all 112 of 600 random texts up to 23
characters and all 167 of 915 targeted texts up to 22 characters. Two random
texts and no targeted texts entered the selection. These length-limited
reviews are unsuitable for estimating prevalence.

Ranking yielded 9,898 candidates. Screening all 54 tier 4 texts and 134
tier 3 texts up to 24 characters added 15 and 25 examples respectively.
One reviewed tier 3 text also appeared in the random sample. A separate
model read the first 600 tier 3 texts from the preceding batch, shortlisting
87. A second pass kept 81. The deferred dragonfly example on page 1198850
also passed. The [124 pins](../sources/wikipedia-everyday-next-20261001.json)
cover 122 pages, with 42 examples from the new batch and 82 from the earlier
one. They add no extra texts to the union. All 124 matched the original
occurrence IDs and text, with no flags and no adjacent links. All remain
unreviewed. The combined preview reached 2,103 examples from 1,849 articles.

Version 3 of the advisory rules separates numerical thresholds from list
introductions and catches more table, diagram and item pointers. Reviewing
all 29 changes on the new unflagged first occurrences found 23 additional
list signals, one markup signal rerouted to lists and five numerical mass
limits released from the list queue. None of those five was auto-approved.

- Bulk build `build_6c26df4e05b31041a0a97ae8fb772ece` at `6584a7f`
- Bulk ZIP SHA-256 `382e03c44799909cc4aca7a210ccc98f693e81da0cec03d9a8f3e66206af0a88`
- Sorted binary baseline digests SHA-256 `1057121054f2d3fbaa29aa428d17e971622ff776bbba8dcdae44fda8e08214c6`
- Selected build `build_69d5fa08a8f8d0396d24e1ac000b3606` at `10c59f4`
- Selection ZIP SHA-256 `1d893a5a7a6c171658e34c4ed6f64a28eb22b408fd855d5ee598b9a3c3386442`
- SQLite SHA-256 `d495cd70b449c50f8754924b1c25247bcb8d33d63c52adfb11ffa42d1762d43e`
