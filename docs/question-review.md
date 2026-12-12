# Practical Japanese questions, 12 December 2026

The [prior question selection](everyday-japanese.md#everyday-questions-from-japanese-visual-genome-vqa)
grew from 67 to 210. Replace the previous Japanese Visual Genome partition
with this one. All 67 previous works, occurrences and sentence records
match exactly. The 143 added questions increase the [local research
union](dialogue-and-reading.md) from 16,803,208 to **16,803,351**.
The research count includes historical records and does not imply serving
eligibility. No production changes or translations were made.

The [publisher](https://github.com/yahoojapan/ja-vg-vqa/tree/9a19236618563ca9b08d9f1e5cfa8b2869714063#license)
credits Japanese crowdworkers. Keep the annotation credit and CC BY 4.0
license. The adapter emits one independent question per work, with the
original fullwidth question mark and the image-prompted tag. Images,
answers and object annotations are excluded. Some questions still assume
a conversation or situation. All have unreviewed status.

## Screening

The pinned release contains 99,208 groups of eight questions. Checking group
and QA IDs, limiting to the adapter's Japanese text pattern, taking the first
ID for each exact text and removing the 67 existing texts left 233,324
distinct questions. The local run is data/research/questions-ja-20261212-pPZ5zU.
Its raw.py and pools.py files preserve the intake and expressions.

A first pass looked for practical expressions and removed common visual
prompts such as colors, counts, positioning and descriptions of people.
A second pass recovered narrower requests including prices, schedules,
directions, access and ingredients. The two passes yielded 2,518 and 1,123
distinct texts. Each was ordered by SHA-256 of the UTF-8 prefix vg-life
followed by the question. Interleaving the combined list into three groups
produced 1,214, 1,214 and 1,213 candidates. Two Astra reviewers read the
first two groups. The third received additional pattern filtering and
subset reading. The final selection includes 52, 35 and 47 respectively.

Two separate readings outside those groups used SHA-256 with the prefix
vg-control. The first 100 texts made up a random control. The next 100
matching warnings for long kana strings or possible typing errors made
up the targeted sample. These are samples of the remaining pool only.
Examples of real defects included ホームにに and ありますすか. A long
kana run can be legitimate, as in 駅のまわりはどんなところですか？
Six random and three targeted questions survived. No wording was repaired.

The final 169 provisional questions included eight exact overlaps.
A bigram Dice check at 0.65 against earlier pins and within the shortlist
led to 18 further exclusions. The new pins were resolved against the
original ZIP and compared with the normalized and SQLite records.
Checks included source hashes, QA IDs, generation, attribution, content
flags, absence of links, archive member digests and database integrity.

## Reusing the exact index

The local union.py replayed the earlier research baselines and dialogue
additions into prior.bin. Each record is a 32-byte binary SHA-256 of the
exact Japanese UTF-8 text, in strictly increasing byte order. The helper
below checks the pinned baseline digest, record width, ordering and
incoming sentence tables. It streams the prior index in blocks and holds
the distinct incoming digests in memory. Use it for incremental releases.
It preserves historical texts even when a newer partition supersedes one.

With src and tools on PYTHONPATH, use a fresh output path for each merge.

```python
from pathlib import Path
from wiki_bucket_yield import extend_baseline

run = Path("data/research/questions-ja-20261212-pPZ5zU")
receipt = extend_baseline(
    run / "union.bin",
    "e54bbc4993f0b0e75cafa39477e1f28ca3466fff9c6a1bfc3cf1648948b5dc49",
    [Path("incoming.zip")],
    Path("next.bin"),
)
```

The first merge reported 210 Japanese texts, 67 shared and 143 new.
An independent ordered comparison verified the entire difference against
the exact hashes of the 143 questions. The private question preview passed
search, source, download, paging and filter checks at 375 and 1,024 pixels.

| Evidence | Value |
| --- | --- |
| Clean build revision | fb08328f924177682b07fa910f63e94954eb3f11 |
| Build ID | build_ef1a137a7e24e6cdce3027829825b675 |
| questions.zip SHA-256 | c131de8d2ec032240284c0a8155d5513dd024ffee8510b4ac3ff3c768f70d485 |
| questions.sqlite SHA-256 | c5c71241ceea653d398c161f3abec420dcc5325ee74ddda465122bc75150292f |
| prior.bin SHA-256 | e4a416061c3020caf25ca51cd7ff088b0f77fd2f41f51edfff2a71854b65a1b8 |
