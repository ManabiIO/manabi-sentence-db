# VFD dialogue review, 12 December 2026

After the [Wikipedia cache review](wikipedia-cache-review.md), the research
union grew from 16,799,920 to **16,800,584 distinct Japanese texts**.
All 12,098 remaining candidate hashes were absent from the previous union.
The 664 new texts are counted once, regardless of speaker or source copies.
Replace the previous VFD partition with this normalized ZIP. Keep the other
sources. No production activation or translations are included.

## How the 664 were selected

| Review group | Read | Included |
| --- | ---: | ---: |
| Random | 200 | 56 |
| Flagged | 200 | 27 |
| Everyday vocabulary without an alert | 1,774 | 581 |

From a checkout with the previous selection (cc7d4ba), use the sampler from
2149696 with that checkout's src directory on PYTHONPATH. The release scan
excludes pinned turns, so the old queue correctly fails against the new pins.

```sh
python tools/vfd_batch.py "$archive" "$fresh" sample --packets "$queue" --size 200
```

The sampler checks the pinned release, packet digests, text hashes and
membership. It orders distinct texts by seeded SHA-256 independently of
packet order. Draw random texts first, then sample remaining alerts, then
take all remaining everyday keyword matches without alerts. The size caps
only the first two groups. The three text arrays and corresponding hash
arrays reproduced the original review inputs in order.

Models read the text arrays without row metadata. One additional reading
covered the final 174 everyday texts. Both readings selected 35 of those.
The review prioritized natural complete spoken turns that work without the
photo. Random sampling surfaced errors such as 休んでくだだい. A flag can
also catch a usable sentence like 順調すぎて怖いくらいだよ. The three groups
have different selection probabilities. Their pooled acceptance rate
cannot estimate the quality of the whole queue.

Of 712 provisional selections, 15 were held out by spelling and one-edit
comparisons, 11 by context or content checks and 22 after further reading
and bigram comparison. Comparison keys never replace Japanese text. The
source is Yahoo VFD, CC BY 4.0, hypothetical photo-prompted dialogue written
by crowdworkers. Keep the original absence of punctuation, source roles,
attribution, missing-image tag and unreviewed state. No human sign-off
is implied.

## Local receipts and continuation

Under data/research, the archive is scale-ja-20261212-IHuYAN/snapshot/yahoo-vfd.zip.
The previous queue is dialogue-ja-20261212-duxhCt/next. The new run directory
is wiki-practice-20261212-TXPl6P. Its next directory holds 9,924 texts after
removing the entire 2,174-text review. The inherited baselines in the queue
manifest describe initial preparation. The later union check used base.py.

A follow-up reading of 200 random and 200 flagged texts from next found
another 63 possibilities after filtering. The 400 reviewed hashes are recorded
in upcoming/reviewed.json, leaving 9,524 unread. The pending.json file in
upcoming includes the 63 plus three cases for reconsideration. One edit
can change meaning, as in 暗く versus 眠く or 歌って versus 踊って. Check
these matches individually. Two reconsiderations belong to the previous
review. The pending and unread directories repackage the original packet
lines separately. Both were checked against the new release selection.
Use unread for fresh samples. None of the pending 66 count toward growth.

## Build verification

The clean build at 78e6f3e produced build_f1ed6acdc4b9cc686484d03a14bb36cc
with 291,020 works, 477,238 occurrences and 246,322 distinct texts.
The additions comprise 216 opening texts and 448 replies across 1,500
occurrences on 1,499 source rows. Of those occurrences, 1,095 have a
verified neighboring turn. All prior occurrence IDs, work IDs, sentence
IDs and positions matched. The checks also covered source fields, physical
line links, licenses, archive members, SQLite integrity and foreign keys.

| File | SHA-256 |
| --- | --- |
| vfd.zip | b06d9ae3ed65315018512a70face3f17a90f008dd5a33ff48205957328f49c5c |
| dialogue-additions.zip | 171041f5513bece1fc8e66983223a1e4355c3abe462041e256d154bd507cb44a |
| approved.json | bb26f3d57f7a078cfc7f830d0b640ac08e8083bfc477836e72e8ef8aff7f294b |
| pending/manifest.json | 56ea91458bf04f82729206da884c2d1cf297f21a8cf328c4106d1fe28d66ec49 |
| unread/manifest.json | ff610c545f54ef3eca20dd567cd88b35230cdfa92acef260f0497259d50caf86 |
