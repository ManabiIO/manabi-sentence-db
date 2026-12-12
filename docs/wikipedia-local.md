# Ranking Japanese Wikipedia examples about local life

The [local selection](../sources/wikipedia-everyday-local-20261001.json)
adds 129 texts from 129 articles to the [previous set](wikipedia-seasons.md).
Three of those articles already contributed other examples. The combined
collection has 2,881 distinct texts from 2,600 articles. All were present
in the research union, which remains at 16,805,142.

## Comparing review queues

The starting pool contained 5,023 texts. Order by SHA-256 of the UTF-8
prefix next-wiki followed by the text. Read the first 110 as a random
sample and the first 110 remaining alerts. Alerts included possible
context references, passive constructions, conditional clauses and long
runs of kana or kanji. For example, 応募締切は毎月末で、締切を過ぎてしまった場合は自動的に次回分へエントリーされる。
triggered the conditional rule but makes sense on its own. The random
sample included the source error ことががある。 It was excluded intact.

Use the 668 earlier readings to rank the pool. Skip the two samples
and limit each three-character opening to three appearances and each
six-character ending to four. Read the first 420 remaining examples.
The first reading used text alone. The second checked the shortlist
against article titles and similar sentences from the earlier collection
and within the batch. No retained new pair reached 0.55 Dice similarity
on character bigram sets after stripping Japanese commas and full stops.

| Group | Read | Shortlisted | Selected | Yield |
| --- | ---: | ---: | ---: | ---: |
| Random | 110 | 18 | 16 | 14.5% |
| Alerts | 110 | 17 | 12 | 10.9% |
| Ranked with repetition limits | 420 | 117 | 101 | 24.0% |
| Total | 640 | 152 | 129 | 20.2% |

Successive blocks of 105 ranked texts yielded 30, 23, 28 and 20.
The higher yield includes the effects of repetition limits. The training
examples favored local geography and seasons, which also dominated the
ranked group. Keep drawing independent samples to catch other topics and
source errors. These are assistant screening decisions. All examples
retain the unreviewed label. Article claims have not been fact-checked.

## Reusing the ranking tool

Run the following from the repository root with a fresh output path.

```sh
run=data/research/wiki-finish-20261212-SII7zV
.venv/bin/python tools/rank_review.py "$run/decisions.jsonl" "$run/pending.jsonl" "$run/reranked.jsonl"
```

Training rows require text and a boolean selected field. Queue rows
require text and its exact UTF-8 SHA-256 in text_sha256 or sha256.
The tool rejects duplicate texts, overlap with past decisions and
mismatched hashes. Each row keeps its source fields. It counts each
distinct one- through four-character sequence once per text, including
start and end markers. The weight is the log of the smoothed selection
rate divided by the overall rate, using eight prior observations at the
overall rate. Divide the sum by the square root of the number of unique
sequences. Break ties by exact digest. Scores only determine reading order.

The run contains split.py, priority.py, combine.py and rejected.
The original ranked.jsonl used the previous run's decisions. For the
next pass, next.jsonl ranks all 4,383 remaining candidates using the
updated 1,308 readings. The two sets together account for all 5,691
resolved candidates without duplication.

## Verification on 12 December 2026

Clean revision 6f8f9fec498b64a47d11b1e3a63dfec522474dab produced
build_a946c749084383262b1daf3f5eb1dc63 from the October 1 snapshot's
verified cache pieces. The standalone export has 129 works, occurrences
and sentences, no translations and no neighbor links. Verification
matched occurrence IDs, ordinals, texts, article revisions, titles and
history links against the source records. The combined comparison
accounted for all twelve selection files. SQLite integrity, foreign keys
and table parity with the archive passed. The preview covers all twelve
selections. Downloads contain only the new examples. Preserve Japanese
Wikipedia contributor credits, revisions, histories, extraction notices
and CC BY-SA 4.0 terms.

| File | SHA-256 |
| --- | --- |
| standalone.zip | e5427703c38b03d6e7d92054de2a9053d40fe24c0b8fa9accb11dfadf4192896 |
| standalone.sqlite | 24c0137a29ee6b6f0f05ba0cf518da0150790266a400fbe3fcf72758d806f648 |
