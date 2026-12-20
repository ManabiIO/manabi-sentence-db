# Compact sentence storage

**V10 retains all 61,196,048 sentences in 2,829,352,960 bytes** (2.829 GB,
2.635 GiB). The self-contained SQLite file is 57.13% smaller than the
6,599,606,272-byte original. It saves another 87,982,080 bytes against
[the smallest v9 build](#v9-with-refitted-phrase-pairs). Search stays on
disk with mapping disabled.

## V10 context codes and linked sentence headers

The verified file is `manabi-contemporary-learner-k80-en.v10.sqlite3`.
SHA-256 is `29446c5685ea7d36b21c81c374123f4e83475ed999d7723d4f0b4785b5ca8917`.
This is schema 110. Upgrade the reader and native extension together before
switching the database. They also read earlier formats. Keep v9 available
for rollback. This work leaves the deployment unchanged.

* Each eight-sentence restart begins with a fixed context. After each phrase,
  the last UTF-16 unit selects one of 16 prefix tables. Frequent phrases get
  individual codes. Less common phrases share a code with similarly frequent
  phrases that start in the same character class. A fixed-width rank selects
  the phrase within that group. The tables share the same text expansions.
  Nearby matches also use truncated binary to encode copy distances.
* The previous row's continuation flag can imply the next work and ordinal.
  Otherwise the header encodes a work boundary alongside the flags, with
  separate predictions for source changes and ordinal gaps. Conversion
  checks reconstruction and retains the previous representation when
  needed. Odd header lengths identify the new representation.
* Re-encoding the text cut payloads by 56.17 MB. New headers saved another
  27.96 MB before SQLite page packing. The new dictionaries live in four
  independent metadata records and load once per generation across threads.
  Posting lists, filters, restart sizes, ranking and page boundaries in the
  search results are unchanged.
* An early read can stop after the requested row and the following row.
  Reading a later row of that group can require a second decode. Whole-group
  verification and intersection scans still decode the complete restart.

| SQLite component | v9 pairs MB | v10 MB |
| --- | ---: | ---: |
| Text and primary work references | 1,713.50 | 1,625.72 |
| Models and metadata | 10.91 | 10.72 |
| All other pages, including the lock-byte page | 1,192.92 | 1,192.92 |
| **Total** | **2,917.34** | **2,829.35** |

### V10 reader follow-up

This is a reader-only update to the original v10 commit `f4191de`. The
database, schema and SHA-256 above are unchanged. Rebuild the extension
in a fresh directory. The existing index cache now also holds the first
exact intersections for multi-term queries. Both exact and grouped
results share the same 16 entries, each capped at 1,024 four-byte IDs.
Each query still applies its own filters, ranking and page limits.
Single terms retain their short streaming reads.

The native reader now uses a fixed 587-byte buffer to reconstruct a header.
Short final blocks fall back to the original encoding. Linked headers
reject gaps that reconstruct the reserved wide-column value. Comparing
the old and new readers byte for byte matched all 1,903,289 linked and
5,232 stream headers in v10 and 1,681,707 stream headers in v9 pairs.

The following comparison used 500 alternating pairs for each workload on
the same v10 database. The first query uses empty reader caches. Repeat
runs issue the same query again on that reader. The times exclude opening
the database. The original and updated readers returned identical results.

| Workload | Fresh p50, original → updated (ms) | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| common_term | 1.572 → 1.578 | 2.328 → 2.217 | 0.218 → 0.223 | 0.353 → 0.386 |
| multiple_terms | 2.257 → 2.263 | 3.135 → 3.228 | 0.583 → 0.305 | 0.897 → 0.492 |
| filtered | 4.034 → 4.004 | 5.274 → 5.150 | 1.812 → 0.341 | 2.354 → 0.517 |
| common_translation | 2.289 → 2.279 | 3.074 → 3.017 | 1.022 → 0.250 | 1.575 → 0.376 |
| mixed_language | 0.957 → 0.971 | 1.472 → 1.372 | 0.264 → 0.123 | 0.424 → 0.248 |

In a separate 50-pair run across all 19 workloads, median fresh latency
improved for 16. Fetching 20 primary citations by ID took 1.011 → 0.966 ms.
This covers the SQLite portion of I+1 retrieval. We also compared 232
searches while varying pages, sort order, translations and exclusions
on persistent readers. All responses matched.

Two separate process runs per version measured peak RSS of 81.9–85.5 MB
before and 81.0–81.6 MB after for one reader. Eight readers peaked at
140.0–141.3 MB before and 140.0–141.1 MB after. Concurrent wall p95 rose
from 344.7 to 396.2 ms in one pair and 426.2 to 457.1 ms in the other.
The shared host varied in load. Each thread ran six rounds of 16 searches
and 500 random primary citations per round.

A follow-up kept both versions open in one process and alternated
their order each round, synchronizing eight threads at each switch.
Each version saw identical queries and citation IDs in each of ten
rounds. Across 1,280 searches per version, wall p50 was
84.8 → 77.7 ms, p95 was 381.6 → 363.4 ms and p99 was 802.5 → 1,007.1 ms.
The concurrent measurements do not establish a general latency improvement.

### Reproduce v10

Start with the v9 pairs file and use fresh output paths. Training reuses
the deterministic 105,000-block sample and its 10% holdout. The measured
file was assembled in stages. The integrated trainer reproduced all four
codebooks byte for byte. SQLite page layout can vary between builds.

```sh
mkdir -p build
native="$PWD/build/compact-v10"
uv run --locked python -m manabi_sentence_db.build_phrase_codec "$native"
export PYTHONPATH="$native${PYTHONPATH:+:$PYTHONPATH}"
stem=data/research/serving-compact-20261216/manabi-contemporary-learner-k80-en
before="$stem.v9-pairs.sqlite3"
target="$stem.v10.sqlite3"
uv run --locked python -m manabi_sentence_db.repack_compact "$before" "$target" --context-phrases --workers 7
uv run --locked python benchmarks/verify_compact_storage.py "$before" "$target" --workers 6
uv run --locked python benchmarks/compact_storage.py --baseline "$before" --candidate "$target" --rounds 50
uv run --locked python benchmarks/compact_memory.py "$target"
uv run --locked python benchmarks/compact_memory.py "$target" --readers 8 --rounds 12 --citations 500
```

SQLite integrity and 3,000 sampled reads passed. The full v9 comparison
verified every sentence and its provenance, all 239,800 frequent lists,
300,756 rare blocks, 18,798 fences, 440,663 work blocks, 375,709 additional
citation blocks, 248,647 translation records, sources, licenses and retained
metadata. Lean v6 parity checks also matched on 3,000 random reads, 6,000
rare keys, 750 searches, 200 deeper pages and 14 broad queries.

### Original v10 serving measurements

Three fresh processes each ran 16 queries and 7,100 random citation reads.
Peak memory including Python was 80.8, 84.0 and 84.8 MB. Eight threads
in one process peaked at 139.2 MB. The corresponding v9 measurements were
83.0 MB for the median single reader and 141.1 MB for eight threads.
Median open time was 91.9 ms. The measurements exclude OS file cache and
are from separate runs on a shared Mac.

Over twelve rounds of 16 queries and 500 random citation reads per thread,
eight-reader RSS went from 139.8 to 140.9 MB. Search wall p50/p95 was
59.6/283.6 ms, compared with 51.5/248.3 ms in the earlier v9 run.
These concurrent runs were unpaired. Host load varied substantially.

The paired comparisons below use 50 alternating rounds per workload,
archived baseline readers and their corresponding native extensions.
They exclude connection setup. A fresh reader has empty query caches.
All responses matched. The CLI above uses the current reader on both sides.

* Against the original v2, all 19 fresh and repeated medians improved.
  CPU p95 also improved for all 19. Two fresh wall p95 values rose in the
  50-round trial. On longer paired runs the cold term improved from 8.184
  to 5.507 ms in 500 pairs, and primary citations from 6.546 to 5.611 ms
  in 1,000 pairs.
* Against v9 pairs, fresh medians improved for 14 of 19 wall timings and
  15 of 19 CPU timings. Repeated medians improved for 10 wall timings and
  14 CPU timings. A separate 1,000-pair test of the 20-result primary
  citation page measured fresh wall p50/p95 of 1.465/3.398 ms on v9 and
  1.383/3.376 ms on v10. CPU p95 rose from 2.503 to 2.574 ms. This measures
  SQLite hydration for existing IDs. The separate I+1 vocabulary index
  and end-to-end API are outside the test.

In 500 alternating pairs per query, fresh-reader wall p95 improved for four
of six workloads. It rose 0.86 ms for multi-term queries and 0.18 ms for
common terms. CPU p95 fell for all six. All times below are in milliseconds.

| Workload | Wall p50, v9 pairs → v10 | Wall p95 | CPU p50 | CPU p95 |
| --- | ---: | ---: | ---: | ---: |
| common_term | 2.572 → 2.516 | 6.087 → 6.270 | 2.316 → 2.223 | 4.073 → 3.831 |
| source | 5.145 → 5.016 | 11.538 → 11.011 | 4.370 → 4.289 | 7.465 → 6.917 |
| cold_term | 3.671 → 3.750 | 8.549 → 7.573 | 3.220 → 3.183 | 5.402 → 5.101 |
| japanese_inflection | 3.985 → 3.663 | 9.100 → 8.115 | 3.375 → 3.156 | 5.644 → 5.640 |
| filtered | 6.858 → 6.744 | 14.579 → 14.450 | 5.750 → 5.553 | 9.495 → 9.335 |
| multiple_terms | 3.835 → 3.759 | 8.958 → 9.821 | 3.305 → 3.202 | 5.833 → 5.404 |

| Workload | Fresh p50, v2 → v10 (ms) | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 4.587 → 3.150 | 12.663 → 6.881 | 1.310 → 0.395 | 3.166 → 1.212 |
| common_term | 7.361 → 2.562 | 16.118 → 5.546 | 4.500 → 0.372 | 9.898 → 1.363 |
| source | 24.226 → 5.406 | 42.707 → 11.608 | 15.132 → 1.335 | 34.893 → 2.903 |
| rare | 5.257 → 3.103 | 17.033 → 8.684 | 0.944 → 0.352 | 2.877 → 0.987 |
| cold_term | 5.948 → 4.152 | 11.785 → 16.440 | 0.647 → 0.330 | 2.230 → 1.007 |
| common_translation | 28.528 → 4.060 | 49.447 → 9.812 | 23.854 → 1.691 | 50.178 → 4.211 |
| japanese_inflection | 7.720 → 4.088 | 15.847 → 9.933 | 1.598 → 0.616 | 4.333 → 1.777 |
| english_phrase | 11.740 → 2.627 | 21.529 → 9.781 | 9.617 → 1.046 | 17.589 → 2.760 |
| filtered | 36.921 → 7.280 | 71.527 → 16.352 | 27.452 → 3.238 | 55.846 → 7.048 |
| paging | 23.904 → 10.503 | 64.443 → 21.236 | 5.987 → 2.021 | 13.238 → 4.177 |
| multiple_terms | 12.420 → 4.031 | 29.236 → 9.960 | 7.523 → 1.079 | 23.701 → 1.841 |
| exclusion | 4.455 → 2.483 | 11.720 → 6.786 | 1.642 → 0.482 | 3.831 → 1.218 |
| mixed_language | 9.414 → 1.829 | 17.902 → 3.860 | 7.869 → 0.454 | 16.033 → 1.392 |
| three_terms | 373.588 → 63.376 | 727.108 → 138.419 | 367.948 → 1.220 | 702.988 → 2.675 |
| deep_intersection | 90.522 → 55.425 | 159.678 → 107.212 | 42.678 → 2.845 | 92.755 → 5.178 |
| mixed_group_sizes | 12.050 → 8.994 | 35.169 → 14.909 | 6.627 → 0.810 | 14.744 → 2.149 |
| scattered_reads | 14.248 → 7.490 | 33.125 → 19.648 | 2.712 → 0.686 | 7.654 → 1.784 |
| primary_citation_hydration | 2.402 → 1.756 | 5.832 → 6.342 | 0.316 → 0.086 | 0.863 → 0.213 |
| scattered_100_citations | 19.464 → 9.984 | 46.119 → 30.491 | 2.187 → 0.502 | 8.549 → 1.433 |

| Workload | Fresh p50, v9 pairs → v10 (ms) | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 3.845 → 3.804 | 8.522 → 7.906 | 0.408 → 0.395 | 1.179 → 1.329 |
| common_term | 2.787 → 3.216 | 6.417 → 7.722 | 0.328 → 0.345 | 1.223 → 1.388 |
| source | 6.293 → 6.928 | 13.659 → 15.042 | 1.589 → 1.614 | 6.432 → 3.693 |
| rare | 5.507 → 3.867 | 11.130 → 8.092 | 0.409 → 0.365 | 1.759 → 1.691 |
| cold_term | 4.685 → 4.621 | 10.901 → 11.105 | 0.361 → 0.320 | 1.293 → 1.450 |
| common_translation | 4.987 → 4.263 | 9.607 → 11.100 | 2.013 → 1.891 | 4.332 → 5.310 |
| japanese_inflection | 4.657 → 5.061 | 13.078 → 10.780 | 0.554 → 0.737 | 2.359 → 3.762 |
| english_phrase | 3.725 → 3.355 | 8.742 → 7.351 | 1.283 → 0.959 | 3.494 → 2.960 |
| filtered | 8.561 → 8.587 | 16.200 → 17.133 | 3.294 → 3.514 | 7.397 → 10.689 |
| paging | 14.832 → 12.733 | 25.836 → 25.972 | 2.558 → 2.169 | 4.745 → 4.399 |
| multiple_terms | 4.808 → 5.008 | 9.509 → 26.439 | 1.103 → 0.913 | 6.256 → 2.979 |
| exclusion | 3.704 → 2.860 | 7.870 → 7.501 | 0.549 → 0.500 | 1.537 → 2.092 |
| mixed_language | 1.916 → 1.908 | 4.948 → 4.836 | 0.428 → 0.455 | 1.194 → 2.012 |
| three_terms | 81.400 → 75.560 | 133.811 → 119.844 | 1.149 → 1.194 | 3.860 → 3.215 |
| deep_intersection | 72.694 → 61.454 | 132.848 → 128.563 | 3.238 → 3.288 | 8.363 → 8.221 |
| mixed_group_sizes | 10.239 → 10.193 | 30.015 → 23.300 | 0.866 → 0.783 | 3.594 → 2.708 |
| scattered_reads | 10.311 → 8.552 | 17.175 → 22.666 | 0.801 → 0.853 | 2.893 → 1.982 |
| primary_citation_hydration | 1.724 → 1.679 | 5.056 → 5.597 | 0.082 → 0.087 | 0.421 → 0.633 |
| scattered_100_citations | 10.676 → 10.550 | 28.780 → 21.444 | 0.490 → 0.428 | 2.596 → 2.585 |

## V9 with refitted phrase pairs

The 2,917,335,040-byte file is `manabi-contemporary-learner-k80-en.v9-pairs.sqlite3`.
SHA-256 is `4594292a0592a22474ebb558c7d29153c2b493dd4781496c6f48d07be8519d8c`.
It retains schema 109 and works with the original v9 reader. Keep the
previous file available during rollout. No deployment switch is included.

| SQLite component | First v9 MB | Repacked v9 MB |
| --- | ---: | ---: |
| Text and primary work references | 1,778.42 | 1,713.50 |
| Rare postings | 268.34 | 269.91 |
| Models and metadata | 15.56 | 10.91 |
| All other pages | 923.01 | 923.01 |
| **Total** | **2,985.33** | **2,917.34** |

[OnPair](https://arxiv.org/abs/2508.02280) motivated testing learned
substrings for independent short records. [OptFSST](https://arxiv.org/abs/2607.11271)
also discusses fast string decoding. The measured results here use our
existing canonical Huffman format. Neither paper benchmarks this corpus.

* Sample the same 105,000 blocks as v9, holding out every tenth block.
  Within each source family, count adjacent phrase IDs. A saturating
  counter table screens out infrequent pairs before exact counting.
  Rank the candidates by estimated bit savings, then parse the training
  data again. Only phrases actually selected by the second parse earn
  weight in the final tables. The refit reproduced all four experimental
  books byte for byte. Training alone peaked at 883 MB on the build host.
* The four books saved an estimated 64 MB of encoded text on the held-out
  sample extrapolated to the corpus. The full first stage produced
  2,920,185,856 bytes. All 46 remaining v5 frames were transcoded so
  the old reader needs only a minimal fallback table. Mixed-source headers
  retain their variable-length prefix. Restarts remain eight rows apart.
* A second pass shrinks the largest remaining Zstandard text dictionary
  from 3 MiB to 128 KiB. Only 7,360 rare-term blocks still needed a
  spelling dictionary or a legacy frame. Recompressing those without
  shared dictionaries costs 1.57 MB of pages and retires 2.81 MB of
  dictionaries. The index resolution, skip ranges and ranking are unchanged.
* The reader loads the largest compressed books first. Its primary
  lookup table has 2,048 entries per book. Short expansions use padded
  loads and bounded stores, with forward copies for overlapping matches.

### Build and verify the smaller v9 file

Use fresh output paths and allow space for both stages. Start with
[the first v9 file](#v9-source-specific-compression).

```sh
native="$PWD/build/compact-v9-pairs"
uv run --locked python -m manabi_sentence_db.build_phrase_codec "$native"
export PYTHONPATH="$native${PYTHONPATH:+:$PYTHONPATH}"
stem=data/research/serving-compact-20261216/manabi-contemporary-learner-k80-en
before="$stem.v9.sqlite3"
stage="$stem.v9-refit.sqlite3"
target="$stem.v9-pairs.sqlite3"
uv run --locked python -m manabi_sentence_db.repack_compact "$before" "$stage" --phrase-pairs --workers 7
uv run --locked python -m manabi_sentence_db.repack_compact "$stage" "$target" --lean --workers 5 --level 15
uv run --locked python benchmarks/verify_compact_storage.py "$before" "$target" --workers 6
uv run --locked python benchmarks/compact_storage.py --baseline "$before" --candidate "$target" --rounds 50
uv run --locked python benchmarks/compact_memory.py "$target"
uv run --locked python benchmarks/compact_memory.py "$target" --readers 8 --rounds 12 --citations 500
```

The audit compared every decoded sentence and its provenance, all 300,756
rare blocks, 18,798 fences, 239,800 frequent lists, 440,663 work blocks,
375,709 additional citation blocks, 248,647 translation rows, sources,
licenses and preserved metadata. SQLite integrity and 3,000 sampled reads
passed. Comparisons with lean v6 matched on 3,000 random reads, 6,000 rare
keys, 750 searches, 200 deeper pages and 14 broad queries. The archived v9
reader also matched the new reader on 16 searches and 1,000 random reads
using the new file.

### Repacked v9 serving measurements

Three fresh processes running 16 queries and 7,100 random primary citation
reads peaked at 82.8, 83.0 and 85.4 MB including Python. Eight readers in
one process peaked at 141.1 MB. Previous v9 measurements were 84.3 MB
for the median single reader and 145.9 MB for eight. Median open time
was 128.2 ms, up from 107.9 ms in the earlier run. These are separate runs
on a shared Mac, excluding the external filesystem cache. During twelve
rounds of 16 queries and 500 random citation reads per thread, eight-thread
RSS went from 141.6 to 142.6 MB. Search wall p50/p95 was 51.5/248.3 ms.

Across 50 alternating pairs per workload, every response matched. Against
the original v2 all 19 queries and read batches improved in both wall and
CPU p50 and p95 with fresh and repeated readers. Against the first v9,
fresh wall medians improved in 13 of 19 and CPU medians in 16 of 19.
Repeated wall medians improved in 8 of 19. In particular the filtered
query's fresh wall p95 rose from 13.2 to 19.8 ms, even as median CPU was
essentially unchanged at 4.98 ms. Host load varied substantially.

The comparison used archived baseline readers with their own native
extensions where applicable. It excluded open time and preceded the final
change to book loading order. The CLI above uses the current reader on both
sides. A separate 1,000-pair check after the load-order change measured a
20-result primary citation page against the first v9. Fresh wall p50 fell
from 1.316 to 1.258 ms and p95 from 3.663 to 3.427 ms. P99 rose from
5.764 to 5.881 ms. This measures SQLite hydration for existing IDs.
The separate I+1 vocabulary index and end-to-end API are outside this test.

| Workload | Fresh p50, v2 → repacked v9 (ms) | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 3.663 → 2.231 | 14.203 → 7.027 | 1.084 → 0.309 | 4.549 → 0.987 |
| common_term | 5.663 → 2.096 | 15.207 → 6.115 | 3.680 → 0.284 | 9.403 → 0.971 |
| source | 15.657 → 3.573 | 52.331 → 13.988 | 10.952 → 0.989 | 41.124 → 3.055 |
| rare | 4.058 → 2.552 | 18.128 → 8.946 | 0.729 → 0.288 | 1.854 → 0.814 |
| cold_term | 4.601 → 2.882 | 13.320 → 6.565 | 0.469 → 0.261 | 0.884 → 0.719 |
| common_translation | 19.006 → 3.040 | 58.822 → 7.839 | 16.310 → 1.282 | 33.428 → 3.551 |
| japanese_inflection | 5.375 → 3.070 | 13.519 → 8.309 | 1.100 → 0.469 | 3.642 → 1.306 |
| english_phrase | 9.003 → 2.046 | 24.633 → 8.704 | 7.200 → 0.677 | 23.827 → 1.951 |
| filtered | 27.057 → 5.391 | 64.563 → 13.554 | 20.088 → 2.420 | 46.974 → 6.216 |
| paging | 16.953 → 8.305 | 39.906 → 14.483 | 4.406 → 1.504 | 10.852 → 3.649 |
| multiple_terms | 8.693 → 2.905 | 22.839 → 9.139 | 5.356 → 0.706 | 12.749 → 1.494 |
| exclusion | 3.227 → 2.032 | 13.632 → 9.275 | 1.103 → 0.386 | 2.495 → 1.028 |
| mixed_language | 6.901 → 1.186 | 12.308 → 5.942 | 5.712 → 0.340 | 14.864 → 0.571 |
| three_terms | 265.478 → 45.657 | 698.298 → 89.207 | 273.063 → 0.775 | 1763.838 → 2.862 |
| deep_intersection | 68.112 → 41.428 | 259.557 → 146.652 | 33.283 → 2.092 | 201.604 → 4.976 |
| mixed_group_sizes | 9.833 → 6.433 | 42.530 → 15.684 | 5.223 → 0.591 | 16.431 → 1.204 |
| scattered_reads | 10.937 → 5.312 | 38.344 → 18.116 | 2.277 → 0.514 | 7.152 → 1.682 |
| primary_citation_hydration | 1.862 → 1.205 | 5.539 → 4.543 | 0.259 → 0.069 | 0.669 → 0.181 |
| scattered_100_citations | 14.470 → 7.141 | 49.201 → 15.736 | 1.773 → 0.376 | 6.339 → 0.867 |

| Workload | Fresh p50, v9 → repacked v9 (ms) | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 2.400 → 1.986 | 5.111 → 4.693 | 0.300 → 0.270 | 1.031 → 0.842 |
| common_term | 2.096 → 2.172 | 5.567 → 4.328 | 0.275 → 0.273 | 1.591 → 0.728 |
| source | 4.112 → 4.366 | 9.964 → 7.845 | 0.949 → 0.891 | 2.786 → 2.640 |
| rare | 2.800 → 2.757 | 5.678 → 7.421 | 0.293 → 0.283 | 1.034 → 0.767 |
| cold_term | 3.323 → 3.388 | 12.366 → 7.772 | 0.246 → 0.253 | 1.125 → 1.239 |
| common_translation | 3.052 → 2.789 | 6.723 → 6.390 | 1.260 → 1.179 | 3.197 → 3.460 |
| japanese_inflection | 3.086 → 2.912 | 6.736 → 7.700 | 0.428 → 0.433 | 1.096 → 1.644 |
| english_phrase | 2.194 → 2.030 | 6.322 → 5.355 | 0.630 → 0.686 | 2.318 → 1.962 |
| filtered | 5.614 → 5.906 | 13.192 → 19.817 | 2.223 → 2.449 | 5.048 → 5.027 |
| paging | 10.061 → 9.382 | 22.340 → 29.850 | 1.462 → 1.636 | 3.715 → 4.268 |
| multiple_terms | 3.280 → 2.982 | 9.508 → 8.376 | 0.689 → 0.748 | 1.969 → 2.108 |
| exclusion | 2.204 → 1.960 | 4.766 → 4.706 | 0.388 → 0.378 | 1.126 → 0.701 |
| mixed_language | 1.227 → 1.366 | 2.973 → 3.932 | 0.325 → 0.320 | 1.015 → 1.269 |
| three_terms | 53.926 → 50.499 | 95.469 → 92.777 | 0.752 → 0.808 | 2.591 → 1.547 |
| deep_intersection | 49.606 → 45.033 | 68.812 → 67.882 | 2.039 → 2.373 | 4.719 → 5.230 |
| mixed_group_sizes | 6.777 → 7.304 | 13.356 → 20.526 | 0.578 → 0.594 | 1.456 → 1.654 |
| scattered_reads | 6.496 → 6.022 | 12.071 → 11.538 | 0.482 → 0.504 | 1.482 → 1.341 |
| primary_citation_hydration | 1.349 → 1.200 | 3.144 → 4.633 | 0.068 → 0.067 | 0.270 → 0.085 |
| scattered_100_citations | 8.053 → 7.730 | 23.110 → 13.577 | 0.363 → 0.369 | 1.390 → 0.921 |

## V9 source-specific compression

The verified file is `manabi-contemporary-learner-k80-en.v9.sqlite3`.
SHA-256 is `4ba3eb7d036beef38e989f09965847762dc6213db69ebc0ac4837ac017b1d9d5`.
Use the new reader and matching native extension together. Older files still
work with this reader. The conversion does not switch the deployed database.

| Component including SQLite pages | v8 MB | v9 MB | Saved MB |
| --- | ---: | ---: | ---: |
| Text and primary work references | 1,949.89 | 1,778.42 | 171.47 |
| Additional citations | 131.30 | 103.06 | 28.25 |
| Work metadata | 287.87 | 264.27 | 23.59 |
| Frequent postings | 533.30 | 523.37 | 9.93 |
| Models and metadata | 13.73 | 15.56 | −1.84 |
| Other tables and indexes | 300.65 | 300.65 | 0 |
| **Total** | **3,216.74** | **2,985.33** | **231.41** |

* Four canonical Huffman tables specialize in Diet transcripts, KAKEN
  research, Wikipedia articles and the remaining sources. Training starts
  with the v8 vocabulary, samples 105,000 blocks deterministically and
  holds out one in ten. It counts the symbols used by the minimum-bit
  parse, including references to previous text within a restart group.
  The serving process loads only the decoder tables.
* A reference can copy 2–305 UTF-16 units, including overlapping runs.
  Even the longest reference stays within the same eight sentences.
  Each restart is independently readable. No previous group, document
  reconstruction or full index in RAM is needed. Mixed-source blocks
  can retain a Zstandard header. A legacy block can stay intact where
  that costs less.
* Additional citations predict the first work from the previous nonempty
  list and predict the ordinal when a work repeats at the same position.
  The integer coder preserves order, duplicates and gaps. Oversized or
  unprofitable blocks keep their old frames. The converter compared every
  rewritten block to its original directory and integer payload.
* A second Wikipedia attribution template stores the variable fields
  only when reconstruction reproduces the original JSON exactly. Refit
  gap probabilities save space without making search groups coarser.
  The prefix, restart sizes, skip ranges, stored IDs, source and English
  filters, rare-term index, ranking and paging semantics are unchanged.

### Reproduce and verify v9

Start with the [sparse v8 file](#v8-disk-backed-search). Use fresh output
paths. The offline build needs more memory than the serving reader for
training, compression and packing the frequent-term table.

```sh
mkdir -p build
native="$PWD/build/compact-v9"
uv run --locked python -m manabi_sentence_db.build_phrase_codec "$native"
export PYTHONPATH="$native${PYTHONPATH:+:$PYTHONPATH}"
stem=data/research/serving-compact-20261216/manabi-contemporary-learner-k80-en
source_db="$stem.v8-sparse.sqlite3"
target="$stem.v9.sqlite3"
uv run --locked python -m manabi_sentence_db.repack_compact "$source_db" "$target" --local-phrases --workers 7
uv run --locked python benchmarks/verify_compact_storage.py "$source_db" "$target" --workers 6
uv run --locked python benchmarks/compact_storage.py --baseline "$source_db" --candidate "$target" --rounds 50
uv run --locked python benchmarks/compact_memory.py "$target"
uv run --locked python benchmarks/compact_memory.py "$target" --readers 8 --rounds 12 --citations 500
```

The measured copy was assembled in stages. SQLite integrity and a
3,000-sentence check passed. An exhaustive comparison verified decoded
text and provenance for all 61,196,048 sentences, 440,663 work blocks,
375,709 additional citation blocks, 248,647 translation records, 239,800
frequent postings, 300,756 rare-term blocks, 18,798 fences and the
unchanged metadata. The work comparison was rerun after fixing the
verifier's handling of newline-delimited records. Additional comparisons
against lean v6 matched on 3,000 random sentence reads, 6,000 rare keys,
750 searches, 200 deeper pages and 14 broader queries.

### V9 serving measurements

Three fresh processes ran 16 searches and 7,100 random primary citation
reads each. Peak resident memory including Python was 83.8, 84.3 and
85.7 MB. Median open time was 107.9 ms. Eight threads sharing one set of
models peaked at 145.9 MB. The earlier v8 runs peaked at 78.2 MB for the
median single reader and 143.9 MB for eight readers. These are process
measurements on the same Mac at different times. They exclude external
filesystem cache and other processes.

A separate 12-round stress test interleaved the 16 searches and 500
random citation reads per reader per round. With eight threads, v9 RSS
went from 144.2 MB after round one to 144.9 MB after round twelve.
Search p50/p95 was 65.5/308.3 ms, compared with 55.9/287.0 ms for v8.
With two v9 threads, RSS went from 91.0 to 91.9 MB and p50/p95 was
7.4/37.2 ms. These runs exclude external request queueing. Use the
service's actual query mix to choose a concurrency limit.

The timings below use 50 paired rounds per baseline. Each pair alternates
order and checks full response equality. Fresh readers have empty reader
caches. Repeat measures immediate reuse. The tests exclude connection
creation. Host load was high and variable, with no control over the
filesystem cache. Compare the two sides of each pair. The CLI above uses
the current code on both sides. For these tables each baseline used its
archived Python reader and the installed native codec where applicable.

Against the original v2, all 19 medians improved for fresh and repeated
reads. CPU time improved at median and p95 in all cases. Wall-clock p95
improved for 18 of 19 fresh workloads and all repeated workloads. The
exception was the 20-citation page. In a separate 1,000-pair check of
that same page, fresh wall p50 improved from 1.729 to 1.257 ms and p95
from 7.799 to 6.227 ms. Against v8 the same longer test gave p50 of
1.389 vs 1.376 ms and p95 of 3.949 vs 4.413 ms. These tests cover
[citation retrieval](#i1-scope) only. The Django I+1 vocabulary search
runs separately.

Against v8, fresh wall medians improved in 10 of 19 cases and fresh CPU
medians in 14 of 19. The smaller file comes with added decoder memory
and some latency regressions. Keep v8 available for rollback.

| Workload | Fresh p50, original v2 (6dee9de) → v9 (ms) | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 3.384 → 2.190 | 7.969 → 5.609 | 0.966 → 0.291 | 2.090 → 0.717 |
| common_term | 5.844 → 2.162 | 12.223 → 6.310 | 3.354 → 0.267 | 7.683 → 0.779 |
| source | 16.101 → 4.246 | 40.283 → 8.736 | 11.819 → 1.106 | 18.922 → 2.892 |
| rare | 3.988 → 2.643 | 10.477 → 5.017 | 0.714 → 0.307 | 1.810 → 0.983 |
| cold_term | 4.468 → 2.953 | 9.239 → 4.771 | 0.457 → 0.238 | 1.071 → 0.323 |
| common_translation | 18.390 → 2.921 | 30.339 → 5.197 | 16.389 → 1.218 | 22.684 → 4.062 |
| japanese_inflection | 5.403 → 2.991 | 8.951 → 6.296 | 1.135 → 0.450 | 2.984 → 1.110 |
| english_phrase | 8.726 → 1.861 | 19.075 → 4.271 | 6.915 → 0.635 | 11.033 → 2.016 |
| filtered | 27.203 → 5.373 | 45.914 → 9.861 | 21.108 → 2.252 | 30.875 → 3.868 |
| paging | 16.224 → 8.082 | 29.507 → 17.649 | 4.239 → 1.500 | 5.874 → 2.829 |
| multiple_terms | 8.470 → 3.168 | 17.763 → 6.557 | 5.653 → 0.684 | 12.210 → 1.277 |
| exclusion | 3.174 → 2.137 | 6.276 → 5.986 | 1.079 → 0.398 | 3.301 → 1.464 |
| mixed_language | 7.014 → 1.239 | 13.319 → 2.189 | 5.685 → 0.338 | 9.837 → 0.911 |
| three_terms | 270.578 → 49.190 | 507.575 → 86.276 | 259.781 → 0.892 | 466.249 → 1.760 |
| deep_intersection | 63.293 → 39.442 | 185.434 → 65.581 | 33.217 → 2.173 | 49.803 → 4.551 |
| mixed_group_sizes | 9.616 → 6.250 | 14.089 → 13.897 | 5.269 → 0.617 | 9.862 → 1.569 |
| scattered_reads | 11.124 → 5.959 | 26.893 → 15.477 | 2.147 → 0.518 | 6.610 → 1.681 |
| primary_citation_hydration | 1.702 → 1.291 | 3.174 → 4.029 | 0.254 → 0.068 | 0.809 → 0.247 |
| scattered_100_citations | 12.441 → 7.743 | 27.070 → 15.231 | 1.591 → 0.372 | 4.145 → 1.156 |

| Workload | Fresh p50, v8 (2ae1d95) → v9 (ms) | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 2.421 → 2.513 | 7.156 → 6.407 | 0.287 → 0.307 | 1.280 → 1.106 |
| common_term | 2.609 → 2.172 | 7.923 → 6.282 | 0.278 → 0.262 | 1.129 → 0.848 |
| source | 5.488 → 4.400 | 14.461 → 11.843 | 0.840 → 1.053 | 2.445 → 3.712 |
| rare | 3.136 → 2.707 | 7.727 → 10.511 | 0.324 → 0.266 | 1.301 → 0.934 |
| cold_term | 3.207 → 3.013 | 8.545 → 9.379 | 0.248 → 0.243 | 1.013 → 0.687 |
| common_translation | 3.185 → 3.225 | 8.137 → 16.817 | 1.204 → 1.234 | 3.979 → 6.090 |
| japanese_inflection | 3.466 → 3.789 | 12.727 → 9.713 | 0.438 → 0.434 | 1.578 → 1.748 |
| english_phrase | 2.325 → 1.836 | 13.598 → 9.764 | 0.719 → 0.625 | 2.776 → 6.781 |
| filtered | 6.234 → 6.949 | 13.620 → 16.198 | 2.575 → 2.551 | 7.889 → 6.435 |
| paging | 10.927 → 11.222 | 27.502 → 18.117 | 1.472 → 1.481 | 7.132 → 4.537 |
| multiple_terms | 3.293 → 3.865 | 10.738 → 9.044 | 0.791 → 0.768 | 1.608 → 1.842 |
| exclusion | 2.433 → 2.437 | 7.688 → 9.227 | 0.404 → 0.368 | 1.466 → 1.043 |
| mixed_language | 1.288 → 1.156 | 4.267 → 4.625 | 0.351 → 0.353 | 1.103 → 1.058 |
| three_terms | 63.327 → 56.248 | 123.389 → 99.205 | 0.813 → 0.844 | 1.796 → 2.215 |
| deep_intersection | 53.063 → 50.622 | 94.431 → 108.276 | 2.215 → 2.159 | 9.664 → 5.126 |
| mixed_group_sizes | 7.495 → 7.957 | 17.143 → 25.977 | 0.597 → 0.598 | 2.230 → 3.250 |
| scattered_reads | 7.766 → 7.048 | 21.159 → 17.598 | 0.462 → 0.496 | 1.901 → 2.639 |
| primary_citation_hydration | 1.633 → 1.207 | 4.523 → 6.216 | 0.073 → 0.068 | 0.463 → 0.550 |
| scattered_100_citations | 8.239 → 8.493 | 20.328 → 17.587 | 0.363 → 0.362 | 2.568 → 1.946 |

## V8 disk-backed search

The v8 file is `manabi-contemporary-learner-k80-en.v8-sparse.sqlite3`.
SHA-256 is `bcd86e090c65525995bce2dda35539461e618c9ace44595ceaeae703f09f14d3`.
Use the current reader with its rebuilt C++17 extension. The file stays
immutable. The reader also supports the older formats for rollback.

### How the index works

* Frequent Japanese terms still have exact document counts. Each list
  starts with exact sentence IDs through the first 2,097,152 sentences
  and at least the first 96 hits. The remaining entries identify groups
  of 8, 32 or 128 sentences, depending on frequency. All boundaries are
  aligned. The converter retains an exact list if grouping costs more.
  Source, English and translation filters stay exact.
* A search intersects the lists in order. The reader decompresses only
  the candidate ranges and checks whole script runs before a match counts
  toward the scan limit, sort order or page. This distinguishes 東京 from
  東京駅. When filtering or ranking needs text, the reader puts confirmed
  groups directly into the existing bounded block caches. Rejected groups
  stay out. Exact source and translation filters share one skip directory
  across the transition from individual IDs to groups. At most 16
  intersections per reader retain the first 1,024 confirmed 32-bit IDs
  each. A deeper request resumes after the last
  confirmed ID. Per-query exclusions, length limits and ranking still run.
  The native filter uses sorted IDs occupying at most 16 KiB per active
  secondary chunk. The reader caches up to 32 small translation records
  and returns fresh attribution and license dictionaries on each read.
* Rare terms keep exact postings. In 293,396 of 300,756 blocks the spelling
  is recovered from a character offset and length in the first matching
  sentence. A four-bit tag skips unlikely candidates. A full string
  comparison resolves collisions. Long offsets and unsuitable records
  retain the v6 representation. The SQLite directory stores every 16th
  block key, limiting each predecessor search to 16 adjacent rows.
* The first grouped trial used 3.270 GB. Referencing rare spellings saved
  47.6 MB of payload. Extending the exact prefix improved common two-word
  searches. The resulting file used 3.226 GB. The sparse directory saved
  a further 9.14 MB. Larger groups for the most frequent terms cost too
  much latency on intersections in the second half of the corpus.

### Build and verify

Start with the [lean v6 build](#lean-v6) and a new module directory.
Conversion and exhaustive verification both reconstruct the frequent
index **offline** to certify that the tokenizer reproduces every posting.
Allow several GB of build RAM. A custom tokenizer with different postings
will fail this check. The serving process uses only the completed file.

```sh
mkdir -p build
native="$PWD/build/compact-v8"
uv run --locked python -m manabi_sentence_db.build_phrase_codec "$native"
export PYTHONPATH="$native${PYTHONPATH:+:$PYTHONPATH}"
stem=data/research/serving-compact-20261216/manabi-contemporary-learner-k80-en
lean="$stem.v6-lean.sqlite3"
target="$stem.v8-sparse.sqlite3"
uv run --locked python -m manabi_sentence_db.repack_compact "$lean" "$target" --grouped --workers 6
uv run --locked python benchmarks/verify_compact_storage.py "$lean" "$target" --workers 6
uv run --locked python benchmarks/compact_memory.py "$target"
uv run --locked python benchmarks/compact_memory.py "$target" --readers 8
uv run --locked python benchmarks/compact_memory.py "$target" --readers 8 --rounds 12 --citations 500
uv run --locked python benchmarks/compact_storage.py --baseline "$stem.compact.sqlite3" --candidate "$target" --rounds 100
```

The measured file was built in stages. SQLite integrity and 256 samples
passed. All 238,119 frequent script-run lists matched the text during
conversion. The audit compared all 239,800 hot lists, every rare block
and every non-index table with the checked lean v6 input. The final
directory change preserved every table row and all 18,798 directory
entries were checked. Additional comparisons covered 3,000 random sentence
reads, 6,000 rare keys, 750 searches, 200 deeper pages and 14 broader
queries. All returned identical results. Another 114 searches with the
text and work LRUs disabled matched the previous v8 reader. The regression
suite also forces 8-, 32- and 128-row groups with different transition
points, an exact filter and a partially consumed page.

### V8 memory and latency

Each run started a new process on the same Mac. Threads shared the
decoder models. The first test ran 16 searches and 7,100 scattered primary
citation reads per reader. Peak RSS includes Python. The three single-reader
peaks were 78.1, 78.2 and 78.5 MB. The table shows the median by peak RSS
and one eight-reader run, in decimal MB. The filesystem cache outside
the process, other processes and overlapping deployments use extra memory.

| Readers | Before open | Peak after open | Peak after searches | Overall peak | Slowest open |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 29.6 | 69.9 | 77.0 | 78.2 | 39.3 ms |
| 8 | 30.1 | 87.4 | 138.2 | 143.9 | 61.1 ms |

A separate test kept the readers open for 12 rounds. Each reader ran the
16 searches in shuffled order after the first round and read 500 random
primary citations each round. Current RSS was sampled with `ps` at barriers
while all readers were still live. Times include contention and pool all
search types. They exclude citation reads and time spent at barriers.

| Reader version | Threads | RSS after round 1 (MB) | RSS after round 12 (MB) | Peak (MB) | Search p50 (ms) | Search p95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v8 | 1 | 80.6 | 81.6 | 81.6 | 2.7 | 15.4 |
| v8 | 2 | 88.2 | 89.2 | 89.2 | 4.3 | 16.1 |
| v8 | 8 | 140.5 | 141.5 | 141.5 | 50.8 | 253.3 |
| v8 repeat run | 8 | 143.1 | 144.3 | 144.3 | 54.9 | 249.4 |
| v8 at `af254f5` | 8 | 141.5 | 142.9 | 142.9 | 49.3 | 222.5 |
| lean v6 at `785a131` | 8 | 150.3 | 151.3 | 151.3 | 71.9 | 351.7 |

With eight threads, p95 rose from 222.5 ms on the previous v8 reader to
249–253 ms. These were separate runs with uncontrolled filesystem caching.
For a latency-sensitive service, start with two active searches per process
and measure queueing under the expected request mix. The benchmark excludes
queueing before a request reaches a reader. The runs do not establish a
throughput limit or a long-term memory ceiling.

The results below are 100 paired rounds against archived v2 and lean v6
readers. Fresh means empty per-reader caches. Repeat measures immediate
reuse. Times exclude connection setup. The filesystem cache was
uncontrolled. These measurements cover SQLite citation retrieval.
The [I+1 scope](#i1-scope) section explains what the Django service
handles separately.

All 19 workloads improved over v2 at median and p95 on fresh and repeated
reads. On a fresh reader, lean v6 was still faster for 日本 東京 at offset
500 (17.06 vs 24.19 ms) and 東京 京都 (2.74 vs 3.97 ms). Repeat medians
favored v8 (1.43 vs 7.93 ms and 0.41 vs 1.01 ms respectively). Keep
lean v6 available for workloads dominated by deep, uncached intersections.
Candidate verification can incur extra random reads on a cold filesystem.

A separate 100-round comparison on the identical v8 file isolated the
reader changes since `af254f5`. The median fresh source-filtered search
fell from 3.61 to 2.64 ms and the offset-500 search fell from 29.10 to
27.33 ms. The latter made 1,347 SQLite execute calls, down from 1,734 in a
profiled run. Its repeat median rose from 1.39 to 1.52 ms. The fresh
three-term median also rose from 32.58 to 33.63 ms while its p95 fell
from 48.52 to 43.39 ms. The native codec and file format are unchanged.

The three-term case is 日本 東京 ある and the mixed-resolution case is
東京 京都. The CLI uses the current reader on both sides, so its baseline
also benefits from the native posting improvements. The archived-reader
comparisons below isolate the change from the prior code and data together.

| Workload | Fresh p50, v2 (`6dee9de`) → v8 (ms) | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 2.439 → 1.515 | 3.197 → 2.108 | 0.691 → 0.196 | 0.920 → 0.331 |
| common_term | 3.871 → 1.337 | 5.007 → 2.058 | 2.157 → 0.180 | 3.376 → 0.254 |
| source | 10.270 → 2.431 | 12.707 → 3.337 | 7.736 → 0.577 | 9.245 → 0.813 |
| rare | 2.535 → 1.721 | 3.149 → 2.204 | 0.485 → 0.195 | 0.683 → 0.280 |
| cold_term | 2.820 → 1.901 | 3.978 → 2.752 | 0.311 → 0.174 | 0.432 → 0.227 |
| common_translation | 13.072 → 1.980 | 14.543 → 2.704 | 11.654 → 0.831 | 13.367 → 1.082 |
| japanese_inflection | 3.398 → 1.964 | 4.854 → 2.739 | 0.796 → 0.302 | 1.139 → 0.429 |
| english_phrase | 5.797 → 1.286 | 7.335 → 1.808 | 4.706 → 0.446 | 5.964 → 0.666 |
| filtered | 18.770 → 3.511 | 22.165 → 4.773 | 14.541 → 1.528 | 17.697 → 1.907 |
| paging | 10.822 → 5.480 | 14.476 → 7.772 | 2.917 → 1.007 | 3.607 → 1.344 |
| multiple_terms | 5.728 → 1.969 | 7.010 → 2.926 | 3.724 → 0.489 | 4.500 → 0.670 |
| exclusion | 2.137 → 1.334 | 2.979 → 1.895 | 0.764 → 0.259 | 1.033 → 0.357 |
| mixed_language | 4.557 → 0.795 | 5.765 → 1.147 | 3.980 → 0.222 | 4.742 → 0.332 |
| three_terms | 181.095 → 29.580 | 199.846 → 39.376 | 178.698 → 0.600 | 208.758 → 0.815 |
| deep_intersection | 40.254 → 24.691 | 48.278 → 36.596 | 22.518 → 1.442 | 24.772 → 1.855 |
| mixed_group_sizes | 6.437 → 4.041 | 7.749 → 5.356 | 3.438 → 0.407 | 4.129 → 0.551 |
| scattered_reads | 6.615 → 3.565 | 9.066 → 5.466 | 1.384 → 0.334 | 1.897 → 0.496 |
| primary_citation_hydration | 1.180 → 0.858 | 1.620 → 1.191 | 0.193 → 0.051 | 0.240 → 0.062 |
| scattered_100_citations | 8.378 → 4.605 | 10.468 → 6.266 | 1.131 → 0.274 | 1.514 → 0.360 |

| Workload | Fresh p50, lean v6 (`785a131`) → v8 (ms) | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 1.412 → 1.503 | 1.857 → 2.096 | 0.293 → 0.198 | 0.367 → 0.250 |
| common_term | 1.254 → 1.319 | 1.659 → 1.691 | 0.246 → 0.184 | 0.310 → 0.231 |
| source | 2.033 → 2.389 | 3.432 → 3.207 | 0.908 → 0.585 | 1.254 → 0.684 |
| rare | 1.605 → 1.664 | 2.518 → 2.232 | 0.298 → 0.198 | 0.401 → 0.248 |
| cold_term | 1.844 → 1.905 | 2.684 → 2.693 | 0.168 → 0.178 | 0.203 → 0.217 |
| common_translation | 2.556 → 1.901 | 3.149 → 2.576 | 1.569 → 0.858 | 1.983 → 1.082 |
| japanese_inflection | 1.810 → 1.868 | 2.505 → 2.611 | 0.392 → 0.303 | 0.520 → 0.403 |
| english_phrase | 1.158 → 1.205 | 1.430 → 1.681 | 0.473 → 0.445 | 0.546 → 0.534 |
| filtered | 7.106 → 3.411 | 10.009 → 4.109 | 5.346 → 1.548 | 5.982 → 1.731 |
| paging | 5.793 → 5.384 | 10.367 → 9.179 | 1.654 → 1.013 | 1.948 → 1.227 |
| multiple_terms | 2.635 → 1.943 | 4.118 → 2.662 | 1.282 → 0.500 | 1.683 → 0.651 |
| exclusion | 1.228 → 1.284 | 2.103 → 1.948 | 0.312 → 0.257 | 0.467 → 0.345 |
| mixed_language | 0.999 → 0.757 | 1.593 → 1.021 | 0.646 → 0.220 | 0.854 → 0.288 |
| three_terms | 58.115 → 29.451 | 82.144 → 43.653 | 56.347 → 0.591 | 73.954 → 0.775 |
| deep_intersection | 17.060 → 24.190 | 23.901 → 35.530 | 7.928 → 1.425 | 12.435 → 1.827 |
| mixed_group_sizes | 2.739 → 3.970 | 3.848 → 5.572 | 1.007 → 0.408 | 1.191 → 0.488 |
| scattered_reads | 3.420 → 3.466 | 5.239 → 4.439 | 0.318 → 0.325 | 0.410 → 0.394 |
| primary_citation_hydration | 0.782 → 0.832 | 1.085 → 1.103 | 0.163 → 0.053 | 0.193 → 0.064 |
| scattered_100_citations | 4.453 → 4.473 | 6.022 → 6.722 | 0.265 → 0.271 | 0.313 → 0.326 |

## Lean v6

The verified file occupies **3,671,130,112 bytes**. It saves 44.37% against
the 6,599,606,272-byte original and remains 371,326,976 bytes above half
size. The search index stays inside SQLite. There is no sidecar, startup
scan or per-process copy of the index. SHA-256 is
`ffad85fc55e43454b2c5d89677b5e6eb6aad143299be364157f1941293e073d1`.

V6 inherited dictionaries trained before phrase coding replaced most
text blocks. In one case only 351 blocks still used a 3 MiB dictionary.
The lean repack retrains smaller dictionaries for infrequently used
groups and checks every rewritten block by decoding it. Total Zstandard
dictionary bytes fell from 31,414,801 to 9,922,279. The format stays v6.
The current reader preallocates native decode tables, requests a 1 MiB
SQLite page cache per v6 connection, and limits each secondary term
to one expanded skip chunk. Query and batch scratch caches retain at
most 512 text and 512 work blocks. The per-reader LRU holds up to 512
text and 128 work blocks. Explicit positive mapping sizes remain supported.

### Reproduce

Start from the [v6 build](#v6-storage-and-qualification), choose an unused
native module directory and output path, and run each memory benchmark
in its own process. Use the updated native module for the startup savings.

```sh
mkdir -p build
native="$PWD/build/compact-lean"
uv run --locked python -m manabi_sentence_db.build_phrase_codec "$native"
export PYTHONPATH="$native${PYTHONPATH:+:$PYTHONPATH}"
stem=data/research/serving-compact-20261216/manabi-contemporary-learner-k80-en
lean="$stem.v6-lean.sqlite3"
uv run --locked python -m manabi_sentence_db.repack_compact "$stem.v6.sqlite3" "$lean" --lean --workers 6 --level 14
uv run --locked python benchmarks/compact_memory.py "$lean"
uv run --locked python benchmarks/compact_memory.py "$lean" --readers 8
uv run --locked python benchmarks/compact_storage.py --baseline "$stem.compact.sqlite3" --candidate "$lean" --rounds 100
```

### Measurements

Peak RSS includes Python and imported libraries, in decimal MB. Each
reader ran 13 searches and 7,100 random primary citation lookups on the
same Mac. The eight threads shared one process and the decoding models.
These are observed peaks. Longer queries, large responses, additional
processes and overlapping deployments can use more memory. The OS can
also cache database pages outside process RSS.

| Readers | Before open | After open | After searches | Overall peak | Slowest open |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 29.2 | 73.1 | 78.4 | 80.7 | 39.3 ms |
| 8 | 29.4 | 89.4 | 129.2 | 141.4 | 55.6 ms |

SQLite integrity and 256 sample checks passed. All 1,912,377 text
blocks and 440,663 work blocks matched the audited v6 file, comparing
the decompressed contents of dictionary-coded records. Every search
posting, rare term block, occurrence, translation, license and source
record matched byte for byte. Another 3,000 random sentence reads and
500 varied searches returned identical results.

### Query latency

The tables show milliseconds over 100 paired rounds against archived
readers. Fresh means the connection has empty reader caches. Repeat is
the second use of that reader. Both exclude construction time. The OS
file cache was uncontrolled. Every median and p95 improved against v2.
Compared with the earlier mapped v6 reader, the largest increase in fresh
median was 0.189 ms for paging. The citation workloads cover SQLite reads
only, as detailed in [I+1 scope](#i1-scope).

| Workload | Fresh p50, v2 (`6dee9de`) → lean v6 | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 2.502 → 1.511 | 2.724 → 1.862 | 0.722 → 0.299 | 0.826 → 0.368 |
| common_term | 3.923 → 1.350 | 4.307 → 1.603 | 2.223 → 0.251 | 2.561 → 0.308 |
| source | 10.313 → 2.142 | 11.980 → 2.603 | 7.892 → 0.942 | 8.422 → 1.112 |
| rare | 2.603 → 1.719 | 2.972 → 1.971 | 0.507 → 0.313 | 0.586 → 0.419 |
| cold_term | 2.921 → 2.029 | 3.245 → 2.584 | 0.330 → 0.177 | 0.412 → 0.198 |
| common_translation | 13.241 → 2.670 | 13.841 → 2.961 | 11.839 → 1.608 | 12.374 → 1.812 |
| japanese_inflection | 3.471 → 1.947 | 3.917 → 2.263 | 0.821 → 0.410 | 0.982 → 0.528 |
| english_phrase | 5.809 → 1.281 | 6.597 → 1.486 | 4.810 → 0.492 | 5.246 → 0.544 |
| filtered | 18.567 → 7.325 | 20.241 → 7.910 | 14.507 → 5.339 | 15.866 → 5.690 |
| paging | 10.702 → 5.964 | 13.178 → 6.739 | 3.011 → 1.696 | 3.263 → 1.904 |
| multiple_terms | 5.812 → 2.780 | 6.268 → 3.128 | 3.823 → 1.325 | 4.092 → 1.530 |
| exclusion | 2.191 → 1.326 | 2.469 → 1.568 | 0.781 → 0.325 | 0.913 → 0.387 |
| mixed_language | 4.591 → 1.061 | 5.010 → 1.245 | 4.061 → 0.666 | 4.381 → 0.752 |
| scattered_reads | 6.774 → 3.747 | 7.933 → 4.391 | 1.408 → 0.329 | 1.646 → 0.371 |
| primary_citation_hydration | 1.191 → 0.844 | 1.355 → 1.050 | 0.197 → 0.170 | 0.236 → 0.217 |
| scattered_100_citations | 8.453 → 4.841 | 9.525 → 5.561 | 1.148 → 0.272 | 1.361 → 0.307 |

| Workload | Fresh p50, v6 (`2a42d60`) → lean v6 | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 1.424 → 1.466 | 1.662 → 1.728 | 0.251 → 0.300 | 0.290 → 0.338 |
| common_term | 1.306 → 1.294 | 1.662 → 1.592 | 0.248 → 0.251 | 0.321 → 0.292 |
| source | 2.036 → 2.085 | 2.372 → 2.371 | 0.905 → 0.933 | 1.078 → 1.091 |
| rare | 1.531 → 1.659 | 1.831 → 1.983 | 0.242 → 0.305 | 0.294 → 0.387 |
| cold_term | 1.852 → 1.970 | 2.209 → 2.362 | 0.169 → 0.174 | 0.194 → 0.198 |
| common_translation | 2.658 → 2.602 | 3.093 → 2.977 | 1.541 → 1.611 | 1.710 → 1.847 |
| japanese_inflection | 1.952 → 1.941 | 2.242 → 2.367 | 0.364 → 0.417 | 0.433 → 0.508 |
| english_phrase | 1.219 → 1.257 | 1.396 → 1.469 | 0.464 → 0.497 | 0.552 → 0.602 |
| filtered | 7.533 → 7.330 | 8.442 → 7.934 | 5.491 → 5.411 | 5.869 → 5.799 |
| paging | 5.788 → 5.977 | 6.365 → 6.751 | 1.572 → 1.665 | 1.773 → 1.887 |
| multiple_terms | 2.689 → 2.682 | 3.057 → 3.123 | 1.249 → 1.283 | 1.439 → 1.440 |
| exclusion | 1.320 → 1.317 | 1.481 → 1.616 | 0.323 → 0.331 | 0.366 → 0.359 |
| mixed_language | 1.107 → 1.014 | 1.296 → 1.204 | 0.652 → 0.636 | 0.715 → 0.763 |
| scattered_reads | 3.692 → 3.605 | 4.141 → 4.036 | 0.288 → 0.326 | 0.307 → 0.398 |
| primary_citation_hydration | 0.820 → 0.799 | 0.984 → 0.910 | 0.133 → 0.165 | 0.146 → 0.209 |
| scattered_100_citations | 4.665 → 4.703 | 5.455 → 5.287 | 0.266 → 0.267 | 0.307 → 0.292 |

## Earlier formats

The v3 repacker takes one immutable `compact-serving-v2` SQLite file built with
`zstd-postings`. It creates a new file alongside the original. Sentence IDs,
source ordering, translations, context boundaries, licensing, ordinals, ranking
and posting lists are preserved. The repacker requires no normalized archives
and adds no runtime dependencies.

The [v5 phrase and posting format](#v5-phrase-and-posting-compression) reduces this
generation to 3.935 GB and requires a native extension.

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

## V5 phrase and posting compression

The verified 61,196,048-sentence database occupies **3,934,879,744 bytes**
(64.30 bytes per sentence). That is **40.38% below v2** and **11.32% below
v4**. The remaining gap to half of v2 is 635,076,608 bytes. The file
includes all dictionaries, indexes and licensing information. It needs a
small platform-specific CPython extension. The database SHA-256 is
`d1c55933c1db636b2fd2562650d6c35cb2617993b7ab104b918a7bca68986026`.

| SQLite pages, decimal MB including indexes | v4 | v5 |
| --- | ---: | ---: |
| Text and primary work references | 2,320.60 | 2,094.56 |
| Work records | 475.69 | 284.95 |
| Frequent-term postings | 1,097.30 | 1,006.67 |
| Rare-term blocks | 360.38 | 359.17 |
| Additional occurrences | 131.30 | 131.30 |
| Translations | 25.72 | 25.72 |
| Metadata and dictionaries | 25.79 | 32.37 |

### Building and using v5

Use the same CPython version and architecture for building and running the
extension. The build helper requires a C++17 compiler and Python headers.
It creates a fresh directory under an existing parent. This example uses
a shell-local module path so v2 through v4 remain usable without installing
an extension. Run from the repository root. Choose a new output path for
each conversion.

```sh
mkdir -p build
native="$PWD/build/compact-v5"
uv run --locked python -m manabi_sentence_db.build_phrase_codec "$native"
export PYTHONPATH="$native${PYTHONPATH:+:$PYTHONPATH}"

stem=data/research/serving-compact-20261216/manabi-contemporary-learner-k80-en
base="$stem.compact.sqlite3"
v4="$stem.v4.sqlite3"
v5="$stem.v5.sqlite3"
uv run --locked --with sentencepiece==0.2.3 python -m manabi_sentence_db.repack_compact "$v4" "$v5" --phrases --workers 6
uv run --locked python benchmarks/verify_compact_storage.py "$base" "$v5" --workers 6
uv run --locked python benchmarks/compact_storage.py --baseline "$base" --candidate "$v5" --rounds 100
```

SentencePiece runs only during large corpus builds. The serving process
loads the native module from its Python environment. Build it on the
target host or in a compatible build image. The historical v5 reader
requested up to 2,147,418,112 bytes of read-only SQLite memory mapping.
The current reader defaults to zero. Keep the old path for rollback. First warm a reader per
worker process, then switch the serving path. Avoid opening a new connection
on every request.

### Experiments and layout

* Character prediction was promising on size. A static order-three model
  inspired by [16-bit Japanese text compression](https://doi.org/10.1109/DCC.1997.582134)
  estimated 4.18 bits per UTF-16 code unit on a held-out set. V4 used 5.61
  including metadata. An actual four-sentence rANS decoder took about 37
  microseconds per group. A larger lookup table also missed the latency
  goal. This model does not ship.
* [OnPair](https://arxiv.org/abs/2508.02280) and
  [OptFSST](https://arxiv.org/abs/2607.11271) prompted experiments with
  short independently accessible strings. V5 learns a phrase vocabulary
  with [SentencePiece](https://github.com/google/sentencepiece), counts
  token frequencies, and assigns canonical Huffman codes. A minimum-cost
  segmentation over the original UTF-16LE bytes chooses the codes. Literal
  escapes preserve unknown characters, including surrogate pairs. Only
  eight rows share a restart. The reader decodes one group at a time. A
  14-bit first table with variable-size secondary tables and short inline
  phrases reduced isolated eight-row decode time from about 10.2 to 3.9
  microseconds. Header columns use a separate Zstandard dictionary.
  The builder retained the v4 payload wherever it was smaller. Of
  1,912,377 blocks, 1,341,446 used phrases.
* Repeated WARP and KAKEN identifiers, URLs and attribution fields share
  per-corpus templates. Wikipedia history and revision URLs can also be
  reconstructed. Conversion requires byte-for-byte reconstruction of the
  source JSON before substituting a row, then checks compressed block size.
  Work records load on demand. Cached rows produce fresh response objects.
* The [inverted index survey](https://arxiv.org/abs/1908.10598) and
  [Duda's ANS paper](https://arxiv.org/abs/1311.2540) informed a gap
  encoder. Each 4,096-ID chunk independently predicts a gap's highest set
  bit from a moving average, then records its remaining bits. An 8,206-chunk
  sample fell from 20,642,761 to 18,870,129 payload bytes. The converter
  retains smaller legacy encodings. Unfiltered prefix searches read skip
  entries on demand. Filtered scans can decode an initial 256 IDs and only
  expand a whole chunk if needed.

### Qualification

The full comparison against v2 checked all sentences, ordinals, source
and context flags, primary works, 32,929,601 extra occurrences, 14,101,196
work records, 248,647 translation rows, 300,756 rare-term blocks and
239,800 frequent-term postings. All matched. It also compared the 47
source rows and 12 licenses. SQLite integrity passed. An additional 3,000
random complete reads and 500 varied searches agreed with v4.

### Query latency in milliseconds

Each comparison ran 100 paired rounds with alternating order. The baseline
used the archived reader from `6dee9de` for v2 or `4e3d725` for v4. The
candidate used v5 with default memory mapping. The command above uses the
current reader on both sides. To compare historical readers use
`benchmark(..., baseline_reader=...)` with the corresponding revision in
a separate Python package. A fresh reader has empty application caches.
A repeated call uses the same reader immediately afterward. Times exclude
connection setup. The OS page cache was uncontrolled. All responses matched.

| Workload | Fresh p50, v2 → v5 | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 2.262 → 1.336 | 2.605 → 1.568 | 0.667 → 0.233 | 0.722 → 0.263 |
| common_term | 3.595 → 1.206 | 4.117 → 1.486 | 1.970 → 0.228 | 2.305 → 0.262 |
| source | 9.663 → 1.895 | 10.770 → 2.231 | 7.411 → 0.871 | 8.311 → 0.963 |
| rare | 2.363 → 1.458 | 2.683 → 1.771 | 0.458 → 0.224 | 0.515 → 0.247 |
| cold_term | 2.689 → 1.732 | 3.144 → 2.131 | 0.292 → 0.156 | 0.359 → 0.188 |
| common_translation | 12.285 → 2.410 | 13.559 → 2.824 | 11.145 → 1.440 | 12.068 → 1.649 |
| japanese_inflection | 3.136 → 1.751 | 3.736 → 2.133 | 0.750 → 0.328 | 0.878 → 0.382 |
| english_phrase | 5.384 → 1.078 | 6.113 → 1.299 | 4.486 → 0.432 | 4.943 → 0.481 |
| filtered | 17.474 → 6.837 | 18.856 → 7.652 | 13.795 → 5.175 | 14.918 → 5.661 |
| paging | 9.972 → 5.326 | 12.076 → 6.086 | 2.809 → 1.461 | 3.321 → 1.607 |
| multiple_terms | 5.394 → 2.474 | 5.894 → 3.004 | 3.594 → 1.202 | 3.904 → 1.350 |
| exclusion | 1.987 → 1.151 | 2.297 → 1.419 | 0.731 → 0.294 | 0.798 → 0.331 |
| mixed_language | 4.289 → 1.021 | 4.918 → 1.191 | 3.830 → 0.654 | 4.243 → 0.699 |
| scattered_reads | 6.264 → 3.430 | 7.791 → 3.894 | 1.273 → 0.293 | 1.499 → 0.329 |
| primary_citation_hydration | 1.092 → 0.751 | 1.222 → 0.983 | 0.186 → 0.124 | 0.212 → 0.135 |
| scattered_100_citations | 7.706 → 4.272 | 8.895 → 5.093 | 1.031 → 0.250 | 1.230 → 0.284 |

| Workload | Fresh p50, v4 → v5 | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 1.369 → 1.298 | 1.620 → 1.531 | 0.287 → 0.231 | 0.317 → 0.274 |
| common_term | 1.433 → 1.150 | 1.695 → 1.374 | 0.551 → 0.228 | 0.610 → 0.250 |
| source | 2.332 → 1.876 | 2.738 → 2.152 | 1.278 → 0.885 | 1.406 → 0.981 |
| rare | 1.542 → 1.417 | 1.913 → 1.724 | 0.270 → 0.222 | 0.330 → 0.248 |
| cold_term | 1.867 → 1.686 | 2.156 → 2.017 | 0.188 → 0.155 | 0.204 → 0.171 |
| common_translation | 2.821 → 2.354 | 3.191 → 2.656 | 1.975 → 1.435 | 2.174 → 1.544 |
| japanese_inflection | 1.703 → 1.714 | 2.064 → 2.147 | 0.359 → 0.324 | 0.413 → 0.387 |
| english_phrase | 1.134 → 1.042 | 1.331 → 1.340 | 0.511 → 0.428 | 0.565 → 0.468 |
| filtered | 7.306 → 6.892 | 8.147 → 7.520 | 5.573 → 5.152 | 6.412 → 5.589 |
| paging | 6.687 → 5.236 | 7.639 → 6.091 | 2.685 → 1.459 | 2.987 → 1.626 |
| multiple_terms | 3.915 → 2.415 | 4.373 → 2.776 | 2.606 → 1.194 | 2.782 → 1.276 |
| exclusion | 1.170 → 1.129 | 1.364 → 1.297 | 0.321 → 0.293 | 0.342 → 0.335 |
| mixed_language | 1.975 → 0.997 | 2.188 → 1.197 | 1.625 → 0.644 | 1.786 → 0.704 |
| scattered_reads | 3.561 → 3.324 | 4.228 → 3.915 | 0.461 → 0.291 | 0.501 → 0.327 |
| primary_citation_hydration | 0.746 → 0.730 | 0.899 → 0.852 | 0.145 → 0.123 | 0.157 → 0.135 |
| scattered_100_citations | 4.592 → 4.180 | 5.242 → 4.943 | 0.465 → 0.248 | 0.506 → 0.276 |

Compared with v4, fresh inflection searches rose by 0.011 ms at the
median and 0.083 ms at p95. English phrase p95 rose by 0.009 ms. All
repeated medians and p95s improved. In the separate random sample,
frequent-term median fell from 0.932 to 0.750 ms. Rare-block leading
terms went from 0.057 to 0.061 ms at the median and 0.592 to 0.536 ms
at p95. A separate v4 and v5 first open and close took 10.66 and 17.57
ms respectively. The subsequent 100 opens had medians of 0.911 and 0.980
ms. A first open loads shared dictionaries and decode tables per process.

These numbers describe this generation on one Apple Silicon host. As in
the earlier comparisons, the last two rows measure SQLite citation fetches.
They exclude the Django I+1 vocabulary index and HTTP request time.

## V6 storage and qualification

**3,686,989,824 bytes** for 61,196,048 sentences, or 60.25 bytes per sentence.
This saves 2,912,616,448 bytes (44.13%) against the original v2 database
and 247,889,920 bytes (6.30%) against v5. Another 387,186,688 bytes would
reach half the original size. The SHA-256 digest is
`1f04390322db121adc0527e5a278fe9c25e7bee33f437c4c266e97ec27df9a5c`.

| SQLite pages, decimal MB including indexes | v5 | v6 |
| --- | ---: | ---: |
| Text including work references | 2,094.56 | 1,947.14 |
| Frequent terms | 1,006.67 | 935.30 |
| Rare terms | 359.17 | 327.19 |
| Metadata and dictionaries | 32.37 | 35.26 |
| Works, additional occurrences and translations | 441.97 | 441.97 |

### Implementation and experiments

1. [SQLite's B-tree cell layout](https://www.sqlite.org/fileformat2.html#b_tree_pages)
   determines how much of a long posting remains on a leaf page. V5 had
   71.2 MB of unused frequent-term leaf space. Pairing large and small
   local payloads during rowid assignment cut unused space across that
   table to 1.7 MB. The term index still resolves exact keys and payloads
   remain byte-identical. The offline packing step holds the frequent
   postings in memory, about 1 GB of payloads on this generation.
2. Rare terms separate compressed key suffixes from integer postings.
   A static range Asymmetric Numeral Systems (rANS) model predicts the
   width of the next gap from list size and position. Looking up a
   block's first term skips decoding the suffixes. A miss skips decoding
   the postings. Otherwise the decoder stops after the requested list.
3. Eligible blocks store changes in work numbers and ordinals, plus
   flags predicted from the previous sentence. The model uses four
   source groups and resets the ordinal at work boundaries. Four 12-bit
   end positions and four 12-bit character counts replace the former
   restart directory and frame headers. Wide or non-monotone records can
   retain the v5 representation. This first trial occupied 3,765,862,400 bytes.
4. A second trainer ranks adjacent phrase pairs by estimated bit savings.
   The minimum-cost encoder can still choose individual phrases or literal
   code units. On 6,500 held-out blocks the phrase payload with v5 headers
   went from 6,656,022 bytes to 6,244,981 with 200,000 candidate pairs and
   6,159,310 with 650,000. The latter more than doubled the serialized
   codebook and increased median isolated group decoding from 2.87 to
   3.66 microseconds. The final build used 200,000 candidates. It applied
   the new format to 1,473,381 blocks where it saved space.

### Rebuild

Build a new native module for v6. The same module also supports v5. For
v2 through v4 it remains optional. Set `stem` as in the v5 instructions.
NumPy and SentencePiece are build-time dependencies only.

```sh
mkdir -p build
native="$PWD/build/compact-v6"
uv run --locked python -m manabi_sentence_db.build_phrase_codec "$native"
export PYTHONPATH="$native${PYTHONPATH:+:$PYTHONPATH}"
stem=data/research/serving-compact-20261216/manabi-contemporary-learner-k80-en
uv run --locked --with sentencepiece==0.2.3 --with numpy python -m manabi_sentence_db.repack_compact "$stem.v5.sqlite3" "$stem.v6.sqlite3" --streams --workers 6
uv run --locked python benchmarks/verify_compact_storage.py "$stem.compact.sqlite3" "$stem.v6.sqlite3" --workers 6
uv run --locked python benchmarks/compact_storage.py --baseline "$stem.compact.sqlite3" --candidate "$stem.v6.sqlite3" --rounds 100
```

The measured build reused the trained vocabulary and intermediate
statistics from the experiments. The NumPy pair trainer reproduced the
experimental codebook byte for byte on that vocabulary. Retraining can
change the file digest. The historical measurements below used the same
mapping policy as v5. Keep `--mmap-mb 0` for the current low-memory setup.

### Results

The initial v6 trial passed the exhaustive comparison to v2. The final file
passed SQLite integrity and a fresh comparison of every sentence, primary
work reference and extra occurrence to v2. All 14,101,196 work rows were
also checked through the native line extractor. All non-text tables and
metadata other than the added phrase book matched the audited trial byte
for byte. An additional 3,000 random sentence reads and 500 varied searches
matched v5.

The following are 100 paired rounds against each archived reader, using the
same method as v5. The v2 baseline is `6dee9de` and v5 is `4fc9d1b`.
All result objects matched. V6 improved every measured median and p95
versus v2. Differences against v5 went both ways. For example, the filtered
search fresh median rose by 0.085 ms, and the 100-citation median fell by
0.150 ms. First open and close took 19.72 ms for v5 and 34.99 ms for v6.
Subsequent opens had medians of 1.038 and 1.068 ms. These connection costs
are excluded from query timings. The citation workloads exclude the separate
I+1 API and its vocabulary index.

| Workload | Fresh p50, v2 → v6 (ms) | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 2.347 → 1.411 | 2.634 → 1.646 | 0.681 → 0.239 | 0.729 → 0.274 |
| common_term | 3.736 → 1.266 | 4.314 → 1.456 | 2.050 → 0.232 | 2.432 → 0.260 |
| source | 10.058 → 1.981 | 10.871 → 2.233 | 7.697 → 0.894 | 8.102 → 1.023 |
| rare | 2.459 → 1.528 | 2.662 → 1.788 | 0.471 → 0.231 | 0.520 → 0.259 |
| cold_term | 2.773 → 1.776 | 3.086 → 2.059 | 0.304 → 0.160 | 0.348 → 0.189 |
| common_translation | 12.703 → 2.541 | 13.329 → 2.778 | 11.445 → 1.454 | 11.993 → 1.637 |
| japanese_inflection | 3.320 → 1.878 | 3.762 → 2.195 | 0.776 → 0.337 | 0.904 → 0.383 |
| english_phrase | 5.623 → 1.150 | 6.195 → 1.394 | 4.582 → 0.436 | 4.974 → 0.512 |
| filtered | 18.041 → 7.130 | 19.454 → 7.752 | 14.180 → 5.309 | 14.826 → 5.690 |
| paging | 10.287 → 5.431 | 11.845 → 6.012 | 2.800 → 1.440 | 3.100 → 1.611 |
| multiple_terms | 5.593 → 2.487 | 6.017 → 2.811 | 3.596 → 1.153 | 3.857 → 1.341 |
| exclusion | 2.080 → 1.227 | 2.297 → 1.401 | 0.746 → 0.303 | 0.789 → 0.325 |
| mixed_language | 4.356 → 1.018 | 4.753 → 1.149 | 3.867 → 0.608 | 4.164 → 0.674 |
| scattered_reads | 6.558 → 3.508 | 7.170 → 4.023 | 1.324 → 0.275 | 1.507 → 0.301 |
| primary_citation_hydration | 1.137 → 0.802 | 1.280 → 0.892 | 0.186 → 0.125 | 0.205 → 0.138 |
| scattered_100_citations | 8.038 → 4.458 | 8.925 → 5.325 | 1.089 → 0.254 | 1.236 → 0.280 |

| Workload | Fresh p50, v5 → v6 (ms) | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 1.380 → 1.379 | 1.631 → 1.708 | 0.246 → 0.245 | 0.285 → 0.299 |
| common_term | 1.241 → 1.252 | 1.475 → 1.546 | 0.243 → 0.241 | 0.280 → 0.279 |
| source | 1.984 → 1.987 | 2.371 → 2.360 | 0.882 → 0.918 | 1.026 → 1.094 |
| rare | 1.503 → 1.495 | 1.867 → 1.703 | 0.235 → 0.236 | 0.274 → 0.272 |
| cold_term | 1.793 → 1.768 | 2.195 → 2.060 | 0.163 → 0.161 | 0.188 → 0.187 |
| common_translation | 2.545 → 2.556 | 2.897 → 2.886 | 1.507 → 1.518 | 1.622 → 1.729 |
| japanese_inflection | 1.872 → 1.872 | 2.181 → 2.242 | 0.347 → 0.350 | 0.414 → 0.419 |
| english_phrase | 1.130 → 1.146 | 1.343 → 1.332 | 0.449 → 0.453 | 0.559 → 0.548 |
| filtered | 7.245 → 7.330 | 7.989 → 8.128 | 5.449 → 5.441 | 5.891 → 5.782 |
| paging | 5.611 → 5.655 | 6.323 → 6.475 | 1.549 → 1.557 | 1.757 → 1.779 |
| multiple_terms | 2.627 → 2.606 | 2.951 → 2.962 | 1.258 → 1.260 | 1.351 → 1.376 |
| exclusion | 1.229 → 1.227 | 1.437 → 1.423 | 0.309 → 0.308 | 0.353 → 0.342 |
| mixed_language | 1.074 → 1.075 | 1.267 → 1.297 | 0.677 → 0.674 | 0.746 → 0.780 |
| scattered_reads | 3.570 → 3.510 | 4.188 → 4.029 | 0.313 → 0.284 | 0.345 → 0.318 |
| primary_citation_hydration | 0.798 → 0.780 | 0.917 → 0.931 | 0.131 → 0.131 | 0.138 → 0.157 |
| scattered_100_citations | 4.561 → 4.411 | 5.272 → 5.201 | 0.263 → 0.263 | 0.292 → 0.280 |

## V7 resident search index

The v7 file is **2,766,962,688 bytes** (45.21 bytes per sentence). For the
same 61,196,048 sentences this saves **3,832,643,584 bytes (58.07%)**
against v2 and **920,027,136 bytes (24.95%)** against v6. It is 532,840,448
bytes below half the size of v2. SHA-256 is
`1b02ab81339bd6d8e3ed5cfbcde1535b0bf11bcd84bce2176997813ffdb4319d`.

**This is a disk/RAM tradeoff.** Use v7 for a long-lived, threaded service
that can warm a new process before routing queries. Keep v6 for immediate
search at process start or a smaller memory budget. Both versions have the
same stored sentence, work, occurrence, translation and rare-term data.

| Measurement on the full corpus | Result |
| --- | ---: |
| Initial citation-only open with native module and dictionaries | 40.6 ms |
| Building and checking the search index on the first search-capable open | 30.25 s |
| Subsequent open and close, median of 100 | 1.002 ms |
| Peak process RSS during startup | 1.714 GB |
| Process RSS immediately after warming | 1.232 GB |
| Process RSS after 64 requests across 8 reader threads | 1.250 GB |
| Compressed posting payloads shared by those threads | 921.2 MB |

These measurements include the Python process. The search-capable open
followed the citation-only open. Times depend on CPU and filesystem cache
state. The serving process can also use file-backed SQLite pages and
per-reader caches as queries arrive. A new process gets its own copy.
During a rollout allow for overlapping generations. The last warmed
generation stays cached for reuse after individual readers close.

### What is rebuilt

The public query path uses the same 4,096-ID skip directories and posting
decoders as v6. The persisted hot-term table retains all terms and document
frequencies, with empty payloads for the 238,119 frequent text terms.
The 1,681 reserved source and translation terms keep their original lists.
Use the reader for searches. Direct SQL against an empty payload cannot
retrieve the derived IDs.

At startup parallel scanners decode the text and identify whole script
runs from the persisted vocabulary. One ordered pass removes duplicate
matches per SID. Independent batches encode the lists into memory. Temporary
varints use bounded anonymous mappings where supported. Each batch releases
its mapping once compressed. No on-disk search cache is created. A digest
over the regenerated terms, counts and posting bytes must match the one
recorded at conversion. A nonstandard tokenizer whose postings cannot be
reproduced causes conversion to fail before publication.

### Build and serve

Use a fresh directory for the C++17 module. For this conversion the
v6 SQLite file is sufficient. The original training data and offline
SentencePiece and NumPy packages are unnecessary.

```sh
mkdir -p build
native="$PWD/build/compact-v7"
uv run --locked python -m manabi_sentence_db.build_phrase_codec "$native"
export PYTHONPATH="$native${PYTHONPATH:+:$PYTHONPATH}"
stem=data/research/serving-compact-20261216/manabi-contemporary-learner-k80-en
uv run --locked python -m manabi_sentence_db.repack_compact "$stem.v6.sqlite3" "$stem.v7.sqlite3" --resident --workers 6
uv run --locked python benchmarks/verify_compact_storage.py "$stem.compact.sqlite3" "$stem.v7.sqlite3" --workers 6
uv run --locked python benchmarks/compact_storage.py --baseline "$stem.compact.sqlite3" --candidate "$stem.v7.sqlite3" --rounds 100
```

The repacker checks every generated posting against v6, then reopens the
staged file to check integrity, the regenerated digest and sampled reads.
Search-enabled readers warm automatically, using up to six scanner threads.
Set `--mmap-mb 2048` for the existing HTTP server to request the measured
SQLite mapping size. Allow startup probes to wait for index construction.
Warm a separate process before shifting traffic. A synchronous in-process
reload can block requests during construction.

For a service that already has SIDs and only needs citations, keep
`preload_index=False`. The first search on that reader would trigger
the full warmup if no other reader has done it.

```python
from pathlib import Path
from manabi_sentence_db.compact_database import CompactCorpusReader

with CompactCorpusReader(Path("corpus.v7.sqlite3"), preload_index=False) as reader:
    citation = reader.get_sentence(42, include_context=False, include_extra_works=False)
```

### V7 qualification

The full file passed SQLite integrity. All text, work, occurrence,
translation, rare-term, source and license rows were compared byte for
byte against the audited v6 database. All 239,800 logical frequent postings
matched, including the 549 lists that used different physical encodings.
Another 3,000 random sentence reads and 500 searches with varied limits,
sorting and offsets matched v6. Concurrent readers shared the same index
and returned identical results.

The tables use the same 100-round protocol as the earlier versions.
The archived baseline readers are `6dee9de` for v2 and `2a42d60` for v6.
Fresh means empty per-reader caches with the process index already warm.
Repeated means a second call on that reader. Both exclude reader creation.
The citation rows cover SQLite fetches only. They exclude Django I+1
vocabulary selection, cursor handling and the network.

| Workload | Fresh p50, v2 → v7 (ms) | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 2.462 → 1.459 | 2.708 → 1.649 | 0.719 → 0.244 | 0.810 → 0.275 |
| common_term | 3.950 → 1.303 | 4.312 → 1.532 | 2.266 → 0.236 | 2.681 → 0.281 |
| source | 10.439 → 2.016 | 11.284 → 2.260 | 7.957 → 0.882 | 8.393 → 1.017 |
| rare | 2.570 → 1.612 | 2.757 → 1.835 | 0.502 → 0.244 | 0.590 → 0.292 |
| cold_term | 2.903 → 1.898 | 3.191 → 2.214 | 0.324 → 0.167 | 0.367 → 0.192 |
| common_translation | 13.153 → 2.527 | 13.619 → 2.893 | 11.783 → 1.493 | 12.443 → 1.620 |
| japanese_inflection | 3.483 → 1.995 | 3.817 → 2.277 | 0.828 → 0.346 | 0.955 → 0.399 |
| english_phrase | 5.832 → 1.208 | 6.536 → 1.353 | 4.795 → 0.458 | 5.157 → 0.529 |
| filtered | 18.619 → 7.539 | 21.048 → 8.244 | 14.574 → 5.514 | 15.297 → 6.024 |
| paging | 10.807 → 5.706 | 11.729 → 6.242 | 2.983 → 1.488 | 3.189 → 1.706 |
| multiple_terms | 5.745 → 2.547 | 6.196 → 2.822 | 3.761 → 1.190 | 4.016 → 1.323 |
| exclusion | 2.179 → 1.297 | 2.439 → 1.491 | 0.786 → 0.309 | 0.893 → 0.356 |
| mixed_language | 4.560 → 0.966 | 4.973 → 1.134 | 3.994 → 0.605 | 4.297 → 0.697 |
| scattered_reads | 6.861 → 3.834 | 7.402 → 4.502 | 1.425 → 0.290 | 1.613 → 0.313 |
| primary_citation_hydration | 1.187 → 0.860 | 1.317 → 1.002 | 0.201 → 0.135 | 0.225 → 0.152 |
| scattered_100_citations | 8.503 → 4.852 | 9.208 → 5.383 | 1.159 → 0.272 | 1.298 → 0.296 |

| Workload | Fresh p50, v6 → v7 (ms) | Fresh p95 | Repeat p50 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| japanese | 1.364 → 1.315 | 1.530 → 1.533 | 0.245 → 0.237 | 0.269 → 0.257 |
| common_term | 1.230 → 1.202 | 1.437 → 1.355 | 0.239 → 0.229 | 0.264 → 0.249 |
| source | 1.970 → 1.866 | 2.158 → 2.168 | 0.914 → 0.855 | 0.992 → 0.920 |
| rare | 1.466 → 1.454 | 1.662 → 1.612 | 0.236 → 0.230 | 0.287 → 0.262 |
| cold_term | 1.744 → 1.748 | 1.978 → 2.045 | 0.160 → 0.160 | 0.180 → 0.180 |
| common_translation | 2.521 → 2.368 | 2.895 → 2.575 | 1.481 → 1.460 | 1.604 → 1.557 |
| japanese_inflection | 1.841 → 1.813 | 2.125 → 2.080 | 0.345 → 0.331 | 0.398 → 0.359 |
| english_phrase | 1.145 → 1.100 | 1.328 → 1.286 | 0.450 → 0.444 | 0.497 → 0.494 |
| filtered | 7.343 → 7.318 | 8.196 → 8.062 | 5.450 → 5.454 | 5.691 → 5.833 |
| paging | 5.497 → 5.448 | 6.008 → 6.031 | 1.475 → 1.451 | 1.597 → 1.562 |
| multiple_terms | 2.503 → 2.356 | 2.841 → 2.583 | 1.190 → 1.162 | 1.263 → 1.277 |
| exclusion | 1.214 → 1.178 | 1.403 → 1.331 | 0.308 → 0.297 | 0.338 → 0.317 |
| mixed_language | 1.020 → 0.899 | 1.177 → 1.016 | 0.625 → 0.596 | 0.664 → 0.624 |
| scattered_reads | 3.468 → 3.513 | 3.931 → 4.049 | 0.284 → 0.285 | 0.301 → 0.308 |
| primary_citation_hydration | 0.767 → 0.772 | 0.874 → 0.865 | 0.131 → 0.131 | 0.138 → 0.140 |
| scattered_100_citations | 4.384 → 4.385 | 4.870 → 4.897 | 0.264 → 0.263 | 0.278 → 0.285 |

All medians and p95s improved against v2. Compared with v6 the fresh median
fell for 12 of the 16 operations. The other four increased by at most 0.045
ms. Repeated filtered search p95 rose from 5.691 to 5.833 ms. This sample is
specific to this machine, corpus generation and query mix.
