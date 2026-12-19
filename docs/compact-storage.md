# Compact sentence storage

The v3 repacker takes one immutable `compact-serving-v2` SQLite file built with
`zstd-postings`. It creates a new file alongside the original. Sentence IDs,
source ordering, translations, context boundaries, licensing, ordinals, ranking
and posting lists are preserved. The repacker requires no normalized archives
and adds no runtime dependencies.

## Build and qualify a copy

Use the project environment with Python 3.12 or later. Choose a fresh output
path on a filesystem supporting hard links. Leave the input unchanged until
the command returns. Allow space for both files during the rollout.

```sh
base=data/research/serving-compact-20261216/manabi-contemporary-learner-k80-en.compact.sqlite3
candidate=data/research/serving-compact-20261216/manabi-contemporary-learner-k80-en.v3.sqlite3
uv run --locked python -m manabi_sentence_db.repack_compact "$base" "$candidate" --workers 8 --level 16
uv run --locked python benchmarks/verify_compact_storage.py "$base" "$candidate" --workers 6
uv run --locked python benchmarks/compact_storage.py --baseline "$base" --candidate "$candidate" --rounds 100
```

The level controls offline text compression. The default of 13 prioritizes
build time. The measured build used 16. Worker count controls parallel CPU
and memory use. Each worker handles contiguous batches of 16,384 sentences.
The converter verifies SQLite integrity, computes a SHA-256 digest, and checks
up to 256 sampled sentences before publishing the output with a no-overwrite
hard link. Run the full comparison before activating a new generation.

The full comparison checks text, ordinals, context flags, primary work IDs
and additional occurrences for every SID. It compares the decoded payloads
of work blocks, translations and cold terms, plus the hot postings, licenses,
source rows and corpus metadata. The benchmark checks the returned objects
as well as the timing of each operation.

Deploy the updated `CompactCorpusReader` before selecting a v3 file. It
also reads v2, so rolling back only requires selecting the original file.
An old reader cannot read v3. Use the served file as an immutable generation
and switch paths atomically. The build command leaves the active path alone.

## What changed on disk

* Each 32-sentence block stores UTF-16LE Japanese text under Zstandard with a
  dictionary trained across the corpus. Fixed-width metadata columns embed
  primary work numbers as deltas from a block base. This removes one
  predecessor search for every result. The reader uses presence flags to
  skip unnecessary translation and extra-citation lookups.
* Groups of 128 SIDs store the additional occurrences as deltas of work
  numbers and unsigned ordinals, with a length directory. Empty groups use
  no rows. Retrieving a primary citation never reads this table.
* Work records and rare-term blocks have separately trained dictionaries.
  Reader threads share the dictionary objects for one file generation and
  retain private decompression contexts. A file replacement invalidates
  dictionary reuse. Small input files can use dictionary-free frames.
* SQLite uses 32 KiB pages. The indexed term and hot posting payload live
  in a rowid table so large postings support incremental BLOB reads. A search
  fetches the skip directory and only the chunks it visits. Short lists stay
  on the ordinary single-query path.

## I+1 scope

The Django I+1 endpoint examines a JMdict vocabulary index and hydrates
eligible occurrences from its own serving schema. It does not query this
SQLite file. The benchmark isolates the comparable work of fetching 20
primary citations and a scattered page of 100. It excludes vocabulary
matching, Django, network time and cursor handling. The compact SID is local
to a corpus generation. Do not treat it as a Django row ID without an
explicit mapping.

## 2026-12-19 qualification

The 61,196,048-sentence learner generation fell from **6,599,606,272 to
4,737,990,656 bytes** (107.84 to 77.42 bytes per sentence). Savings were
1,861,615,616 bytes, **28.21%**. The measured file was built in 5m 54s.
Its SHA-256 is
`ab6d28f9c93d9a5cab551202801fa90ce631c2b183d8037b19b16cf003ddc1a6`.

| Component, decimal MB including SQLite pages | v2 | v3 |
| --- | ---: | ---: |
| Text, including primary work lookup | 3,722.35 | 2,554.89 |
| Additional occurrences | 454.23 | 131.30 |
| Work records | 675.92 | 483.03 |
| Hot postings including index | 1,270.92 | 1,098.06 |
| Rare-term blocks | 449.92 | 436.40 |
| Translations | 25.76 | 25.72 |

Dictionaries and other metadata account for most of the remaining 8.6 MB
in v3. Even the text and search indexes alone total 4.09 GB. Halving v2
would require another 1.44 GB of savings.

SQLite integrity and the full audit passed. All 61,196,048 sentences and
32,929,601 additional occurrences matched, along with all 12 licenses,
47 sources, 248,647 translation rows, 220,332 work blocks, 300,756 cold
term blocks and 239,800 hot postings. No corpus rows were pruned.

### Latency in milliseconds

The table uses the original v2 reader from `6dee9de` as the baseline via
the benchmark's `baseline_reader` argument. The CLI uses the current reader
for both files by default, so shared optimizations such as contiguous source
ranges apply to both sides there. The 100 paired rounds alternated order.
All measured response objects matched, including ranking, spans and citations.
The benchmark used Python 3.13.5, SQLite 3.47.1 and zstandard 0.25.0 on the
same Mac, with default reader caches and no OS cache flush. Fresh means
empty per-reader caches. Repeat measures the same call immediately afterward.
Times exclude construction, HTTP and application-level caching.

| Workload | Fresh p50, v2 → v3 | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 2.423 → 1.995 | 2.723 → 2.314 | 0.701 → 0.679 | 0.772 → 0.744 |
| common_term | 3.784 → 2.000 | 4.241 → 2.234 | 2.114 → 0.972 | 2.556 → 1.076 |
| source | 10.114 → 2.883 | 10.746 → 3.226 | 7.715 → 1.540 | 8.196 → 1.678 |
| rare | 2.503 → 1.964 | 2.852 → 2.345 | 0.483 → 0.442 | 0.549 → 0.488 |
| cold_term | 2.789 → 2.155 | 3.074 → 2.479 | 0.311 → 0.240 | 0.353 → 0.276 |
| common_translation | 12.976 → 12.530 | 13.638 → 13.328 | 11.618 → 11.541 | 12.091 → 11.905 |
| japanese_inflection | 3.387 → 2.411 | 3.754 → 2.687 | 0.803 → 0.709 | 0.932 → 0.775 |
| english_phrase | 5.692 → 1.353 | 6.223 → 1.555 | 4.662 → 0.566 | 5.047 → 0.626 |
| filtered | 18.060 → 16.248 | 19.404 → 17.311 | 14.220 → 14.256 | 14.937 → 14.872 |
| paging | 10.509 → 7.510 | 11.747 → 8.075 | 2.955 → 2.889 | 3.237 → 3.137 |
| multiple_terms | 5.683 → 5.162 | 6.201 → 5.683 | 3.744 → 3.578 | 3.971 → 3.895 |
| exclusion | 2.132 → 1.747 | 2.365 → 1.999 | 0.767 → 0.714 | 0.877 → 0.780 |
| mixed_language | 4.542 → 2.174 | 4.934 → 2.510 | 3.982 → 1.713 | 4.333 → 1.890 |
| scattered_reads | 6.619 → 4.446 | 7.241 → 5.012 | 1.350 → 0.481 | 1.622 → 0.537 |
| primary_citation_hydration | 1.185 → 0.929 | 1.366 → 1.080 | 0.191 → 0.150 | 0.210 → 0.162 |
| scattered_100_citations | 8.233 → 5.811 | 9.093 → 6.558 | 1.106 → 0.481 | 1.296 → 0.523 |

Every fresh median and all measured p95s improved. The filtered repeat median
rose by 0.036 ms (0.25%). These measurements describe this host and query
mix. They do not establish a latency guarantee under concurrent traffic.
In a separate open-and-close check the first reader took 3.43 ms for v2
and 5.48 ms for v3. Median times over the next 100 opens were 0.98 and
0.99 ms. Reuse open readers and warm the new generation before a switch.
