# Everyday Japanese from Wikipedia and crowdwritten examples

This selection favors examples that make sense without the article title,
photograph or preceding sentence. The selection is assistant-curated. All
occurrences retain the `unreviewed` label. No Japanese was generated, corrected
or paraphrased and no translations were added.

## Japanese Wikipedia

The [selection](../sources/wikipedia-everyday-20261001.json) pins 91 examples
on 51 pages of the October 1, 2026 Japanese Wikipedia dump. The starting
snapshot ID is `568d86489a4548dd848d6e703bb14e3948d612d79e6b5bbaf65512a1c7f721c0`.
The initial search covered 469 familiar topics through page ID 150,000.
It excluded 303,399 page IDs in two earlier lists and another 210,614
set aside for a separate batch. This establishes page-level separation
from those lists. Other sources can still contain the same text.

Of 112 matching articles, 107 yielded 10,675 candidates after the existing
extraction and quality checks. A first pass favored short sentences with
ordinary Japanese punctuation and few context references. Two Astra reviewers
read separate halves of the 2,821 candidates that passed. A final pass
removed weaker, repetitive and specialist examples and recovered eight
overlooked sentences, including complete definitions ending in 呼ぶ.
The selection covers seasons, customs, animals, food, travel and home life.

The version 2 document selection binds each page to a revision and each
example to its original ordinal and exact text hash. The normal Wikimedia
rights, markup, quotation and quality checks still apply. Selection follows
occurrence ID assignment so even repeated strings retain their original IDs.
An ordinal gap prevents a neighbor link across omitted text. Retain
the contributor history, permanent link and CC BY-SA 4.0 notice for each work.

## Quasi Japanese Reviews

[Yuta Hayashibe's 2023 release](https://github.com/megagonlabs/quasi_japanese_reviews/tree/2a69131592b85d30b33ebb99860b101e9f3c8d27)
contains **simulated reviews written by crowdworkers**. These convey everyday
phrasing and should never be displayed as verified visits or recommendations.
The [source](../sources/quasi-reviews-ja.yaml) covers 507 hotel and 251
sightseeing reviews. We used original utterances only. From 7,509 units, the
initial screen retained 5,530 punctuated candidates of 11–55 characters.
Two Astra reviewers selected 818 across disjoint groups and cross-checked
each other's choices. Further checks removed unclear referents, formulaic
praise, repetitive phrasing and awkward or incomplete sentences.

The [unit selection](../src/manabi_sentence_db/quasi_reviews_selection.json)
contains 337 hotel and 191 sightseeing sentences from 363 reviews. Preserve
the publisher's spelling of `quasi_japanese_reviwes`, original train/dev/test
split, file line and zero-based unit. Missing units break context. The
simulated-review label, credit, changes and CC BY 4.0 notice travel with
the text. No SCUD transformations, annotations or masked units are included.

## Reproduce the selection

Use a fresh output directory and the verified Wikipedia manifest above.
For offline acquisition, put `README.md`, `LICENSE.txt`,
`quasi_hotel.VanillaUtterance.jsonl` and `quasi_spot.VanillaUtterance.jsonl`
directly in `$CACHE`. Each file may also have a `.gz` suffix. Omit
`--pinned-cache "$CACHE"` to acquire the four pinned files from the publisher.
The build and export steps run offline.

```sh
mise run snapshot -- --source quasi-reviews-ja --mode full --pinned-cache "$CACHE" --output "$OUT/reviews"
mise run build -- --snapshot "$OUT/reviews/manifest.json" --snapshot "$WIKIPEDIA_MANIFEST" \
  --document-selection sources/wikipedia-everyday-20261001.json --format jsonl \
  --shard-compression zstd --output "$OUT/build"
mise run verify-build -- --build "$OUT/build"
mise run export-normalized -- --build "$OUT/build" --output "$OUT/everyday-japanese.zip"
mise run build-normalized-db -- --archive "$OUT/everyday-japanese.zip" --output "$OUT/everyday-japanese.sqlite"
```

## Verified import

Clean revision `6084a1f965cbe12abf3058e86bfe1d35bd7998a7` produced
`build_e7e550577d8306b19aa1d1766a29ec6f`. The build verified the cached
Wikipedia dump and the Quasi Japanese Reviews snapshot
`7b3d7c77549d04f0be857bbb94a020cc914581e10806d2d70c5fb97adeeb4782`.
The final scan considered 1,520,837 Wikimedia pages. It selected only
the 51 pinned pages.

| Source | Works | Occurrences | Linked adjacent pairs |
| --- | ---: | ---: | ---: |
| Japanese Wikipedia | 51 | 91 | 1 |
| Simulated hotel and sightseeing reviews | 363 | 528 | 34 |
| Total | 414 | 619 | 35 |

The 175,795-byte normalized ZIP has SHA-256
`f0f989c93c17934e2df1615fedf1933486afe21f1043b5061b8811c15f6d9dbc`.
All 619 exact texts are distinct. Each exported occurrence matched the
selected text, source location and credit. None carried content flags.
No context link crossed an omission. The SQLite integrity and foreign key
checks passed and all work, occurrence and sentence fields matched the ZIP.

We compared exact NFC UTF-8 text hashes with 47 retained October and November
normalized ZIPs and the December dialogue and questions archive. Each
`sentences.jsonl` member matched its manifest digest and row count.
Deduplicating identical tables left 37 tables with 6,620,512 rows. No selected
text matched. The tables overlap across releases, so the row count includes
duplicates. This comparison covers the local releases only. Native indexing,
live search qualification and activation remain separate.

## Original conversation supplement

* [Yahoo Japan Conversation Initiation](https://github.com/yahoojapan/yj-ci-dataset/tree/5419a5be7a06ea37cb4aa99919955f9fed8dc0ae#license)
  offers crowdwritten text under CC BY 4.0. [Akasaki and Kaji](https://aclanthology.org/N19-1400/)
  describe how it was collected. The [initial line list](https://github.com/ManabiIO/manabi-sentence-db/blob/29d716d8a917ba3fa6e600ad0408688a9e7dcee2/src/manabi_sentence_db/conversation_initiation_selection.json)
  admitted 104 independent remarks from the second field of `tgt-sep_train.tsv`.
  The selection omits news summaries, social posts, quotations, automatic split
  fragments and reactions that require the missing news story.
  The pinned training file has SHA-256
  `04279202647a70d276c6a6240e1d23f6d690b78e186a348c3198a05b8c6ef290`.
  After trimming trailing whitespace, only 52,990 distinct conversational
  strings remain across 90,000 rows. The reaction 大変ですね。 occurs 959
  times and 2,392 strings end in `?。`. No linked posts were retrieved.

The assistant chose the examples from questions and everyday topics. The
original punctuation stays intact, including the full stop after questions.
Each work retains its one-based training line number and field ID. Adjacent
training rows can never become context for one another. The separate archive
can be imported alongside the 619-example batch above. The commands below
use the selection in the current checkout. Use revision `29d716d` for the
original 104 remarks or `474c336` for the expanded set of 163.

```sh
mise run snapshot -- --source yahoo-conversation-ja --mode full --pinned-cache "$CHAT_CACHE" --output "$OUT/chat"
mise run build -- --snapshot "$OUT/chat/manifest.json" --format jsonl --shard-compression zstd --output "$OUT/chat-build"
mise run verify-build -- --build "$OUT/chat-build"
mise run export-normalized -- --build "$OUT/chat-build" --output "$OUT/chat.zip"
mise run build-normalized-db -- --archive "$OUT/chat.zip" --output "$OUT/chat.sqlite"
```

Use the pinned README and training TSV directly in `$CHAT_CACHE`, with optional
gzip compression. Omit the cache argument to acquire both files once.

### Verified conversation import

Revision `29d716d8a917ba3fa6e600ad0408688a9e7dcee2` produced
`build_b27236d76a80c70bfb34ca3686b7c835` from snapshot
`0dded0628f299e9e2bcaa07c0ce146f02830a5c882953283ae0edab22e698f32`.
The normalized ZIP is 34,318 bytes with SHA-256
`eca91af5e2874b4ae1989f9ebde2e2af96dae52e72e7bf695ad83fc0065fb255`.
All 104 works contain one distinct sentence each, with no context links,
translations or content flags. Every text matched the second field of its
pinned TSV line. SQLite integrity, foreign keys and field comparisons against
the normalized ZIP passed.

The two archives together contain 723 distinct texts across 518 works.
Repeating the comparison against the same 37 verified tables found zero
exact text matches. No global coverage or live index increase is inferred.

## Everyday questions from Japanese Visual Genome VQA

[Yahoo Japan's annotation release](https://github.com/yahoojapan/ja-vg-vqa/tree/9a19236618563ca9b08d9f1e5cfa8b2869714063#license)
contains 793,664 questions collected from crowdworkers, eight per image.
[Shimizu, Rong and Miyazaki (2018)](https://aclanthology.org/C18-1163/)
describe the collection. The [adapter](../src/manabi_sentence_db/visual_genome.py)
reads the Japanese annotations under CC BY 4.0. It never fetches photographs.
The export omits answers and object annotations.

Most questions make little sense away from their photographs. We looked for
requests that a learner could use directly, including asking for directions,
checking accessibility and asking about ingredients. Two Astra reviewers
helped screen candidates. We excluded near-identical prompts, color and
counting drills and three exact matches in the local comparison below.
The [selection](../src/manabi_sentence_db/visual_genome_selection.json) pins
67 original questions by QA ID. Each question retains its fullwidth question
mark, source ID, release URL, authorship, credit and image-prompted tag.
Two questions from the same image never become adjacent turns.

Place the unmodified pinned README.md and question_answers.json.zip in
`$VG_CACHE`, optionally gzip-compressed. The adapter verifies both files,
the ZIP inventory, all 99,208 groups and the entire sequence of question IDs
before emitting any work. Use a fresh output path for each build.

```sh
mise run snapshot -- --source yahoo-visual-genome-ja --mode full --pinned-cache "$VG_CACHE" --output "$OUT/vg"
mise run build -- --snapshot "$OUT/vg/manifest.json" --format jsonl --shard-compression zstd --output "$OUT/vg-build"
mise run verify-build -- --build "$OUT/vg-build"
mise run export-normalized -- --build "$OUT/vg-build" --output "$OUT/questions.zip"
mise run build-normalized-db -- --archive "$OUT/questions.zip" --output "$OUT/questions.sqlite"
```

Revision `00721940789108f3ab80690848bc922182471937` produced
`build_7d85463f67584f09912e940ce8163e11` from snapshot
`97fc93c34eda1a6b616a9626c8ed1841fe1b911995bba160e477525e311283f4`.
The 23,242-byte normalized ZIP has SHA-256
`2fac7e5bafc20e2a1b1d2ad8f19f440fd328ccb30082e51c63a197964386fc2c`.

## More conversation starters

The [expanded line list](../src/manabi_sentence_db/conversation_initiation_selection.json)
adds 59 remarks to the original 104. Two Astra reviewers screened separate
groups of everyday topics. A further pass looked for invitations, suggestions
and observations that stand alone without the news story. We dropped one
exact match in the earlier dialogue and questions archive. The original
snapshot and the commands above still apply.

Revision `474c336d899befddc28b34cb7ecd861e09357f2d` produced
`build_0412f406ab474e808b5dbe1f601b4b05`. The 50,532-byte normalized ZIP
has SHA-256
`75f1f962ba13c936f2dbb99e45793fb579d444ac855261b88b9458b95146b720`.
Use the new conversation archive in place of the 104-example archive.
All 104 previous work, occurrence and sentence records matched exactly.

## Further Japanese Wikipedia selection

The [second selection](../sources/wikipedia-everyday-extra-20261001.json)
uses the same verified October 1 snapshot and revision, ordinal and hash
checks as the first. We looked for 773 additional topic titles through page
ID 115,000, excluding 514,064 page IDs already selected or reserved.
Of 150 matches, 135 yielded 9,919 candidates after extraction and quality
checks. We selected 39 examples and recovered one more from the earlier
shortlist for 演劇. The 40 examples span 32 additional articles, including
ブランコ, 玩具 and メジロ. Article context, technical descriptions and incomplete
sentences were common reasons to discard candidates.

```sh
mise run build -- --snapshot "$WIKIPEDIA_MANIFEST" \
  --document-selection sources/wikipedia-everyday-extra-20261001.json --format jsonl \
  --shard-compression zstd --output "$OUT/wiki-build"
mise run verify-build -- --build "$OUT/wiki-build"
mise run export-normalized -- --build "$OUT/wiki-build" --output "$OUT/wiki.zip"
mise run build-normalized-db -- --archive "$OUT/wiki.zip" --output "$OUT/wiki.sqlite"
```

Revision `4c5eada995cb80bfb901ed2ebfeebc74d98d40e1` produced
`build_f6ce3e8ca5dccece17d0c1ef9a00bc64`. The 20,629-byte normalized ZIP
has SHA-256
`a18faf196105be6872953488b8192c0188e7909093f6a470c2558be038304d76`.
Of 1,520,837 pages scanned, 32 contributed text. Every occurrence matched
the original ID, revision, ordinal and text. One adjacent pair retained its
context links. Seven gaps remained unlinked.

## Combined checks

| Archive | Works | Exact texts | Added since the 723-example selection |
| --- | ---: | ---: | ---: |
| Wikipedia and simulated reviews | 414 | 619 | 0 |
| Expanded conversation starters | 163 | 163 | 59 |
| Visual Genome questions | 67 | 67 | 67 |
| Further Wikipedia examples | 32 | 40 | 40 |
| Total | 676 | 889 | 166 |

The three new exports passed canonical build verification. We checked every
selected text against the pinned source, compared SQLite work, occurrence
and sentence records with their ZIP equivalents, and verified database
integrity and foreign keys. No new occurrence carried a content flag or
translation. All remain unreviewed.

The comparison covered the previous 48 local archives plus the 619-example
and 104-example archives. We verified each sentence table's digest and row
count. The 39 distinct tables contain 6,621,235 rows including overlap.
After removing the four matches described above, none of the 166 new NFC
text hashes occurred in those tables. This measures local coverage only.
There was no live index update.

## Wider Japanese Wikipedia selection

The [wide selection](../sources/wikipedia-everyday-wide-20261001.json)
adds **1,121 distinct sentences from 997 articles**. Across the three
everyday Wikipedia selections that brings coverage to 1,252 examples on
1,080 pages. This batch includes 317 examples of up to 25 characters,
466 of 26–35 characters and 338 of 36 or more, including punctuation.

We scanned all 1,520,837 eligible articles in the same October 1 dump.
Excluding 514,096 page IDs from existing selections and reservations
left 1,006,741 pages for discovery. Title, category, length and subject
filters narrowed the search. The prose extractor and quality checks
yielded 31,403 candidate occurrences under those filters. Three Astra
6.3 Medium reviewers screened separate packets totaling 8,503 sentences
and shortlisted 1,326. A further pass removed 198 weaker selections,
two duplicate matches and five repetitive or specialist examples.
Only the final pins are needed to reproduce the corpus. Screening was
selective and does not establish factual accuracy or human review.

The overlap check verified sentence member hashes and row counts for
44 distinct sentence tables across 55 local normalized archives. None
of the selected texts matched those Japanese rows by exact text or after
NFKC normalization and removal of punctuation, symbols and whitespace.
This comparison does not cover every serving index.

Use the commands under **Further Japanese Wikipedia selection** with
a fresh output directory and substitute
`sources/wikipedia-everyday-wide-20261001.json` for the document selection.
The build at `1990a33d4a0a45dc1b18188115aa7a439e548d84` used a local
`indexed_bzip2` 2.0.1 reader with five threads for XML decompression.
The standard reader needs no additional dependency. The snapshot,
XML parser, prose extraction and canonicalization were unchanged.

Build `build_5c974d8f68cd63b00308a539796ef025` passed verification.
The 439,910-byte normalized ZIP has SHA-256
`683a54d8661b78d7bd70d337abea41a119211ff6886008efc24668f8ab292b64`.
SQLite integrity and foreign keys passed. All 1,121 occurrences matched
the full-article IDs, revision links, contributor histories and text pins.
Three consecutive pairs retained links and all 121 ordinal gaps stayed
unlinked. The examples remain untranslated and unreviewed under CC BY-SA 4.0.
