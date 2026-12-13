# Historical Japanese text coverage, 12 December 2026

The reconciled index contains **20,460,966 distinct Japanese text hashes**.
It measures research coverage across snapshots. It cannot measure how many
texts are new to a user, eligible for serving, good standalone examples,
or correctly translated. Selected page IDs are insufficient evidence that a
sentence was extracted. Older versions can contribute different wording.

## Accounting

The prior index had 18,113,589 keys. A single replay of the 65 normalized
archives found 3,444,072 distinct Japanese texts. Of these, 1,096,695 were
already present. The remaining **2,347,377** extend the index. A separate
merge using the rebuilt Kyoto corpus last produced byte-identical output.
The SHA-256 of the new sorted stream of raw 32-byte digests is
`2e24a594719fb7dcfdc36d37360229a5dcf0eb778d491b86fe28f28dd43e4e48`.

First credit depends on input order. The following figures use the order in
[the pinned inventory](../tools/coverage-20261212.json).

| Input | Additional distinct texts |
| --- | ---: |
| corpus-additions-2026-11-03, excluding historical Kyoto | 150,926 |
| corpus-dialogue-captions-2026-11-03 | 183,890 |
| corpus-prose-dialogue-2026-11-04 | 366,075 |
| corpus-vfd-2026-11-04 | 62 |
| corpus-wikipedia-expanded-2026-11-04 | 1,333,087 |
| JaQuAD v18 | 86,483 |
| Rebuilt Kyoto v2.01 | 226,854 |

The archives total 939,561,591 bytes. Counts before cross-archive deduplication
are 651,563 works, 3,506,653 sentence rows, 3,789,637 occurrences and 312,710
translations. There were 14,328 occurrences with content flags. Independent
source occurrences and translations remain in their original archives.
Never reconstruct a work by joining identities from different snapshots.

## Context and provenance

The November Kyoto archive contained 56,413 links across omitted ordinals.
It also asserted Japanese origin without adequate evidence. It is excluded.
The first replacement was built from NICT Kyoto 2.01, snapshot
`6e74f45e77d65f4904e77cf1206e74780f3dbdbbe573998ae59ab128eefc9c3b`,
source SHA-256 `456172bdd1d7a32dbe68ae3e55e0a6de25a4f40582636fd7712a5404319a10e5`,
with clean corpus revision `bea149d390c9be706602c399941b7879ffa46eaa`.
All 14,094 work identities, source hashes and titles matched. Matching by work
and ordinal, all 287,797 retained occurrence IDs and both text digests agreed.
Current extraction rules omitted 404 old units. The replacement adds no units,
records unknown language origin and has 217,249 adjacent links. All pairs
remain unreviewed in the source data.

A second pass checked the XML after a model reviewed 140 possible date
omissions. The publisher used “OK” as a check acknowledgement in 44 retained
records. Revision `3396d0b8b6bb6833a2ab4745931b31b78e8475c0` withholds those
links without using drafts. All
287,797 occurrence identities, Japanese texts, source ordinals and context
links matched the first replacement. All 287,753 remaining translation rows
matched exactly. The normalized Japanese table member has the same SHA-256,
so both builds produce the same research union. Five of the acknowledgements
had been routed by the year-omission hint. None matched a keyed hold.

Across all 65 archives there were 2,190,126 reciprocal adjacent links and
947,948 gaps between retained ordinals. Checks cover the recorded ordinals.
Some older Wikipedia inputs can renumber after earlier filtering and lack the
transformation record needed to prove continuity. Do not use these counts to
authorize context display. Historical Git provenance is also incomplete on
some inputs. Checksums establish which archives were examined.

## Review

Two independent cohorts covered direct Wikipedia plus JaQuAD and the other
sources including historical Kyoto. Each was deduplicated internally against
the prior index. Each supplied 350 deterministic random rows and 350 further
rows sampled round-robin across anomaly types. Another 350 English pairs came
from Kyoto (322), ALT (19), JEC (6) and TALPCo (3), avoiding previously sampled
rows in their cohort. All 1,750 sample rows were read by models. There were
1,749 different Japanese digests. The samples preceded the Kyoto replacement.

| Sample | Review holds | Still present |
| --- | ---: | ---: |
| Wikipedia random | 30 | 30 |
| Wikipedia risk | 176 | 176 |
| Other random | 38 | 38 |
| Other risk | 108 | 100 |
| Pairs | 90 | 90 |

Nine sampled rows, including eight holds, were absent in the replacement.
These are triage decisions, not population estimates. Reasons include broken
particles, absent definitions or tables, title annotations, dropped information
and mistranslations. Dialogue can legitimately omit subjects and endings.

A follow-up examined 51 English links with conflicting four-digit figures
missed by the general numeric and formatting checks. Review found 48 year
conflicts, one omitted deadline and two imperial chronology false alarms.
Two conflicts had already been held. The year hint skips imperial markers,
decades and adjacent years to allow for common calendar conversions. More
complex conversions and differing historical claims need individual review.

[The hold list](../tools/review-holds-20261212.tsv) keys 344 Japanese cases by
source and text hash and 137 English links by source and both hashes. A pair
hold cannot affect another rendering or the Japanese text in isolation.
These holds guide offline review and are independent of serving policy.

The second build and 64 other inputs emitted 20,590 occurrence alerts and 2,905 English link
alerts, including all 481 holds. Of the holds, 222 Japanese and 52 English
also matched a heuristic. The 308,554 English links screened exclude 4,733
non-English translations. The date-specific hints routed 49 year discrepancies
and 407 possible omissions. No automatic correction, approval or deletion was
applied. A missing alert offers no assurance of quality.

## Third Kyoto build

The inventory now pins the rebuild from `0cbe60b40181e5971516103539c96fbeed50a8e8`.
The review covered all 412 initial year-omission alerts across sources, all 52
Kyoto English fields without Latin letters and selected editor-note candidates.
Five date alerts were false positives, five were acknowledgements and one
was outside Kyoto. Each exclusion in the
[review table](../src/manabi_sentence_db/kyoto_reviewed_links.json) binds
the source, work, sentence position and both texts. Of 577 distinct exclusions,
400 omit a year, 129 have other reviewed alignment problems, 39 retain
historical Japanese text, six contain editor notes and three are untranslated.
One editor note also omitted a year. All 130 Kyoto pair holds are covered.

The compiled SQLite SHA-256 is
`7c8ec71914a3dc1f19a36381ee6f48fe8b5ec4898f6045d5e3dc61d1315d0031`.
Integrity, foreign keys and every archive member digest passed. All 287,176
surviving translations matched row for row. Japanese sentence rows, the
normalized sentence member digest, occurrence IDs, ordinals, 217,249 links
and 56,454 gaps matched the second build. Historical language flags were
added on 39 occurrences. The unchanged Japanese member preserves the union.

Combining the new screen with the 64 unchanged inputs gives 307,977 English
links, 2,374 translation alerts, seven English holds outside Kyoto, one
year discrepancy and six possible omissions. Japanese alert counts did
not change. Remaining alerts need individual triage. None of these checks
confers serving approval.

## Further Kyoto translation review

The review of the third build covered 2,336 different translation IDs.
The deterministic random draw came first, ranked by the SHA-256 of
`kyoto-after-review-v2:` plus the translation ID. Reviewers withheld 65
of 360 links (18.1%), including 36 meaning or alignment defects, 28 English
errors and one editorial instruction. This is a model review of one source.
It gives cause for further checks before learner use.

Targeted review covered 1,976 additional links and withheld 560. Examples
include a tenfold error in land revenue, a train schedule ending in
`[INCOMPLETE TEXT]`, and unrelated English substituted for Japanese verse.
The signals also caught valid calendar conversions, deliberate repetitions
and repeated translations of alternate readings. They only select candidates.
Do not extrapolate the targeted rate to the rest of the source.

All 625 new decisions were matched to the original XML by article, positive
sentence number and both normalized text digests. Rebuilds apply 1,202
decisions in total, preserving the Japanese occurrence and withholding only
that English link. The inventory above still pins the third build.

Replay with the third compiled SQLite file and the version of the review
table accompanying this report. Each packet digest covers its ordered
canonical JSON records, each followed by a newline. The tool emits the
text, identifiers, zero-based packet index and applicable reviewed reason
to local JSONL. The checked-in report contains only counts and hashes.

```sh
python tools/kyoto_review.py audited-kyoto/kyoto.sqlite \
  --sha256 7c8ec71914a3dc1f19a36381ee6f48fe8b5ec4898f6045d5e3dc61d1315d0031 \
  --verify tools/kyoto-review-20261212.json > kyoto-review.jsonl
```

## Replay

Use Python 3.12 or newer with the project dependencies and a fresh local
output path. Acquire the five tagged releases from this repository and lay
out their exact assets relative to the input root as listed in the inventory.
The two further inputs are local normalized artifacts under
`jaquad-v18/refined-v18.normalized.zip` and `audited-kyoto/kyoto.zip`. The previous
binary index and these two artifacts must be supplied separately. Use the
normal shared producer lease and check free space for one temporary compiled
archive plus the output. The merge also holds distinct incoming keys in memory.

```sh
python tools/reconcile_corpus.py tools/coverage-20261212.json INPUT_ROOT PRIOR.bin UNION.bin
python tools/release_screen.py VERIFIED.sqlite --sha256 COMPILED_SHA256 > review.jsonl
```

The first command validates archive hashes, manifests, normalized admission,
ownership, context, and the expected final count and digest before linking
the output into place. The second reads a completed immutable SQLite database
from the normalized compiler. Use its own SHA-256, distinct from the ZIP
checksum. Each JSON line identifies an occurrence or translation, its source,
the database checksum, and any matching heuristic and sample position. The
summary goes to standard error. Use a separate fresh output per input and
retain the corresponding archives for inspection. The tools never merge
provenance across files or write to the live database.
