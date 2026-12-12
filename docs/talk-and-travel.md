# Conversation and travel, 12 December 2026

The [previous exact Japanese index](question-review.md) held 16,803,351
texts. Merging the new archive added 717 and brought the research union
to **16,804,068**. An independent ordered comparison checked the entire
delta against the SHA-256 hashes of the selected Japanese texts.

| Collection | Before | New | Total |
| --- | ---: | ---: | ---: |
| Conversation starters | 163 | 246 | 409 |
| Simulated hotel reviews | 337 | 325 | 662 |
| Simulated sightseeing reviews | 191 | 146 | 337 |
| Total | 691 | 717 | 1,408 |

The new archive contains only the two source partitions. It supersedes the
previous conversation and Quasi review records. Keep the 91 Wikipedia
examples packaged with the [original reviews](everyday-japanese.md).
No translations, serving activation or human certification were added.

## Source and screening

[Yahoo Japan Conversation Initiation](https://github.com/yahoojapan/yj-ci-dataset/tree/5419a5be7a06ea37cb4aa99919955f9fed8dc0ae)
supplied independent crowdwritten remarks prompted by news. We used only
the second field of the separate training file. The 90,000 lines gave
42,982 distinct strings meeting the adapter form, 42,869 passing unflagged
text checks and 42,140 outside the prior index. The original full stops
remain, including on questions. There are no news summaries or social posts
in the export.

[Quasi Japanese Reviews](https://github.com/megagonlabs/quasi_japanese_reviews/tree/2a69131592b85d30b33ebb99860b101e9f3c8d27)
supplied the original crowdwritten utterances from simulated visits.
These examples cannot verify prices, services, schedules or actual visits.
Of 6,299 distinct utterances passing the adapter form, 6,298 passed
unflagged text checks and 5,759 were outside the prior index. Keep the
simulated label, original split and zero-based utterance index.

Both sources are CC BY 4.0. The build retains author credits, snapshot,
revision, source line and unreviewed status. The model screening prioritized
standalone phrasing, everyday vocabulary and natural syntax. It rejected
topical reactions that require missing articles, awkward wording, fragments,
repetitive boilerplate and source errors. The original text was never
corrected. For example 楽しめるました was excluded.

## Samples and selection

Within each outside pool order by SHA-256 of the UTF-8 string talk-v1
followed by the unchanged Japanese text. Read the first 100 and the first
100 remaining alerts per source. The latter use possible missing context,
long kana runs and doubled particles. For example the alert for ここ
also caught ここの居酒屋の手羽先、美味しいんですよね。 which was retained.

| Reading | Conversation read | Included | Travel read | Included |
| --- | ---: | ---: | ---: | ---: |
| Random | 100 | 11 | 100 | 30 |
| Alerts | 100 | 9 | 100 | 24 |
| First packet, Astra | 1,400 | 131 | 1,853 | 288 |
| Further topic and grammar matches | 433 | 95 | 333 | 129 |
| Total | 2,033 | 246 | 2,386 | 471 |

After the two samples, the conversation filter emphasized everyday subjects
and removed common news topics and context markers. The resulting 4,199
conversation and 5,559 travel candidates were split round-robin into three
packets per source. The first packets received a full reading. Further
readings covered filtered subsets of the other packets. The overall yields
therefore do not estimate the quality of the complete sources. A second
pass screened the shortlist and compared character bigrams with the earlier
archives and within the batch. Seven of 724 provisional selections were set
aside after inspection of pairs with Dice similarity of at least 0.68.

## Verification and continuation

Clean revision f24e3badb1d16e0a763bcbdebc6e9c15586fa237 produced
build_d15ef07c2bea37225d6f6926ea42c6f8. The 934 works contain 1,408 distinct
texts at 1,408 positions. Verification checked the publisher fields and
unit offsets, source hashes, license, credits, archive members, SQLite
records, integrity and foreign keys. All 691 earlier occurrence IDs and
positions survived. Previously empty neighbor fields gained 93 links.
There are 154 adjacent pairs and 320 breaks between selected units in
the same review. No conversation lines link to one another.

The local run is data/research/talk-20261212-trRJHB. Its gather.py,
split.py, review-rest.py and trip-filter.py preserve the intake and
sampling expressions. The files chat-unread.jsonl and trip-unread.jsonl
contain 2,366 and 3,373 remaining candidates with exact hashes and source
positions. A further 37,741 chat texts outside the topic screen remain
in the full local pool. Use union.bin as the baseline for the next
[incremental merge](question-review.md#reusing-the-exact-index).

| Local file | SHA-256 |
| --- | --- |
| talk.zip | 1a0c1d9d11b9e4f9517cf5177647c4985405d972cdf8d434347461a69ffebb90 |
| talk.sqlite | e249777c082031fd16c197e9ba75cca31c8698fd2db32f02943b2b713fa03e60 |
| union.bin | 40962571b2cfc0692d34690b42599b6ad0f12613b33f10e30ab3a9e515e8e999 |
