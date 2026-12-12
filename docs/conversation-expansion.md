# Further Japanese conversation screening, 12 December 2026

The [previous research union](conversation-ranking.md) grew from 16,805,042
to **16,805,142** distinct Japanese texts. The replacement collection has
819 conversation starters and the unchanged 1,663 simulated travel examples.
Only the second training field of Yahoo Japan Conversation Initiation was
used. Both CC BY 4.0 sources retain original wording, credits and unreviewed
status. No translations or serving changes were made.

## Comparing selection methods

The starting pool held 35,091 lines. Set aside 22 previously identified
truncations, order by SHA-256 of the UTF-8 prefix next4 followed by text
and take 300 before any topic filtering. Rank the remainder using the
7,049 earlier decisions, including 556 positive lines. For each distinct
one- through four-character substring with boundary markers, compute
the log of the smoothed selection rate divided by the overall rate.
Use eight observations at the overall rate as the prior and divide the
sum by the square root of the number of distinct substrings.

Skip common news topics and limit repeated prefixes and endings. Split
off possible missing antecedents, long character runs, repeated particles
and similar alerts. Shuffle each group using the prefix next4blind.
Read the first 150 in each ranked group before further filtering. Then
read additional topic and language matches. These are model readings.

| Group | Read | Selected |
| --- | ---: | ---: |
| Random | 300 | 8 |
| Ranked sample | 150 | 17 |
| Alert sample | 150 | 3 |
| Additional ranked matches | 638 | 64 |
| Additional alert matches | 141 | 8 |
| Total | 1,379 | 100 |

The first ranked sample yielded 11.3% compared with 2.7% at random.
This comparison includes the effects of the topic and repetition filters.
The alert sample yielded 2.0%. One useful exception was 勤務時間以外は仕事から離れたいですね。
The long kanji sequence is natural. A second reading of all 135 provisional
selections considered character bigram Dice matches at or above 0.57.
It removed 35 examples for repetition, missing context or wording.
For example, a flight question was already represented with 最後に
in place of 最近.

## Verification and continuation

Clean revision 6291bb8c166e21dc268a5fa948dfd27b7a151b23 produced
build_f4e97dc0e75137f714b8b28b72efd8d1. All 2,382 prior occurrences
survived. The 1,457 works have 2,482 occurrences and distinct texts,
430 adjacent pairs and 595 gaps without links. Checks covered source
positions and credits, member hashes, SQLite parity, integrity and
foreign keys, and the complete ordered difference of the Japanese indexes.

The local directory data/research/chat-more-20261212-ZmQKsP contains
rank.py, filter.py, picks.py, combine.py, rejected and queue.py.
Use decisions.jsonl for the 8,428 decisions and pending.jsonl for the
33,712 remaining lines including the 22 flagged truncations.

A separate Wikipedia pass used wiki.py and resolve2.py. Starting with
116,998 lower-tier candidates, exclude all 2,606 existing pins and the
three earlier mix packets. Restrict repeated pages and patterns, then
filter for everyday topics. The 5,691 candidates in wiki-resolved.json
were checked against the three [cache builds](wikipedia-cache-review.md)
including document indexes, shard hashes, revision, position, text,
occurrence ID, flags, license and attribution. The first 150 text-only
readings produced 32 provisional choices in wiki-first150-shortlist.json.
Resume with index 150 of wiki-blind.json. These are already in the
research union and have not been added to the curated Wikipedia set.

| File | SHA-256 |
| --- | --- |
| talk.zip | b6280e6f87d64ea1e9925a6be366bf8ef5bd0a73b43262dcf2505cd3dcd65513 |
| talk.sqlite | faa6a1b435eb72ec6b6d4d6be333bd9e564e076b5dc5079f658d04b5715ed62b |
| union.bin | 97177d3e251d4b96ec7752d91d4d9ecf61921b5a11c9cdf743c7a7a1db36f682 |
