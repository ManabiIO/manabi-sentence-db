# Japanese Wikipedia pages outside the earlier recovery caches

This offline supplement adds 34,601 distinct Japanese texts across 34,686
occurrences in 9,442 works. All have unreviewed status. They bring the
historical [research union](release-coverage.md) to 20,495,567 distinct
texts. Historical coverage includes previously held material and does
not determine learner suitability or serving admission.

## Replay the October supplement

Use corpus revision c11552e for the extraction and build, with the new
offline tools on the import path. Use the shared producer lease and fresh
outputs. The raw dump, previous digest index and generated archives are
local inputs or results, outside Git.

1. Verify Japanese Wikipedia snapshot
   `568d86489a4548dd848d6e703bb14e3948d612d79e6b5bbaf65512a1c7f721c0`.
   Take the 298,173 pages in the October cohort exclusion selection with
   SHA-256 `05c589f2d189c7729646c5d5cabbfd0db90a62b7b0754d5259f6a9a622b7725f`.
   Skip the same December selections as in the [first pass](wikipedia-footnotes.md)
   and all IDs from 5,071,157 on (63,390 pages total). Omit 15 more
   pages exceeding 180,000 code points. Of the 234,768 left, 21,195
   matched wikipedia_footnotes.POSSIBLE. Use wikimedia.iter_documents
   with footnotes=True in dump order. The cache checks covered page and
   adapter chunk digests, processor identity, titles, revisions, timestamps
   and license. The adapter returned 99,471 occurrences.
2. Call wiki_recovery_batch.screen with the adapter stream, Fugashi 1.5.2
   and unidic-lite 1.0.8, an open binary digest stream from offset zero,
   expected SHA-256 `2e24a594719fb7dcfdc36d37360229a5dcf0eb778d491b86fe28f28dd43e4e48`,
   and prior_holds(). The combined research and release screens yielded
   35,365 occurrences and 35,180 texts before subtracting 473 known texts.
3. Call packets(pool, 360, b"gap-footnote-20261212"). Model reviewers
   read 360 random texts, the 360 highest-risk remaining texts and 844
   other reading candidates from tiers 2 through 4. The review held 21,
   23 and 35 respectively. A separate scan for repeated phrases, missing
   lists or formulas, particle errors and possible residential addresses
   led to 27 additional holds. Some are uncertain or factual concerns.
   Keep source wording intact. Neither targeted draw estimates the
   population defect rate. No general-purpose privacy check is implied.
4. Use finalize with the same adapter stream replayed from the start,
   the snapshot ID, pool and parsed tools/wiki-omitted-holds.json.
   Validate the schema 3 pins and rebuild following the first pass.
   Verify-build, normalized member digests, SQLite integrity and foreign
   keys, rights, all sentence hashes, ordinals and both context directions
   passed. There are 6,021 adjacent links and 19,223 gaps. The normalized
   ZIP has 10,913,942 bytes. Extend the baseline with this ZIP alone using
   wiki_bucket_yield.extend_baseline. A separate streaming merge with the
   compiled SQLite texts agreed byte for byte, with no prior overlap.

| Evidence | ID or SHA-256 |
| --- | --- |
| Research build | build_f40a7396aa2e3139743cdb36ba695d74 |
| Canonical research pins | 61abaa00b9180d47af42fb27a6504e241b733d0132605204637eb2f48d04f8a5 |
| Research ZIP | 15f668cba2be911c04d657dd3693a6547b2d791bca8ae85b41202e0e21877069 |
| Updated union | 0283c8b1e0b2da47ca3700f90433b4675b44222d36e9f2451e407abcc783d093 |
| Reading build | build_6db711e62eefae415769afc99ce4be3b |
| Reading ZIP | 0811485fe555fb2325e3c2d8c24991080b040940e674d8d84bb9559a3a5e5e31 |

## Reading subset and ordinary prose control

The 80 pins in sources/wikipedia-everyday-omitted-20261001.json select
one occurrence per text from 71 pages. Re-parsing these pages verified
the pinned revisions and every text. The reviewers checked article
context and the final shortlist had no character bigram Dice matches at
0.55 within the selection or against 3,643 earlier reading examples.
The combined 3,723 examples remain unreviewed and claims have not been
independently verified. Preserve Japanese Wikipedia contributor credit,
revision and history links, transformations and CC BY-SA 4.0 terms.

An ordinary extraction control on 3,681 pages yielded 44,718 distinct
texts. Five were new and two survived screening. Neither was added.
