# Compact sentence storage

The v3 repacker takes one immutable `compact-serving-v2` SQLite file built with
`zstd-postings`. It creates a new file alongside the original. Sentence IDs,
source ordering, translations, context boundaries, licensing, ordinals, ranking
and posting lists are preserved. The repacker requires no normalized archives
and adds no runtime dependencies.

The optional [v4 refinement](#v4-refinement) uses the verified v3 file as input.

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

## V4 refinement

To build the next format, start with the verified v3 file above. Retain
v2 for the exhaustive comparison. The two conversions are separate so
existing v3 installations can skip the first one.

```sh
refined=data/research/serving-compact-20261216/manabi-contemporary-learner-k80-en.v4.sqlite3
uv run --locked python benchmarks/compact_candidates.py "$candidate"
uv run --locked python -m manabi_sentence_db.repack_compact "$candidate" "$refined" --refine --workers 8 --level 16
uv run --locked python benchmarks/verify_compact_storage.py "$base" "$refined" --workers 6
uv run --locked python benchmarks/compact_storage.py --baseline "$candidate" --candidate "$refined" --rounds 100
```

Upgrade the reader before selecting a v4 file. The reader still handles
v2 and v3. No active path changes during refinement.

### Layout experiments

* [Zstandard's training guidance](https://github.com/facebook/zstd/blob/dev/lib/zdict.h)
  recommends samples resembling the data being compressed. The screen
  sampled 36,000 text blocks, trained separate dictionaries by source family
  and held out 3,597 blocks. Their v3 frames totaled 4,641,665 bytes.
  With a 384 KiB cap per family this fell to 4,587,978 bytes. With caps of
  2 and 3 MiB the totals were 4,250,091 and 4,216,716. These sample figures
  exclude dictionaries and selectors. The finished file includes both.
  V4 selects the text family by the first sentence in each 32-sentence
  block and the work family by the first row in each 32-work block.
  A one-byte selector identifies the dictionary when reading. Work and
  rare-term compression use level 15. The CLI level applies to text.
* [Front coding](https://en.wikipedia.org/wiki/Incremental_encoding) stores
  the common prefix length and the remaining bytes. V4 uses each block's
  SQLite key as its reference. Prefixes may split UTF-8 sequences. The
  reader compares encoded bytes and uses the length directory to retrieve
  the posting. On 2,506 held-out blocks this used 2,789,425 compressed bytes,
  down from 3,145,837. Using the previous word saved more but required
  reconstructing a chain of earlier entries. Moving the blobs out of the
  SQLite key index also limits spillover onto overflow pages.
* The [partitioned Elias–Fano paper](https://doi.org/10.1145/2600428.2609615)
  motivated a size screen for high-frequency postings. On 8,206 chunks
  representing 16,666,764 IDs, v3 used 20,642,761 payload bytes. A model
  using the best of fixed partitions of 128, 512 or the entire chunk
  estimated 21,526,160 bytes. Allowing a bitmap or the v3 codec per chunk
  lowered that to 20,205,953. The model omits new seek structures and does
  not implement the paper's optimal partitioning algorithm. We kept the
  existing format. The reader now filters sorted candidates one skip range
  at a time and stops decoding unfiltered exact searches at the requested
  prefix. These query changes benefit earlier formats too.

### V4 qualification on 61,196,048 sentences

The final SQLite file is **4,436,918,272 bytes** (72.50 bytes per sentence).
It saves 301,072,384 bytes versus v3 (6.35%) and 2,162,688,000 bytes versus
v2 (32.77%). The halfway target is another 1.14 GB away. The SHA-256 digest
is `f1944c9f5d94844a996ef9a9ae4ce80130cfe2a8626075c303ab90dc6c109772`.

| Component including SQLite indexes, decimal MB | v3 | v4 |
| --- | ---: | ---: |
| Text | 2,554.89 | 2,320.60 |
| Work records | 483.03 | 475.69 |
| Rare-term blocks | 436.40 | 360.38 |
| Frequent-term postings | 1,098.06 | 1,097.30 |
| Dictionaries and metadata | 8.45 | 25.79 |
| Additional occurrences | 131.30 | 131.30 |
| Translations | 25.72 | 25.72 |

The initial v4 build took 5m 59s and occupied 4,416,634,880 bytes with
64 works per block. Scattered reads slowed down. A 2,400-block comparison
showed that halving the work block size cut median single-row decode time
from 14.72 to 8.33 microseconds. The final build reused the unchanged text
and term payloads and spent 20.28 MB more on smaller work blocks. The full
audit compared this final file directly to v2, joining adjacent halves to
check the original work payloads. All sentence data, extra citations,
translations, licenses, sources, work records and posting lists matched.

### V3 and v4 latency in milliseconds

The baseline uses the untouched v3 reader from `8724eae` via the
`baseline_reader` argument. The candidate uses the updated reader on v4.
The benchmark ran 100 paired rounds using the same protocol as the v3
qualification. Every result object matched. The CLI uses the updated reader
on both sides, which isolates storage effects but gives v3 the new query
optimizations too.

| Workload | Fresh p50, v3 → v4 | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 1.890 → 1.466 | 2.136 → 1.752 | 0.675 → 0.302 | 0.747 → 0.339 |
| common_term | 1.935 → 1.534 | 2.280 → 1.717 | 0.941 → 0.594 | 1.028 → 0.643 |
| source | 2.714 → 2.497 | 3.053 → 2.762 | 1.482 → 1.339 | 1.574 → 1.478 |
| rare | 1.894 → 1.658 | 2.129 → 1.900 | 0.446 → 0.287 | 0.505 → 0.319 |
| cold_term | 2.131 → 2.047 | 2.430 → 2.290 | 0.243 → 0.195 | 0.274 → 0.216 |
| common_translation | 12.338 → 3.041 | 13.133 → 3.360 | 11.402 → 2.089 | 11.923 → 2.273 |
| japanese_inflection | 2.262 → 1.877 | 2.612 → 2.085 | 0.701 → 0.381 | 0.756 → 0.438 |
| english_phrase | 1.284 → 1.225 | 1.449 → 1.397 | 0.565 → 0.528 | 0.621 → 0.581 |
| filtered | 15.929 → 7.581 | 16.848 → 8.138 | 14.031 → 5.790 | 14.792 → 6.168 |
| paging | 7.314 → 7.105 | 8.084 → 7.743 | 2.856 → 2.807 | 3.045 → 3.007 |
| multiple_terms | 5.063 → 4.193 | 5.466 → 4.536 | 3.573 → 2.717 | 3.856 → 2.915 |
| exclusion | 1.683 → 1.270 | 1.965 → 1.485 | 0.707 → 0.334 | 0.748 → 0.369 |
| mixed_language | 2.126 → 2.085 | 2.355 → 2.252 | 1.696 → 1.684 | 1.846 → 1.796 |
| scattered_reads | 4.311 → 3.791 | 4.825 → 4.254 | 0.478 → 0.473 | 0.568 → 0.514 |
| primary_citation_hydration | 0.879 → 0.817 | 1.040 → 0.916 | 0.149 → 0.148 | 0.160 → 0.161 |
| scattered_100_citations | 5.622 → 4.935 | 6.478 → 5.563 | 0.478 → 0.477 | 0.542 → 0.516 |

All 16 fresh medians and p95s improved. The repeated 20-citation p95 was
0.001 ms higher. An additional comparison matched 3,000 complete random
sentence reads and 500 searches with varied sorting, limits and offsets.
For 250 random hot terms, median latency was 1.100 → 0.972 ms. For 250
random rare-block leading terms, the median rose from 0.052 to 0.059 ms
and p95 fell from 0.503 to 0.499 ms. These are single-host measurements.

First open and close took 5.35 → 11.04 ms in a separate check.
Subsequent opens had medians of 0.916 → 0.924 ms over 100 iterations.
Budget for the larger per-generation dictionary set and warm each process
before routing traffic to it. The citation benchmarks still exclude the
separate I+1 vocabulary search.
