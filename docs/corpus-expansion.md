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

## Reproduce the batch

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
