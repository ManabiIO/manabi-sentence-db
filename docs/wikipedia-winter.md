# December Japanese Wikipedia reading selection

The [December pins](../sources/wikipedia-everyday-winter-20261201.json)
add 170 distinct examples from 138 articles. The combined selection now
has 3,295 texts from 2,976 articles. These examples are already in the
[16,935,314-text research union](wikipedia-places.md). That count includes
unfiltered and context-dependent material.

## Selection

Start with the 4,514 pending December records. Order by SHA-256 of UTF-8
winter followed by the text. Read 120 at random, followed by the first
120 remaining matches for reported speech, qualifications, repeated kana
or long character runs. Split the rest round-robin in ranked order. Read
the first partition in full. In the other two read the 196 texts up to
46 characters matching the everyday topic list in topics.py. The different
sampling methods and readers limit comparisons between groups.

| Group | Read | Shortlisted | Kept |
| --- | ---: | ---: | ---: |
| Earlier December top 100 | 100 | 18 | 15 |
| Random | 120 | 20 | 12 |
| Alerts | 120 | 19 | 12 |
| Full partition | 1,425 | 155 | 89 |
| Everyday topic matches | 196 | 63 | 42 |
| Total | 1,961 | 275 | 170 |

Review the shortlist with titles and compare every new example to the
others and the 3,125 earlier selections. No pair involving a new text
reached 0.55 Sørensen–Dice similarity on character bigram sets after
stripping Japanese commas and full stops. Examples include the following.

- 長い冬が終わり、森の動物たちは冬眠から目を覚ます。
- 団子とは、穀物の粉を水や湯でこねて丸め、蒸したりゆでたりした食べ物である。
- 式典などの学校行事では制服の着用が定められているが、通常は私服でもよい。

The random sample caught を指する and を通する, while the alert sample
caught ものよるものである. The topic group included 描かれいる.
The new ending filter in tools/wiki_reading.py matches 13 of the 132,912
distinct December archive texts, five of the 4,624 original ranked
candidates and none of the combined reading selections. It does not
modify the source archive. Retain valid forms like 直通する and 共通する.

The local run directory is data/research/dec-reading-e1sIeIee. Use map.json,
topics.py, review.py, the approval lists and rejected to trace the choices.
The 7,652 distinct decisions in decisions.jsonl include 689 selections.
Reranking the 2,653 unread partition entries and applying the new filter
left 2,652 in next.jsonl. The earlier random and alert samples drawn before
ranking remain separate. Use the December partial snapshot and page range
documented in [the acquisition notes](wikipedia-places.md).

## Verification

Clean commit 8532d9c4275a6c49b8b714a6907923f26ea6c8d6 rebuilt the
selection directly from the checksum-verified December XML. Build
`build_0835424368424fce6545a9e62da2182f` contains 138 works, 170
occurrences, 170 texts, three adjacent pairs and no translations.
All occurrences matched the bulk archive on page, revision, ordinal,
identity and text. Neighbor links preserve gaps. The combined archive
check accounted for every pin. ZIP hashes, SQLite integrity, foreign keys
and row parity passed. Offline preview checks passed at 375 and 1,024 pixels.

| File | SHA-256 |
| --- | --- |
| standalone.zip | 5b5880e2200407513063c7116b99e2ce9d5887991c798c1f8d9eb6a4ed6b747c |
| standalone.sqlite | 9ae06094f527793e696a8680f70b9826d33e137521ff9cd24841bbb344509ad3 |

Preserve Japanese Wikipedia contributor attribution, history and permanent
revision links, extraction notice and CC BY-SA 4.0 terms. Model screening
leaves the unreviewed label intact. Article claims were not independently
fact-checked. Serving data is unchanged.
