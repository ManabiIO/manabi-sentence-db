# Dialogue and reading review, 12 December 2026

The [previous VFD review](vfd-practice.md) left 9,524 unread texts and 66
to reconsider. The models screened both sets. The research union grew by
2,624 to **16,803,208 distinct Japanese texts**. The 186 Wikipedia
selections already occur in the [cache exports](wikipedia-cache-review.md)
and are counted only once. These are offline research results. The source
occurrences retain their unreviewed state. There are no new translations.

## Dialogue

The 9,524 texts were ordered by SHA-256 of the bytes of the word
`end` followed by the binary text digest. The first 250 formed the random
sample. The next 250 matching the VFD risk expression formed the alert
sample. Three Astra readings covered the rest in consecutive groups.

| Group | Read | Included |
| --- | ---: | ---: |
| Random | 250 | 80 |
| Alert | 250 | 61 |
| A | 3,008 | 525 |
| B | 3,008 | 777 |
| C | 3,008 | 1,118 |
| Prior reconsiderations | 66 | 63 |

The prior full-union comparison covered the entire candidate pool. Verified
packet membership and disjointness from the intervening 664 additions
allow reuse of that comparison. The inclusion counts reflect additional
context, spelling and near-duplicate review. Of 68 one-edit alerts, six
were retained because the change was meaningful. For example 暗く and
眠く describe different changes. A separate bigram Dice pass compared the
batch against earlier selections and earlier rows at 0.84. It surfaced
17 pairs, of which 14 led to exclusions.

The rebuilt Yahoo VFD partition contains 248,946 texts, 482,962 occurrences
and 292,463 works. Replace the previous VFD partition. Keep separate AMI and
JCommonsenseQA data. Of the additions, 799 are opening texts and 1,825 are
replies. The 5,724 occurrences come from 5,697 rows. Of these occurrences
4,297 have a neighboring turn. Source checks covered physical lines, exact
NFC text, speaker, reciprocal links, missing-image tag, attribution and
CC BY 4.0. All prior occurrence IDs, positions and sentence links survived.
These are imagined, photo-prompted turns and some rely on conversation
context. Original missing final punctuation is preserved.

## Second reading

The three different acceptance rates motivated a second reading balanced
by group and decision. With the repository src on PYTHONPATH, run these
commands in a fresh output location using the local run as the input.

```sh
run=data/research/dialogue-end-20261212-wrdneJ
python tools/review_audit.py sample "$fresh" "$run/bulk-approved.json" \
  "$run/a-text.json" "$run/b-text.json" "$run/c-text.json"
python tools/review_audit.py compare "$fresh" "$run/calibration-held.json"
```

The accepted hash list covers only the supplied groups. Give the reviewer
only text.json and collect zero-based indices to hold out. The separate
key.json file binds text hashes to first decisions. The replay matched all
180 hashes in order. The second reading agreed on 116 of 120 accepted and
51 of 60 skipped texts. The four accepted disagreements involved implicit
context, such as どうやって持ってきたのそれ. The nine skipped disagreements
are candidates for another pass, including おかしくて笑っちゃうわ. These
judgments do not override the first decisions. The stratified results
measure model agreement on this sample, not human-rated accuracy.

## Japanese Wikipedia

Three disjoint packets held 1,494, 1,494 and 1,493 distinct tier 3 and 4
texts. They draw from cache pieces 36–100 after skipping the first 682,
250 and 248 ranked entries respectively in the three previous queues,
excluding pinned text, flagged wording and version 4 suspicion matches.
Some earlier noncontiguous readings may recur. A second pass read the 272
shortlisted examples, compared bigrams with the previous 2,420 and within
the shortlist, and retained 186 from 182 articles. The combined collection
now has **2,606 texts from 2,334 articles**. Of these texts, 856 have up to
25 characters, 1,034 have 26–35 and 716 have 36 or more.

The selection in sources/wikipedia-everyday-further-20261001.json rebuilt
from checksum-verified cached pages with the October 1 snapshot. Every
occurrence ID, page, ordinal and text matched the original export. There
are no adjacent selected ordinals. The combined preview checks every pin
against its normalized record, revision and attribution. Keep article
history and CC BY-SA 4.0 credits. Claims were not independently fact-checked.

## Verification receipts

Both builds passed archive checks, SQLite integrity and foreign keys.
The private previews passed search, paging, filters, source links and
layout checks at 375 and 1,024 pixels. The run directory above retains
the QA records, builds and review packets. The Wikipedia outputs are
under focus.

| Build | ID | Normalized ZIP SHA-256 |
| --- | --- | --- |
| VFD | build_7927695aae0bed69dff4ccafb2e71464 | 0f10bf76a89a74d6a8bb2f09317a68a2dc2a04cdc15cbf11a7934541b3322435 |
| Wikipedia | build_702b53ba875fea379831bf290a6c6dad | 7899db52be9478fdd442a6f68cb2a40beba74295cacb7ccc5fa177253a8d1b11 |
