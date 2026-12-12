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

## Further open Japanese sources

These are research leads. Their text is outside this batch.

* [Yahoo Japan Conversation Initiation](https://github.com/yahoojapan/yj-ci-dataset/tree/5419a5be7a06ea37cb4aa99919955f9fed8dc0ae#license)
  offers crowdwritten text under CC BY 4.0. [Akasaki and Kaji](https://aclanthology.org/N19-1400/)
  describe how it was collected. Start with the second, conversational field
  of `tgt-sep_train.tsv`. Exclude the news summaries, social posts, quotations,
  automatic split fragments and reactions that require the missing news story.
* [Yahoo Japan Japanese Visual Genome VQA](https://github.com/yahoojapan/ja-vg-vqa/tree/9a19236618563ca9b08d9f1e5cfa8b2869714063#license)
  offers 793,664 crowdwritten Japanese question-answer pairs under CC BY 4.0.
  [Shimizu, Rong and Miyazaki](https://aclanthology.org/C18-1163/) describe
  the collection. Select only standalone questions by `qa_id`, limit repetitive
  counting and color questions and omit images, image-dependent questions
  and short answers. The annotation license does not convey image rights.
