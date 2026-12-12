# Conversation and travel follow-up, 12 December 2026

The [previous collection](talk-and-travel.md) grew from 1,408 to 2,232 distinct
texts across 1,207 works. The replacement archive adds 824 distinct Japanese
texts to the research union, bringing it from 16,804,068 to **16,804,892**.
The separate Wikipedia selections remain unchanged.

| Source | Earlier | Added | Total |
| --- | ---: | ---: | ---: |
| Yahoo Japan Conversation Initiation | 409 | 160 | 569 |
| Quasi Japanese Reviews, hotels | 662 | 454 | 1,116 |
| Quasi Japanese Reviews, sightseeing | 337 | 210 | 547 |

Both sources retain their CC BY 4.0 attribution and original Japanese
wording. Only field two of the separate Yahoo training file was used.
The travel examples are simulated reviews. All examples remain formally
unreviewed. This offline build contains no translations.

## Screening

All 2,366 remaining topic-filtered conversation candidates and 3,373
remaining review candidates from the prior run received individual model
readings. Order the combined pool by SHA-256 of the bytes of "more" followed
by the UTF-8 text. Take 120 at random, then the first 120 remaining matches
for possible missing context, conjunctions, long kana runs or awkward
inflections. Distribute the rest round-robin among three Astra reviewers.

| Group | Read | Shortlisted | Final conversation | Final travel |
| --- | ---: | ---: | ---: | ---: |
| Random | 120 | 36 | 6 | 24 |
| Alerts | 120 | 24 | 3 | 20 |
| Packet 0 | 1,833 | 252 | 46 | 195 |
| Packet 1 | 1,833 | 243 | 54 | 170 |
| Packet 2 | 1,833 | 355 | 51 | 255 |

The second pass compared all 910 shortlisted texts against earlier
collection texts and each other using character bigram Dice similarity
of at least 0.68. It also examined conversation starters and flagged
review sentences for missing context and wording. Together these checks
removed 86. For example, two traffic complaints differed only by ただ、
so only the direct version survived. The alert for ですが、 also found
a useful explanation of why unnumbered room keys are confusing.
The selection rates apply only to these previously filtered queues.

## Checks and next pool

Revision c989291fc7056ed30c645ab9d41c72af77d28156 produced
build_2ac229003d6de4605570d00ad4d46e77. All 1,408 previous occurrence IDs
and positions survived. Earlier records gained 203 neighbor links. There
are 430 adjacent pairs and 595 ordinal gaps with no links across them.
Verification compared every position against the source snapshots and
checked credits, revision, source hashes, archive members, SQLite contents,
integrity and foreign keys. An independent ordered comparison confirmed
the entire difference between the two exact Japanese indexes.

The run directory is data/research/talk-more-20261212-flVzvH. It includes
pack.py, combine.py, rejected, chosen.json, check-all.py and index.py.
Use union.bin for the next incremental merge.

| File | SHA-256 |
| --- | --- |
| talk.zip | 6d3a45b4e7eeb148078c9645ae290f006e24e382f25185e2b20601f1e2ced492 |
| talk.sqlite | 4b40c7b6aabc625cbd2cbf783a7fa0cc313e6268f3fe8eb20146c960ef0e9d95 |
| union.bin | d094f086ab43282b48bb474a04508bd19d07ab018276da77688e42e424102053 |

A further 37,741 conversation texts remain outside the first topic screen.
The local next.py script uses smoothed character bigram and trigram
frequencies from 406 selected lines among 4,399 previously screened lines
to prioritize reading. The highest scores overrepresented warnings ending
in 気をつけないといけませんね。 The diverse.py pass caps repeated openings
and endings, excludes common warning patterns and screens for overlap
at 0.55. The resulting 442 ranked examples, 547 alerts and separate 150
random lines await review. None count toward this increase.
