# Japanese Wikipedia cache review, 12 December 2026

This continues the [ten-million review](wikipedia-ten-million.md). The unit
of growth is distinct canonical Japanese text in the local research union.
Count UTF-8 SHA-256 once across all archives. Retain individual occurrences
for attribution, flags and context. Screening never changes source text or
confers human approval.

## Snapshot coverage

The October 1 snapshot has ID
`568d86489a4548dd848d6e703bb14e3948d612d79e6b5bbaf65512a1c7f721c0`.
The remaining cache after earlier exclusions contained 1,006,741 pages.
The 997 wide-selection pages and five disjoint research selections of
319,377, 39,962, 119,897, 159,907 and 366,601 pages account for this whole
cache. A page can yield zero works. This is coverage of cached inputs and
does not establish complete coverage of every sentence in the dump.

| Cache pieces | Selected pages | Works | Occurrences | Distinct texts | Shared with prior union | Net new |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 36–47 | 119,897 | 109,706 | 1,210,936 | 1,167,970 | 25,885 | 1,142,085 |
| 48–63 | 159,907 | 145,373 | 1,602,203 | 1,533,741 | 34,153 | 1,499,588 |
| 64–100 | 366,601 | 332,820 | 3,533,114 | 3,338,998 | 63,430 | 3,275,568 |

Starting from 10,882,679 texts, the three successive unions reach 12,024,764,
13,524,352 and 16,799,920. The 317 pinned texts are already included.
Neither translations nor serving indexes were added.

## Quality checks

Use `tools/wiki_review.py --build` with the baseline list extended through
the preceding export. Each run drew 600 text priorities before excluding
flagged first occurrences. Alerts used up to 150 per reason with precedence
for the random sample. Use seeds `eleven`, `more`, `tail` and rule versions
3, 3, 4 respectively. The random and targeted arms yielded 1,800 and 3,285
texts. The model read the following subsets individually.

| Pieces | Random reading rule | Read | Alert length cap | Read |
| --- | --- | ---: | ---: | ---: |
| 36–47 | First 25 plus all up to 23 characters | 137 | 21 | 208 |
| 48–63 | First 25 plus all up to 20 characters | 86 | 18 | 161 |
| 64–100 | All up to 19 characters | 86 | 17 | 156 |

Lists, unexplained aliases, orphan delimiters and duplicated punctuation
were common. Some natural answers and hobby descriptions end with a
particle or こと。 An alert routes text to review. For example, 得意料理は肉じゃが。
was retained despite its final が. The new version 4 rules cover missing
formula references, additional cross-references, numbered entries and
leading arrows. Over all distinct texts within each of the first two
exports, 126 and 127 text types respectively gained a first alert. Other
texts moved between categories. The model checked the shortest 15 changes
per export separately.

The earlier morphological filters produced 122,724 ranked candidates.
The top two tiers were ordered by tier and SHA-256 of the UTF-8 prefix
`ten-ranked-v1` followed by the exact sentence. Screening covered the
first 682 and 123 further short examples from the first batch, 250 in
the second and 323 in the third. The third includes 75 short tier 3
examples from a diversified packet. An Astra reviewer read the first
682 blind texts. The final model screen checked the shortlist again.

For the lower tiers, `tools/wiki_diversity.py` takes the distinct ranked
JSONL queue format from `wiki_reading.py`. It prioritizes everyday vocabulary
and limits repeated article IDs and normalized sentence patterns. Masking
applies only to review keys. The optional profile cap also limits generic
topics such as 食性 and 運動量. Every original remains available for later review.

```sh
python tools/wiki_diversity.py low.zst --seed mix --size 500 --output mix
python tools/wiki_diversity.py low.zst --seed mix --size 500 --limit-profiles --output mix2
python tools/wiki_diversity.py lowtail.zst --seed tail-everyday --size 600 --limit-profiles --output mix3
python tools/wiki_overlap.py previous-text.json final-expected-text.json
```

The first two packets reuse 53,883 distinct tier 1 and 2 texts from pieces
36–63. With the same seed, profile limits introduced 44 different texts in
500 slots. The third packet draws from 63,115 later texts. The model read
231 examples in the first packet, all 44 additions and 189 short topic
matches in the third. Across the random, alert, upper-tier and lower-tier
screens, 2,676 unique texts were read. All retained examples were among
those texts. The length and topic filters make these selection rates
unsuitable for estimating general corpus quality.

| Review source | Individually screened | Retained after overlap check |
| --- | ---: | ---: |
| Random | 309 | 6 |
| Alerts | 525 | 6 |
| Tiers 3 and 4 | 1,378 | 227 |
| Tiers 1 and 2 | 464 | 78 |

## Selection and provenance

The [growth selection](../sources/wikipedia-everyday-growth-20261001.json)
and [tail selection](../sources/wikipedia-everyday-tail-20261001.json)
contain 172 and 145 examples. The tail file includes 43 examples recovered
from the earlier lower tiers. Together they cover 312 pages. For the
combined build, merge by page, require identical revision IDs and sort by
original ordinal. The preview includes the prior 2,103 examples.

`tools/wiki_overlap.py` reports the Sørensen–Dice coefficient of character
bigram sets after stripping Japanese commas and periods. Compare with the
earlier selection and within the new one. Four of 321 candidates had
scores at or above 0.55 and were removed after comparison. The final
317 had no matches at that threshold. This is a lexical check only.

Retain Japanese Wikipedia contributor credits, article revision and history
URLs, the CC BY-SA 4.0 license, content flags and context boundaries. All
examples retain the formal review state `unreviewed`. No factual validation
or human certification is implied.

## Verification receipts

The three bulk selections produced 14, 19 and 42 normalized archives.
Recounting exported Japanese text digests against each successive baseline
matched the canonical passes. Each package contains its page selection,
normalized archive index, yield receipt, link checks and attribution notice.
The combined selection rebuilt from the cached snapshot pages matched the
317 original occurrence IDs and texts, including one adjacent pair. All
317 passed the content flag check. SQLite integrity and foreign keys passed.
The combined preview has 2,420 texts from 2,161 articles.

| Contents | Build ID | Archive SHA-256 |
| --- | --- | --- |
| 36–47 | `build_ca3870885028f5f0c7303069b2b08bb2` | `47a2082ae4c4db9cc4c005aeb73f0f07d6071633be34b34d7a93d719ad7a58ca` |
| 48–63 | `build_1de6decc951a63c7d41de25290870f29` | `602fec1f0d2b5fa4667f1553abe2ed49ee2d0af3b8f8035ea4eacde2eec4608a` |
| 64–100 | `build_eb3e704db6064edbffa9386dcb918ee4` | `63efec858ddf547227151499de5ff0a574c452270ed7c57f78ddf4ccf7762252` |
| Combined pins | `build_6ef51212da84018dc05e910668f98ed7` | `4897e43c738b2fe5d74f08bbfbbb1640016f6f4c37f97244f0a8ab0bcc8687df` |

The corresponding SQLite SHA-256 is
`552d6b24a8a744c3bcd525c1f2b27468f045eb6a5b7d81b11e39109426d98a0a`.
The local run directories under `data/research` are
`wiki-eleven-20261212-SSxSV1`, `wiki-more-20261212-xECkEe` and
`wiki-tail-20261212-PtvxA2`. Run the diversity and overlap examples in
the last directory with the repository tools on the path and fresh output
names. The lower-tier queue files are internal review inputs. Resolve the
final batch's occurrence IDs against its verified catalog for provenance.
