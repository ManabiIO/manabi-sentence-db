# Everyday Japanese from Wikipedia and simulated reviews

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

## Separate conversation supplement

* [Yahoo Japan Conversation Initiation](https://github.com/yahoojapan/yj-ci-dataset/tree/5419a5be7a06ea37cb4aa99919955f9fed8dc0ae#license)
  offers crowdwritten text under CC BY 4.0. [Akasaki and Kaji](https://aclanthology.org/N19-1400/)
  describe how it was collected. The [line list](../src/manabi_sentence_db/conversation_initiation_selection.json)
  admits 104 independent remarks from the second field of `tgt-sep_train.tsv`.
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
can be imported alongside the 619-example batch above.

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

## Further open Japanese source

* [Yahoo Japan Japanese Visual Genome VQA](https://github.com/yahoojapan/ja-vg-vqa/tree/9a19236618563ca9b08d9f1e5cfa8b2869714063#license)
  offers 793,664 crowdwritten Japanese question-answer pairs under CC BY 4.0.
  [Shimizu, Rong and Miyazaki](https://aclanthology.org/C18-1163/) describe
  the collection. Select only standalone questions by `qa_id`, limit repetitive
  counting and color questions and omit images, image-dependent questions
  and short answers. The annotation license does not convey image rights.
