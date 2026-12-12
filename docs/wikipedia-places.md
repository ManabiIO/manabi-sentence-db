# Places and daily life in Japanese Wikipedia

The [selection](../sources/wikipedia-everyday-places-20261001.json)
adds 244 examples from 244 articles to the [previous set](wikipedia-local.md).
Six articles had already contributed different examples. The combined
collection has 3,125 distinct texts from 2,838 articles. These October
selections were already represented in the research index.

## Finishing the October review queue

The 4,383 remaining candidates were ranked using the previous 1,308
decisions. Sort by SHA-256 of the UTF-8 prefix rest5 followed by the text
for sampling. Take 120 at random, followed by 120 matching possible context
or syntax problems such as conditional clauses, passive constructions or
long runs of kana or kanji. Split the remaining ranked texts round-robin
between three readers. The first reading used the Japanese text alone.

| Group | Read | Shortlisted | Kept |
| --- | ---: | ---: | ---: |
| Random | 120 | 27 | 16 |
| Alerts | 120 | 18 | 7 |
| Remaining ranked texts | 4,143 | 334 | 221 |
| Total | 4,383 | 379 | 244 |

The second reading checked all 379 choices for missing context, awkward
wording and repetition. A description of a camphor tree as a school symbol
closely resembled an existing example. No retained pair involving a new
text reached 0.55 Dice similarity on character bigram sets after removing
Japanese commas and full stops. The conditional and passive cues were
useful for sampling but would have excluded good examples as hard rules.

- イベントの最後には新入生のための花火が打ち上げられる。
- 低層階は店舗として、上層階は住宅として使用されている。
- 混雑時には整理券が配布される場合がある。

All 5,691 candidates in the resolved queue now have decisions, including
519 selections. These are model readings for language quality. Article
claims have not been fact-checked. The examples keep their unreviewed
status and Japanese Wikipedia contributor attribution, permanent revision
and history links, extraction notice and CC BY-SA 4.0 terms.

Local run directory `data/research/wiki-rest-20261212-PIhaBQ` contains
pack.py, map.json, the five approval lists, merge.py, rejected, decisions.jsonl
and pin.py. The input files pending.jsonl and next.jsonl are in the previous
run `data/research/wiki-finish-20261212-SII7zV`.

## October verification

Clean commit `01952af6173f898f5008125c67c1ce37041f97ed` produced
`build_8cbba2330dd25d0bac5bb416cdf9fac4` from verified cached pages.
The archive has 244 works, occurrences and sentences, with no translations
or neighbor links. The combined archive check accounted for all pins.
Revision links, titles, ordinals, contributor links, occurrence IDs, ZIP
member hashes, SQLite row parity, integrity and foreign keys passed.
The preview passed offline search, pagination, length and batch filtering,
download link and layout checks at 375 and 1,024 pixels.

| File | SHA-256 |
| --- | --- |
| focus/standalone.zip | 0861dd768a6f95eb16745162806c8c27c14f6000a294cad9c6f3f71826665b0b |
| focus/standalone.sqlite | 80bb69632582bf06cecc8c973a4d2f8c20e3ac6188969d2e1c10ede2baefc92f |

## New December research material

The dec directory contains the [December 1 export](https://dumps.wikimedia.org/other/mediawiki_content_current/jawiki/2026-12-01/xml/bzip2/)
piece jawiki-2026-12-01-p5071157p5327592.xml.bz2, verified against
Wikimedia SHA256SUMS. This partial snapshot selects the last piece explicitly.
Select nonredirect article IDs above 5301134, the last October range endpoint.
This excludes updates to previously allocated IDs. The partial snapshot ID
is `b3f34bf2ac4bb9ee3a441f3dc0ac738c8989dd645518c0927f63e9f9f0f49eb0`.

Clean commit `28e678e64e290ea572f657dc6e07f82c616c38e8` produced
`build_7c3c3d460475d1ad29757495c0b2a119`. The local run.py script used
the wrong statistics key when printing the verified catalog. finish.py
reverified that build, exported it and measured overlap with the previous
16,805,142-text index. Archive checks included member hashes and attribution.

| Measure | Count |
| --- | ---: |
| Selected pages | 9,811 |
| Works with retained text | 9,285 |
| Occurrences | 136,322 |
| Occurrences with content flags | 537 |
| Exact distinct texts | 132,912 |
| Already indexed | 2,740 |
| New research texts | 130,172 |
| Research union | 16,935,314 |

- dec/new.zip SHA-256 `f2abc168f711370d6dbd1203a9ebb1faa6dbaf816a9d622cab7d74ff48d6330e`
- dec/union.bin SHA-256 `866c3b5d78b05d5834efac052bc11418c15c364295b38e74f02e328bb6c0d591`

## December quality checks

Read 150 novel texts sorted by SHA-256 of ASCII dec01 followed by the
binary text digest, then 150 more matching a kana or punctuation opening,
long kanji runs, repeated punctuation or possible incomplete endings.
The random sample included a clause that ended at しつつも。 The alerts
included a Wikipedia editing notice and a sentence starting with などが.
Seven random examples and no alerts reached the initial shortlist.

After the wiki_reading.py checks, rank_review.py used 5,691 earlier
decisions to prioritize 4,624 novel candidates. Read the first 100,
including a duplicated particle in 全域ややサーミ文化圏. The three samples
covered 400 distinct texts. The local screen.py flagged 3,114 distinct
texts across the entire December archive for formatting, list endings,
broken wording or editorial notices. These are leads for review, not
confirmed errors. One ranked candidate triggered this pass.

The 18 ranked choices in dec/provisional.json still need a pinned rebuild.
The 4,514 records in dec/pending.json exclude all three samples and the
new flags. Avoid projecting the selection rate to the entire archive.
The ranker still favors geographic descriptions, so keep independent
random samples and diversify subjects. No December examples are included
in the October downloads. No serving data or review states changed.
