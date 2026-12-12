# December reading follow-up and revised Wikipedia articles

The [new pins](../sources/wikipedia-everyday-snow-20261201.json) add
105 examples from 96 articles. Nineteen articles were already represented
in the [previous reading collection](wikipedia-winter.md). The combined
collection contains 3,400 distinct texts from 3,053 articles. The source
is the same partial December 1 snapshot described in
[the acquisition notes](wikipedia-places.md).

## Screening the 2,652 remaining candidates

Order the texts by SHA-256 of the UTF-8 prefix snow followed by the
text. Read the first 90, then the first 90 remaining entries with possible
context or syntax problems. Alerts include reported speech, qualifications,
causal language, long character runs and enumeration. Split the remainder
round-robin in ranked order. Retain up to 39 characters for the next reading
and defer specialist vocabulary, sensitive terms and repeated constructions.
Read all 924 remaining matches. The other 1,548 texts in deferred.jsonl
were screened automatically only. Keep them separate from training decisions.

| Group | Read | Shortlisted | Kept |
| --- | ---: | ---: | ---: |
| Random | 90 | 15 | 11 |
| Alerts | 90 | 13 | 9 |
| Shorter texts | 924 | 125 | 85 |
| Total | 1,104 | 153 | 105 |

The second pass compared the shortlist with source titles and previous
selections. Keep only one example about changing set lists between
performances, even when the order of 選曲 and 曲順 differs. No retained
new pair reached 0.55 Dice similarity on character bigram sets after
removing Japanese commas and full stops.

- 織り上がった生地は水に通して縮ませ、陰干しして仕上げる。
- 飼育する羊は、敷地内の除草にも活用されている。
- 地震の規模が同じでも、震源からの距離や地盤の違いなどによって震度分布は異なる。

## Reading filter checks

The new rules catch forms such as を示する and をの伸ばしている,
references to absent tables and lists, and explanations deferred until
later in the article. They flag 14 additional texts in the original
4,624-candidate queue and no additional texts among the 3,400 examples.
The context rule for 本人 and 本文 had also matched inside 日本人 and
日本文化. Exempting the preceding 日 cleared four older examples of
that warning and recovered three new candidates in the December new-page
archive. These candidates need the same editorial scrutiny as other texts.

The local run is data/research/dec-revisions-7185VHJQ. See map.json,
route.py, review.py, reject and recover.py for the sampling groups, routing,
reconciliation and check of newly eligible readings. The cumulative training
set contains 8,756 distinct decisions. The reading selections remain
unreviewed. Model screening evaluates language quality and does not
independently verify factual claims. Preserve the CC BY-SA 4.0 license,
Japanese Wikipedia contributor credit, permanent links, article history
and extraction notes. Serving data is unchanged.

## Verification of the reading selection

Clean commit c843b1a479d615f035195c7586b7dda058fd160f rebuilt the
105 examples from the December XML. Build
`build_bf33af08967e621b58d4c904b70615df` contains 105 occurrences,
96 works, no neighbor links and no translations. Source identities,
revisions, text, ordinals, attribution and the combined pin coverage
matched the expected records. ZIP member hashes, SQLite integrity,
foreign keys and row parity passed. The preview passed offline search,
pagination, filters, downloads and layout checks at 375 and 1,024 pixels.

| File | SHA-256 |
| --- | --- |
| focus/standalone.zip | a2d31e6692163ddfd7403ddb5ee80b5f8f4780b484bc26bac57c04f80cef584a |
| focus/standalone.sqlite | f380acff8bf68ab5ce9aa235446199ed630696c78c84cc6530bcc70e15542135 |

## Revised pages in the last December file

Select article IDs up to 5,301,134 with revision timestamps on or after
October 1 UTC in the same December partial snapshot. This is a timestamp
screen, so some pages may already have had that revision in October.
The research count measures new exact texts against the entire previous
index, including the earlier December batch. Minor edits can still count
as distinct. Never interpret this count as a count of good examples.

Clean commit da0e5ed93204271835bfb9af9b1a784c84eb6a38 produced
`build_8789465b516a9b1b6e748650346be944`. See run.py and qa.py.
Verification covered the canonical build, archive hashes, attribution,
review states, exact-text overlap and ordinal neighbor links.

| Measure | Count |
| --- | ---: |
| Selected pages | 15,717 |
| Works | 15,145 |
| Occurrences | 221,963 |
| Flagged occurrences | 1,160 |
| Adjacent pairs | 127,521 |
| Distinct texts | 216,375 |
| Previously indexed | 167,080 |
| Research increase | 49,295 |
| Research union | 16,984,609 |

- pages.json SHA-256 `55040e340cf4529f8341a094de982fc80bc29f321d1109499cdf98e00200159c`
- new.zip SHA-256 `6be3638f67ec8e4c9f4ffc4672f6ebb92cd24d488f380bd55afc380e5b760a59`
- union.bin SHA-256 `e901893a3a9dd11c88e140e36e6178b386e8049ed35f917e3208d57b56830bb2`

Read 100 novel texts in SHA-256 order using the ASCII prefix changes
and the binary text digest. Then read the first 100 of 1,574 remaining
alerts, including long kanji runs, doubled stops and absent lists.
The random sample included a caption ending in ラブライブ! and the
alerts included two double stops and references to missing tables.

Using the updated filter and training decisions produced 1,857 ranked
candidates. Read the top 100 separately. The three samples spanned
300 distinct texts. Six entries from the first two samples appeared lower
in the ranking. See second.py and new-notes.json. Of the ranked entries,
29 provisional examples including one random choice passed the similarity
screen. They still need source verification and a pinned rebuild.
The remaining 1,751 ranked candidates are in new-unread.json.
