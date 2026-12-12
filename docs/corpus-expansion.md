# Japanese dialogue and questions · December 2026

This batch uses three immutable sources. AMI and JCommonsenseQA are new
selections. The VFD build replaces the older VFD partition in a source
collection. Appending both versions would double-count most of the dialogue.
Keep the other sources and apply the usual cross-source deduplication.

## What was selected

| Source | Evidence and scope |
| --- | --- |
| [AMI Meeting Parallel Corpus](../sources/ami-meeting-ja.yaml) | 283 selected Japanese turns from 40 meetings and 24,000 published pairs. Professional Japanese translation from English, CC BY 4.0. |
| [JCommonsenseQA](../sources/jcommonsenseqa-ja.yaml) | 358 selected questions from 8,939 training rows. Original Japanese, CC BY-SA 4.0. |
| [Yahoo VFD](../sources/yahoo-vfd-ja.yaml) | Two spoken fields across 314,895 crowdwritten dialogue rows. Original Japanese, CC BY 4.0. The image-dependent context label remains on each work. |

Two assistant reviewers selected examples from separate subsets. The AMI
review compared the Japanese and English and rejected fillers, broken
transcriptions, detached fragments and mismatches. The [meeting selection](../src/manabi_sentence_db/ami_selection.json)
uses the publisher's turn numbers. Each selected Japanese sentence has one
English original. The English record carries an alignment and no translation
generation claim. Only consecutive numbers in the same meeting can become
neighbors, even if earlier turns were absent from the release itself.
The original benchmark splits remain identifiable.

For [JCommonsenseQA](../src/manabi_sentence_db/jcommonsenseqa_selection.json),
reviewers read 2,203 candidate questions without seeing choices. The goal
was clear language that works on its own. Many are vocabulary clues.
Choice-dependent, garbled, ambiguous and repetitive prompts were set aside.
Each work links to a single source line. Answer choices, labels, evaluation
splits and other JGLUE datasets are outside this selection.

VFD previously required terminal punctuation on both kinds of spoken unit.
The new configuration also accepts a single 8–64 character turn ending in
a selected polite predicate, optionally followed by か, ね, よ or よね.
The narrow spelling rule allows Japanese script, digits and internal Japanese
commas. It excludes embedded sentence stops, quotes, line breaks and trailing
connectives. The importer adds the tag `form:unpunctuated-polite` and keeps
the author's wording without adding a stop. Snapshots without the new
`spoken_unit_policy` retain the previous punctuation requirement.

A 160-text review of newly eligible turns and targeted checks of repeated
characters, redundant stops and sensitive contexts informed the
[VFD v2 omissions](../src/manabi_sentence_db/vfd_reviewed_exclusions.json).
Each row number counts data rows starting at one, excluding the header.
The recorded field locates a representative instance. The NFC and edge-trimmed
hash withholds all exact copies of a whole spoken unit, including its split
fragments. This retains ordinary repeated kana such as the two で in
自力ででれる. The same exclusions apply to `refine-vfd` on older builds.
Only a fresh extraction can recover previously omitted turns.

All review here was by assistants. Imported occurrences remain `unreviewed`.
Source authorship, translation method and native-speaker review are distinct.
No native-speaker certification or population quality estimate is implied.

## Verified source build · 2026-12-11

Clean revision `420f8ba07e39c9ca56cf0753636a9e8b411008a3` produced
`build_e1f486d8ce724053a189d946314bb3ea`. Canonical verification, normalized
export and SQLite integrity and foreign key checks passed. The 80,887,143-byte
normalized ZIP has SHA-256
`4aca9e7535108876c7ec690949557ccb72857c47edb774c148764cadf1902d85`.

| Source | Works | Occurrences | Distinct Japanese texts |
| --- | ---: | ---: | ---: |
| VFD v2 | 288,332 | 467,475 | 241,946 |
| AMI | 40 | 283 | 283 |
| JCommonsenseQA | 358 | 358 | 358 |
| Combined | 288,730 | 468,116 | 242,569 |

VFD v2 admits 37,832 unpunctuated occurrences across 23,055 distinct texts.
Of these, 2,263 have a counterpart in the previous VFD selection when
terminal punctuation is ignored. The complete v2 review inventory excludes
72 distinct whole turns, including the two earlier omissions. Across all
copies it rejects 151 units for punctuation, 27 for wording and 35 for adult
context. Relative to the previous 218,953 distinct VFD texts, the net
source increase is 22,993.

The three sets of additions contain 23,696 distinct exact texts. Of these,
210 occur in the eleven normalized source archives of the October 24
`prose-boundary-full` build. Another 18 occur in retained punctuated VFD,
including 12 of those 210. This leaves **23,480** unmatched against that
limited comparison. The comparison verified each sentence table against
its manifest and used exact normalized Japanese text. It does not cover
every subsequent supplement or the private serving corpus. No serving
admission or release is recorded here.

## Reproduce the December 11 batch

Use revision `420f8ba` for VFD v2. The current checkout selects VFD v3.

Use new output paths. The snapshot commands below use local files only.
Omit `--pinned-cache` for an explicit first acquisition from the publisher.
The cache accepts the original bytes or a gzip file with an extra `.gz`
suffix. Sizes and SHA-256 pins apply to the original bytes. A missing or
changed file stops the offline run without trying the network.

| Cache variable | Files in that directory |
| --- | --- |
| `AMI_CACHE` | `README.md`, `LICENSE.md`, `train.json`, `dev.json`, `test.json`. The November research cache has gzip copies of the three JSON files. |
| `QA_CACHE` | `README.md`, `LICENSE`, `jcommonsenseqa-v1.3-train-v1.3.json` |
| `VFD_CACHE` | `yahoo-vfd.zip` from the previous VFD snapshot |

```sh
mise run snapshot -- --source ami-meeting-ja --mode full --pinned-cache "$AMI_CACHE" --output "$OUT/ami"
mise run snapshot -- --source jcommonsenseqa-ja --mode full --pinned-cache "$QA_CACHE" --output "$OUT/qa"
mise run snapshot -- --source yahoo-vfd-ja --mode full --pinned-cache "$VFD_CACHE" --output "$OUT/vfd"
mise run build -- --snapshot "$OUT/ami/manifest.json" --snapshot "$OUT/qa/manifest.json" \
  --snapshot "$OUT/vfd/manifest.json" --format jsonl --shard-compression zstd --output "$OUT/build"
mise run verify-build -- --build "$OUT/build"
mise run export-normalized -- --build "$OUT/build" --output "$OUT/dialogue-questions.zip"
mise run build-normalized-db -- --archive "$OUT/dialogue-questions.zip" --output "$OUT/dialogue-questions.sqlite"
```

Compare the distinct sentence IDs of the combined export with the intended
consumer before reporting net growth. Report exact text and punctuation-only
overlap separately. Retain every source occurrence and credit on shared
texts. Native indexing, search checks and activation are separate steps.

## Larger dialogue batches

The initial VFD v3 selection added **2,416 distinct original Japanese turns** at 5,188 positions
in 5,158 hypothetical conversations. Use the complete v3 export in place of
the VFD portion of v2. Keep the AMI and JCommonsenseQA portions of the
earlier combined export. There is no translation or recorded-speech claim.
The visual context label remains, even when the utterance stands on its own.

| Japanese VFD | Works | Occurrences | Distinct texts |
| --- | ---: | ---: | ---: |
| v2 | 288,332 | 467,475 | 241,946 |
| v3 | 289,802 | 472,663 | 244,362 |
| Difference | 1,470 | 5,188 | 2,416 |

The initial screen found 32,522 distinct, previously excluded strings of
10–52 Japanese characters including internal commas. We compared those
candidates in one pass against 53 retained normalized ZIPs, including the
previous dialogue release and the three newer everyday supplements. Each
sentence table matched its manifest digest and row count. There were 42
distinct tables containing 6,621,505 rows before cross-release deduplication.

We narrowed the pool to ordinary vocabulary, conversational endings,
invitations and requests. Two Astra assistants screened three groups of
6,401 candidates in total. Their selections contributed 2,361 texts.
A further pass contributed 70 from 174 more candidates. We removed 15
near-repetitions and weaker selections. No final addition matched the local
tables by exact NFC text or by the comparison key below. These results
measure the available archives only. No production index was changed.

The [initial positive selection](https://github.com/ManabiIO/manabi-sentence-db/blob/09878cfa134ec37f86826b76d597018d2b562e17/src/manabi_sentence_db/vfd_selection.json)
pins the release SHA-256 and one-based TSV data rows separately by field.
All exact occurrences of the selected spoken units retain their original
positions. The v3 adapter emits the tag `form:unpunctuated-selected`.
It preserves the author's spelling and absence of punctuation. The ordinary
quality checks and reviewed omissions still apply. Older snapshots retain
their original policies. All additions are marked `unreviewed`.

### Verify or reproduce the initial v3 selection

Clean revision `09878cfa134ec37f86826b76d597018d2b562e17` used snapshot
`c19763c402b4feacf803761763b681f62990c142855a5432265f470cb05ac07f`
and produced `build_658db5aaaa2ba7b0d0195ba982d9328d`. The normalized ZIP
is 81,383,730 bytes with SHA-256
`b675ca0a02671fc325f31a0c0dd81d3e108799687b05af92bf55b7e718c54fa3`.
Use the original `yahoo-vfd.zip` in `$VFD_CACHE` and fresh output paths.
The commands use the selection in the checkout. Pin the revision above for
the first v3 selection or `7c799a6` for the expanded selection below.

```sh
mise run snapshot -- --source yahoo-vfd-ja --mode full --pinned-cache "$VFD_CACHE" --output "$OUT/snapshot"
mise run build -- --snapshot "$OUT/snapshot/manifest.json" --format jsonl --shard-compression zstd --output "$OUT/build"
mise run verify-build -- --build "$OUT/build"
mise run export-normalized -- --build "$OUT/build" --output "$OUT/vfd.zip"
mise run build-normalized-db -- --archive "$OUT/vfd.zip" --output "$OUT/vfd.sqlite"
```

Every prior VFD occurrence ID retained its sentence ID, work ID and ordinal.
Every new occurrence matched its exact TSV field, physical source line,
source credit and license. None had content flags. Of the new occurrences,
3,742 had an adjacent retained turn. Each link was reciprocal, inside its
original row and across consecutive ordinals only. The SQLite integrity and
foreign key checks passed.

### Prepare the next review once

The [offline batching tool](../tools/vfd_batch.py) groups repeated publisher
turns before review. It checks the pinned release and screens only the two
spoken fields. It compares all candidates against the specified normalized
archives together. Its comparison key uses NFKC, removes ordinary spaces
and Japanese commas, and trims common terminal punctuation. This key is
only for finding variants. Sentence IDs still use the exact NFC text.

```sh
uv run --locked python tools/vfd_batch.py "$VFD_CACHE/yahoo-vfd.zip" "$OUT/packets" prepare \
  --size 1000 --baseline "$OUT/vfd.zip" "$OTHER_ARCHIVES"/*.zip
uv run --locked python tools/vfd_batch.py "$VFD_CACHE/yahoo-vfd.zip" "$OUT/draft.json" compile \
  --packets "$OUT/packets" --approved "$DECISIONS"/*.json
```

Supply only normalized corpus ZIPs as baselines. Optionally pass
`--skip FILE` to prepare with a JSON array of previously screened text hashes.
The December 12 run skipped the initial 6,401 screened hashes and used
the 53 comparison archives above, yielding **24,722 candidates in 25
packets**. The following pass used these packets. The packets can be divided among
reviewers without repeating extraction or archive scans.

For each reviewer, save one JSON array of approved `sha256` strings from
the packet rows. Reject fragments, unnatural language, context-dependent
reactions, inappropriate content and near-repetitions. Compile the arrays
together. The tool checks the packet hashes and candidate text against
the publisher file and rejects unknown or duplicate decisions. The draft
preserves existing pins and adds every exact occurrence of approved text.
Review its diff before updating the selection, then build and verify once
for the combined batch. Keep packets and source text outside Git.

### Second VFD v3 selection

The [expanded field list](../src/manabi_sentence_db/vfd_selection.json)
adds 1,296 Japanese texts across 3,075 occurrences. Use this VFD partition
in place of the initial v3 partition. AMI and JCommonsenseQA are unchanged.

| VFD partition | Works | Occurrences | Distinct texts |
| --- | ---: | ---: | ---: |
| Initial v3 | 289,802 | 472,663 | 244,362 |
| Expanded v3 | 290,616 | 475,738 | 245,658 |
| Difference | 814 | 3,075 | 1,296 |

Two Astra reviewers screened packets 0000–0011. One used a prefilter, so
the selection does not imply individual review of every candidate.
A separate pass examined 624 candidates with everyday openings in packets
0012–0024, including plans, weather, work and meals. Together the passes
nominated 1,337 texts. We removed four close variants and 37 weaker or
context-dependent lines. The remaining texts did not match the earlier
53 local archives or the initial v3 export under the comparison key above.
This is a local comparison and does not measure live search growth.

The compiler checked the packet digests, matched the approved text hashes
against the pinned release and retained all 5,188 earlier position pins.
It added 2,236 utterances and 839 verbal responses. The original human
wording, absence of terminal punctuation, image-prompted context and
`unreviewed` status remain intact. Neither images nor nonverbal actions
are included.

Clean revision `7c799a631782531b46a5cadf3d81cb10e9adb6b4` used the same
snapshot and commands as the first v3 selection. The new build ID is
`build_b18d0615ed8fb7c020bd9e2c859838b2`.
The normalized ZIP is 81,764,297 bytes with SHA-256
`be17922199be4c97867282df94388fd891d4a32bbc54dcc648c0e2d8b0707c25`.
The archive member digests, SQLite integrity and foreign keys passed.
All 472,663 earlier occurrence IDs retained their sentence IDs, work IDs
and ordinals. The 3,075 additions span 3,070 source rows. We verified
their text, source lines, licenses and empty content flags. The 2,261
new occurrences with retained neighbors linked reciprocally within the
same work and across consecutive ordinals only.

For the next pass, the 12,098 remaining candidates from packets 0012–0024
were repacked into 13 local packets. Every packet digest, text hash and
copy count was checked against the updated selection and pinned source.
These candidates are outside the export until explicitly selected.
