# Japanese Wikipedia inline footnote recovery

The [December audit](wikipedia-first-revisions.md#inline-footnote-audit)
identified prose rejected because a footnote template left an unresolved
marker immediately before Japanese punctuation. This pass adds 147,396
distinct Japanese texts to the research corpus. It grants no review or
serving status. Keep the snapshot records separate from ordinary article
builds, which can share work IDs. Never splice contexts across builds.

## Extraction and replay

At 3102567, document selection schema 3 requires the extraction name
`wikipedia-inline-footnotes-v1`, Japanese Wikipedia, CC BY-SA 4.0 and exact
page, revision, original ordinal and text digest pins. Use the usual
offline build with the matching snapshot and `--document-selection`.
Schemas 1 and 2 still use ordinary prose extraction. Check the current
definitions of Sfn, Module:Footnotes, R and R/ref before extending this
rule to a later snapshot. R/ref can append visible page numbers.

Only a restricted top-level Sfn or a single unnamed R reference can
qualify. Parse once and segment both renderings. Reject mixed omissions,
changes beyond deleting a marker before 、 or 。, ordinal changes and
recovered copies that could displace existing clean occurrences.
All 13,446 page/ordinal pairs in the earlier pilot reproduced the same text.

Use the October and December snapshots below. For the first and middle
December files use the existing revision selections since October 1 UTC.
Use the last December file in full. From the October page caches exclude
these December page IDs and all IDs from 5,071,157 on. Limit input to
100,000 code points per article and the POSSIBLE prefilter in
`wikipedia_footnotes.py`. The 119,465 prefiltered pages yielded 466,715
recovered occurrences before the research screen. These are incremental
inputs and do not measure all eligible articles in either dump.

1. Verify the manifests and use `wikimedia.iter_documents` with
   `footnotes=True` and selected page IDs. For this run the XML reader
   used checksummed page chunks. Cached adapter output was checked against
   the processor fingerprint, chunk digests, original title, page ID,
   revision ID and timestamp. Page scan counters refer to the prefilter.
2. Use `tools/wiki_recovery_screen.py` with Fugashi 1.5.2 and unidic-lite
   1.0.8. Exclude the 800 pilot texts before sampling. Require a Japanese
   predicate in terminal form, particles and sufficient kana. Reject
   unresolved references, problematic endings and context-heavy starts.
   Remove exact prior Japanese texts using the sorted 32-byte digest
   stream from the previous union, SHA-256
   `40969fee5e8b67f5277a4ee2b22690297a62ff79791f87c9203b2459a89816b8`.
3. The initial screen left 78,814 distinct December texts and 71,380
   October texts, with 268 shared. Call `samples` with size 300 and the
   UTF-8 seed footnote-v1-dec or footnote-v1-oct. Review the random
   draw and the highest-risk remaining draw separately. Risk counts
   length, long script runs, digits, punctuation and absence of は and が.
   The 600 random and 600 high-risk readings found missing particles,
   wrong homophones, references to absent examples and faulty parallel
   constructions. The samples are separate within each cohort. Do not
   extrapolate the alert defect rate to all entries.
4. Hold back scores of three or more and additional recurring defects.
   Together these removed 2,450 distinct texts. Of 38 sample-specific
   holds, 26 were additional. Read 1,480 candidates from tiers 2–4 of
   `wiki_reading.rank` after topic filtering and hold 54 more. Preserve
   the original source text without editorial repairs.
5. To replay final pins, call `screened(documents, snapshot_id, tagger,
   union, expected_sha256, exclusions)` once per snapshot. Open the prior
   digest stream in binary mode from offset zero for each call. Pass the
   parsed contents of `tools/wiki_footnote_holds.json`. Validate the
   result against the source manifest. Every occurrence of a retained
   text survives at its original ordinal. Independent replay reproduced
   all four exact pin sets.
6. Build with JSONL and Zstandard shards, preserving canonicalization.
   Run verify-build, export-normalized and build-normalized-db. Verify
   member and text digests, occurrence IDs and pins, revision and history
   URLs, rights, content flags, unreviewed state, both directions of every
   context edge, SQLite integrity and foreign keys. Merge the four
   verified ZIPs against the same prior digest stream with
   `wiki_bucket_yield.extend_baseline`.

## Verified research exports

| Snapshot | Works | Occurrences | Distinct within file | Adjacent links | ZIP bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| December first | 8,688 | 41,692 | 41,291 | 6,588 | 12,907,382 |
| December middle | 6,146 | 20,840 | 20,804 | 2,803 | 6,881,751 |
| December last | 4,633 | 15,829 | 15,623 | 2,108 | 5,004,493 |
| October | 23,891 | 70,613 | 70,159 | 9,940 | 23,341,242 |

There are 148,974 occurrences across 43,358 works. Deduplication across
files yields 147,396 distinct texts with zero prior overlap. The sorted
union grew from 17,966,193 to 18,113,589, SHA-256
`2be787deffa8ffca99cd1737abd328022d4c14874c6e68eb637553f0268e05ad`.

| Snapshot ID | Build | ZIP SHA-256 |
| --- | --- | --- |
| c498b0ce2c1af8af41950ed995a1c27c73d7d577fa2cfa2094ccf43480169b3c | build_49f80e28bb528fe4b5cc6d16be7fc1f4 | 21fc8ca8134508f9692ba1f58073b9fb58372b54bd30b836c3947489fc95ce6f |
| 33f23ba0f00be3ed76acdc39677a90e21c1abf1ed47cb0893b6ce65fd9691284 | build_7ef5d0df436db4f08e87e5a826837b8d | d99ebf124e7dbfab80c2e7b70e0413fe87f7dccfb60dfc9e0180fd6a23b52b78 |
| b3f34bf2ac4bb9ee3a441f3dc0ac738c8989dd645518c0927f63e9f9f0f49eb0 | build_3eb367ebf11f1d6de4d02ebaa8d482c0 | a9e956537380d531481494f6ff1247f1d3211def60b9b2d462160b4475cf2452 |
| 568d86489a4548dd848d6e703bb14e3948d612d79e6b5bbaf65512a1c7f721c0 | build_fddabb159b4d39c65f9d1d594313eebd | 467f2d5087ab59ee83b09000c0effff548b5e99ad3eeea7c109c9589a6d06395 |

## Reading selections

The four `sources/wikipedia-everyday-footnote-*.json` files select 81
examples from 76 pages. A second read checked title context and two
near duplicates were removed at character bigram Dice 0.55. Reparse
the pinned source pages and verify the ZIP and SQLite records against
one another. These examples are already in the research union. They
bring the assistant-screened reading collection to 3,643 unique texts
from 3,248 page IDs. Retain contributor credits and history links.
Claims have not been independently fact-checked.
