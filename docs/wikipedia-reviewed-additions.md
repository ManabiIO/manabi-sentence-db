# Additional Japanese Wikipedia research selections

The research index contains **20,499,078** distinct Japanese text hashes.
The five replacements add 3,511 distinct texts at 3,576 source positions.
A streaming comparison checked each additional digest and the complete
prior sequence. The 181,997 distinct texts from the previous selections,
all their occurrences and all existing adjacent links survive. New links
join only immediately adjacent source ordinals on the same work and revision.

## Scope of review

The starting pool comprised 566,186 adapter occurrences from the four
[footnote cohorts](wikipedia-footnotes.md) and the
[omitted October pages](wikipedia-omitted-pages.md). A first screen
considered sentences where removing a short parenthesis or introductory
phrase for analysis yielded a well-formed clause. Prior digest subtraction
left 33,174 candidates. A seeded random draw and a disjoint draw from
higher-risk rows each had 300 texts. Review withheld 26 and 40 respectively.
Problems included missing particles, mistaken year pairs and references to
absent lists. This wider pool remains outside the replacements.

A second screen limited parentheses to modern era pairs and short glosses,
required a noun followed by a topic or subject particle near the beginning,
and required previously pinned adjacent context for conjunctions. Models
read all 3,798 shortlisted texts, starting with 300 random and 300 disjoint
risk-ranked examples from wiki_recovery_screen.samples using seed
`footnote-manual-v2`. The two draws had 14 and 20 holds. Across the whole
shortlist the review withheld 287 texts, including uncertain claims and
dates. These are conservative research selections. No external fact check
or serving approval is implied. All retained texts preserve their original
wording and remain unreviewed in the normalized data.

## Replay

Use corpus extractor `282d01d997d9b5b7dff304d84798e60a40ce1bf0` with
the supplementary tools on the Python path, Fugashi 1.5.2 and unidic-lite
1.0.8. Reuse the original five adapter streams with footnotes enabled and
the exact schema 3 selections from the linked cohorts. Verify the source
manifest and call validate_selection on the previous and replacement pins.
For each stream call wiki_reviewed_additions.reviewed_pins with the
documents, prior pins, a set of the 3,511 SHA-256 keys in
[the frozen selection](../tools/wiki-additions.json) and a Fugashi tagger.
Check the union of newly pinned hashes against the entire selection.
Year checks cover adjacent modern era pairs. Day checks start with the
Gregorian calendar in 1873. A partial date spanning a transition may match
either era. No inferred calendar conversion changes the text.

Under the shared producer lease build each pinned selection separately,
verify-build and compile its normalized ZIP. Replace the earlier selections
as units. Keep October cohorts separate even though their snapshot is shared.
The five ZIPs total 60,055,580 bytes with 53,283 works, 187,236 occurrences,
28,887 adjacent links and 105,066 gaps. Validation compared prior work records,
occurrence identities, surviving links, attribution, revision URLs, licenses,
text hashes, every SQLite row against the ZIP, integrity and foreign keys.

| Cohort | New occurrences | ZIP SHA-256 |
| --- | ---: | --- |
| first | 676 | 7c76677ea39cf3357a52e1f4175545a65ac5b89660f88f7ab742e608a58d5faf |
| middle | 373 | c07f8917655a209fa9d382dbc90215e54a53a71744c0b1bb22de742ca5a8e1e7 |
| last | 283 | 7599a9dba7887fb2ef347bd0f5a0f86f81291215a1c01c6d4c525a2dfcc506e1 |
| oct | 1453 | fc5dc5ba00b87dd717efeadfb96243f602b9b1619d2aa57f83bf511da207fa41 |
| gap | 791 | 4211a95c3ff10b5b415d80175d084c5d1c30c85bfc8b47734476c16af9d4bb75 |

Use wiki_bucket_yield.extend_baseline with the five new ZIPs and prior
SHA-256 `0283c8b1e0b2da47ca3700f90433b4675b44222d36e9f2451e407abcc783d093`.
The merged stream has SHA-256
`6084edb5169aa137c5e497474d2dd022db39ce9eb32896737cbf21a342a9ea78`.
The 185,508 distinct hashes across the replacements include overlap
between cohorts. Never sum per-file distinct counts as a union.

## Staged second review

A second pass verified **6,628 additional distinct Japanese texts** at 6,704
positions against the 20,499,078-text baseline above. This is a selection
for a future normalized build. It does not change the archive counts above.

After removing the previous shortlist, earlier review holds and existing
hashes, model reviewers read all 7,286 candidates. The first 360 were a
seeded random sample and the next 360 were a disjoint risk-ranked sample.
Review withheld 29 and 23 respectively. Combining overlapping reviews and
additional checks withheld 658 unique texts in all. Reasons included
missing referents, malformed particles, repeated predicates, uncertain
claims and sensitive technical material. Some cautions were independent
of the risk score. This score alone cannot decide acceptance.

The selection contains 3,318 glosses, 1,221 modern year pairs, 877 historical
year pairs, 909 sentences with a conjunction and 303 general introductions.
For 天正 through 慶応 the screen checks nominal year arithmetic only.
The diagnostic form can omit an introduction or a parenthetical phrase.
Pins always refer to the complete original text. A dependent lead requires
a previously pinned adjacent occurrence in the same revision. Newly
selected sentences cannot supply that context to each other.

The [review inventory](../tools/wiki-gloss-review.json) binds both decisions
and the exact old and new selections by SHA-256. Use the extractor and
dependencies from the previous replay. For each of first, middle, last,
oct and gap call wiki_gloss_review.replay with the cohort name, original
adapter stream, preceding replacement pins, matching source manifest and
tagger. Both October selections use the same snapshot but different prior
pins. The five replays must preserve all 187,236 prior positions, produce
193,940 positions in total and add exactly the approved digest set. Check
the new digests against the frozen baseline before rebuilding. For the
review order, collect original strings matching either inventory list and
pass them to wiki_gloss_review.review_order. The seed is
`gloss-expansion-v1`. The two draws precede the hash-ordered remainder.
