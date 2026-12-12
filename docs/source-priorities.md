# Source priorities and admission policy — 2026-11-06

Current completion and exact resume evidence live in [corpus-progress.md](corpus-progress.md).
Good, properly licensed sentences should be added; file-size targets are movable.
Measure growth and temporary storage, compress/reuse data and retire superseded
outputs instead of excluding worthwhile material merely to hit a fixed size.
The dated investigations below preserve their original findings; they are not
instructions to repeat completed acquisitions or qualification.

Accept licenses allowing commercial redistribution **and modification**. Exclude
all NC and ND variants, machine-generated Japanese, historical Japanese, and
unlicensed third-party quotations. A dataset repository's license is not evidence
that independently copyrighted contents can be redistributed. Unknown authorship
and language origin must remain unknown; translations do not become Japanese originals.

## Enabled adapters

Wikipedia, Kyoto Wikipedia pairs, Wikivoyage, Wikibooks, archived Japanese
Wikinews, Tatoeba, RealPersonaChat, MRMP multi-party chat, JMultiWOZ, STAIR Captions, YJ Captions, JEC Basic
Sentence Data, NICT ALT parallel news text, ASDC main accommodation dialogues, TALPCo teaching examples,
JMRD review-grounded authored dialogue, MASSIVE human-localized Japanese requests,
two opt-in Global Voices translated-news works (`globalvoices-65906-ja` and
`globalvoices-65886-ja`; the latter is not yet in the active consumer),
the license-separated Storybooks Japan Japanese narrative subsets,
and individually curated SCP-JP Tales
『適性』『カモと商人』『証明写真』『定点観測』『髭を剃ったあとは気分がいい。』.
Wikimedia and Tatoeba provenance does not establish blanket human authorship or
original Japanese. Their releases preserve that uncertainty. Machine generation
metadata explicitly excludes an item from the Japanese corpus. Heuristic era and
content checks remain incomplete, and all imported occurrences remain unreviewed.

RealPersonaChat is pinned to commit `28d0b6b3865b29cabc26c230a2db37cdf315e937`.
Its [publisher README](https://github.com/nu-dialogue/real-persona-chat#ライセンス)
confirms CC BY-SA 4.0, 408,619 human utterances, privacy filtering, and the separate
location of model experiments. The adapter reads only `real_persona_chat/dialogues`.
It excludes profiles, evaluations, model-generated dialogues and masked utterances.
There are two duplicate internal dialogue IDs; filename identity preserves all works
without fabricating provenance links. The adapter has a regression for this upstream defect.

## Enabled parallel data

The [NICT Kyoto Wikipedia corpus](https://alaginrc.nict.go.jp/WikiCorpus/index_E.html)
is now enabled as `wikipedia-kyoto-ja`. The pinned v2.01 archive provides
Japanese Wikipedia sentences with NICT English translations; only the final
checked translation is imported. This adds explicit Japanese-English alignment
and translation attribution, but overlaps the Japanese Wikipedia corpus.
Article history, translator IDs, and the publisher's CC BY-SA 3.0 notice are
preserved. Source-flagged errors, classical or incomplete examples, quotes,
and reference sections are excluded. Counts should distinguish admitted
pairs from source rows and from text overlap with Wikipedia.

### Wikimedia Content Translation

The [published translation API](https://www.mediawiki.org/wiki/Content_translation/Published_translations)
has Japanese→English and English→Japanese records. Test a bounded sample of
revision-linked blocks before estimating yield or enabling an adapter.
The probe for translation `2201457` bound Taiki Station to Japanese revision
[`95548036`](https://ja.wikipedia.org/w/index.php?oldid=95548036) and English
revision [`1168801198`](https://en.wikipedia.org/w/index.php?oldid=1168801198).
Block `95548036_3_13` provided a complete sentence on each side. Other blocks
showed mismatched segment boundaries, so require a complete, equivalent sentence
on each side and check both against the cited published revisions. Retain titles,
history links, translation/block IDs and any additional attribution notices.

Wikimedia counts any edit toward the section's `human` statistic. A populated
block with `mt: null` and a source-start marker supports “no Wikimedia machine
translation recorded.” Keep the method unknown unless the source documents it.
For a block with machine output, compare the exact aligned prose and require a
substantive language edit before recording human editing. Native-speaker review
requires separate evidence for the admitted sentence or its documented workflow.
The Taiki Station probe adds no corpus records or review claims.

A second metadata pilot used 40-record pages at offsets 500 and 1500 for
Japanese→English and at offset 13500 for English→Japanese. In the former,
48 of 80 records had revision IDs and article-like source and target URLs;
seven reported zero Wikimedia MT. In the latter, 35 of 40 had article-like
URLs and revision IDs, and 28 of those reported at least 80% MT. The URL test
excluded recognizable draft, user and discussion namespaces as a prefilter;
verify the namespace of each cited revision before admission. These slices
are diagnostics and provide no corpus-wide yield estimate.

Two additional Japanese→English records had source-start markup and empty MT
fields: `.yokohama` (`3103829`) and Tourism EXPO Japan (`3123568`). Their paired
prose included an elliptical Japanese predicate, English-only additions and
an empty target paragraph. Those examples demonstrate why article-level MT
statistics and shared block IDs are insufficient evidence of usable sentence
pairs. Keep this source in pilot status until revision-verified alignment and
learner usefulness are measured on a larger sample.

### AMI Meeting Parallel Corpus

The [University of Tokyo release](https://github.com/tsuruoka-lab/AMI-Meeting-Parallel-Corpus/tree/3f72877bf50b8ca83df79eb8d729e2dd5d79bea5)
provides 24,000 professionally translated Japanese–English pairs from 40 meetings.
Its pinned `LICENSE.md` and README legalcode link specify CC BY 4.0. The README
also uses the word “ShareAlike” in its link label. The [English AMI source](https://groups.inf.ed.ac.uk/ami/corpus/)
licenses its transcripts under CC BY 4.0, and the [construction paper](https://aclanthology.org/2020.wmt-1.74/)
documents the English-to-Japanese translation direction.

Only [individually selected turns](corpus-expansion.md) are enabled. A conservative text screen flagged 6,361 pairs,
but assistant review found only five suitable bilingual examples in a deterministic
36-pair sample. Recognition errors, detached utterances and misleading translations
survived the screen. The allowlist now binds 283 pairs to all five pinned
release files. Reuse the original cache at
`data/research/ami-meeting-parallel-20261124/source/` when available.
Keep both languages, both credits, meeting and turn IDs, and the Japanese
translated-origin label when extending the selection.

## Next structured datasets

| Candidate | Publisher evidence / license | Admission notes |
|---|---|---|
| STAIR Captions (enabled) | [Publisher](https://github.com/STAIR-Lab-CIT/STAIR-captions), CC BY 4.0 | README rechecked; Japanese image captions. Images require separate rights. |
| Japanese Visual Genome VQA | [Publisher](https://github.com/yahoojapan/ja-vg-vqa), reported CC BY 4.0 | Verify downloadable text license; many answers are fragments. |
| YJ Captions (adapter enabled) | [Pinned publisher](https://github.com/yahoojapan/YJCaptions/blob/2f2d6de87ce90b7ff1fd318efef17b1ce0e127db/README.md), verified CC BY 4.0 | Human original Japanese caption text only; complete-caption gate and separate works; no English alignment inferred from image IDs. Full admission, overlap and serving growth remain to be measured. |
| Yahoo VFD (enabled) | [Pinned publisher](https://github.com/yahoojapan/VFD-Dataset/tree/5cb774f44d8fa64e288cbb9b8e96c7aa5959ad62), CC BY 4.0 | [Version 2](corpus-expansion.md) adds unpunctuated polite speech. The [November 4 consumer checkpoint](corpus-progress.md#latest-consumer-checkpoint-2491076-texts-active-locally) covers the older punctuated selection with 218,927 eligible texts. |
| JMRD (enabled and source supplement published) | [Pinned publisher](https://github.com/ku-nlp/JMRD/tree/a20b0a89b4cf6ce1db320039f6e27df10604bf4c), CC BY-SA 4.0 | Review-grounded authored dialogue only; excludes external plots/biographies, copied prose and questionnaires. Five exact problematic utterances are withheld whole. See [current admission evidence](sources.md#high-priority-additions). |
| MASSIVE Japanese (enabled and source supplement published) | [Publisher](https://github.com/alexa/massive), CC BY 4.0 with SLURP credit | Independent publisher judgments gate human-localized Japanese requests. No English prompts are exported as translations; entities can differ. See [source policy](sources.md#massive-japanese-practical-requests). |
| JMultiWOZ (enabled) | [Publisher](https://github.com/nu-dialogue/jmultiwoz), verified CC BY-SA 4.0 | Human role-play, preserve speaker/turn context without profiles. |
| Multi-Party Chat / MRMP (enabled) | [Pinned publisher](https://github.com/nu-dialogue/multi-relational-multi-party-chat-corpus/tree/e6e39cb896df88781c7a2e0451226a527c5f1e2e), verified CC BY-SA 4.0 | Human conversation; only dialogue turns, exact README/LICENSE pins, no profiles/evaluations. |
| ASDC main (enabled) | [Pinned publisher](https://github.com/megagonlabs/asdc/tree/f37d6575c73602adcb8ae3687520726793baa672), verified corpus CC BY 4.0 | 210 main human role-play dialogues; no SCUD descriptions, supplemental or vanilla material. |
| JGLUE JCommonsenseQA v1.3 (selected training questions enabled) | [Publisher](https://github.com/yahoojapan/JGLUE/tree/6f071c09316baae89c3d083a90985b4b1cb9968c), CC BY-SA 4.0 | [358 selected original Japanese questions](corpus-expansion.md). Other components require their own rights and quality checks. |
| JaQuAD | [Publisher](https://github.com/SkelterLabsInc/JaQuAD), reported CC BY-SA 3.0 | Questions versus reused Wikipedia passages. |

Except the rows explicitly marked enabled, these remain candidates. Dated
publisher-notice checks do not qualify a particular release, its underlying
third-party text or its sentence quality. Other undated rows retain the supplied
shortlist's unverified claims. Do not enable downloads until the specific release
and underlying content rights are reviewed.

### High-volume public-text pilots for the 6–9M scale path

These are candidate pilots only; none has a measured corpus yield or admission
receipt. Compare exact texts against the accepted consumer and preserve source,
edition, rights, attribution and context before native qualification.

| Candidate | Reusable evidence / rights gate | Pilot boundary |
|---|---|---|
| [Agency for Cultural Affairs annual white papers and reports](https://www.bunka.go.jp/tokei_hakusho_shuppan/hakusho_nenjihokokusho/) | The [MEXT website terms](https://www.mext.go.jp/b_menu/1351168.htm) include `bunka.go.jp` and follow PDL 1.0, but exclude third-party content and link to specific exceptions. Check each PDF edition, tables, cited extracts, charts and photographs; retain only text with a supported commercial redistribution/adaptation right. | Start with one pinned edition and a text-only, attributed page sample. No sentence/yield estimate until that sample is extracted and screened. |
| [Japan Search](https://jpsearch.go.jp/) | Use the [metadata-use policy](https://jpsearch.go.jp/policy/available-rights-statements), [site policy](https://jpsearch.go.jp/policy) and [API fields](https://jpsearch.go.jp/static/developer/webapi/ch3_search_api.html). Rights are distinct for metadata, thumbnails and digital content; retain the provider's record-level terms and admit metadata only when that field is explicitly CC0 or CC BY. CC0 metadata does not grant rights to the described source text. | Freeze a provider- and field-specific sample, follow source links, and verify text rights/provenance separately. No yield inferred from search-result or item counts. |
| [WikiMatrix via OPUS](https://opus.nlpl.eu/datasets/WikiMatrix) | Published alignment is automatically mined from Wikipedia; machine alignment is not human translation review. Recheck per-side source, page/revision attribution, license and translation method before treating either side as an authored example or linked translation. | Diagnostic only until each side's provenance and alignment are checked; do not count aligned pairs as novel or human-reviewed Japanese sentences. |

`JParaCrawl` remains research-only under its standard download terms; without a
separate permission expressly covering this project's commercial redistribution,
exclude it. Its size and automatic alignment provide no exception. See the
[existing source decision](sources.md#deferred-or-excluded-sources).

### JMRD and VFD primary-evidence follow-up — 2026-11-02

JMRD's current README lists 4,575 training, 200 validation and 300 test dialogues;
these are published split counts, not measured usable/novel sentences. The
[construction paper](https://aclanthology.org/2022.dialdoc-1.9.pdf), sections
3.1–3.2, distinguishes crowdwritten reviews from Wikipedia-derived plots and
person descriptions. Its reviews are **not described as scraped Yahoo reviews**;
Yahoo Movies supplies genre classifications. Recommenders see the knowledge and
are instructed to use it; seekers do not have that interface. A future adapter
must separate utterances from `knowledge`, `checked_knowledge` and questionnaires,
preserve turn gaps, and review copied knowledge/attribution rather than assuming
that excluding the knowledge fields resolves every reused passage. No JMRD
archive, native analysis or serving import was produced in this follow-up.

VFD's [publisher format](https://github.com/yahoojapan/VFD-Dataset#annotation-format)
and [paper](https://aclanthology.org/2020.emnlp-main.267/) distinguish utterances,
verbal replies and non-verbal responses grounded in images and gaze. Non-verbal
action descriptions are not interchangeable with spoken examples. Keep image
rights separate and require a text-only usefulness sample before investing in an
adapter; an open license alone does not establish independent sentence quality.
This November 2 check did not download or admit VFD. The November 4 follow-up
below supersedes its acquisition status.

### VFD text-only follow-up — 2026-11-04

**Historical acquisition/review checkpoint.** Full refinement, public source
publication, native admission and local activation subsequently completed. The
[current progress index](corpus-progress.md) supersedes the pending status in
this dated entry. Retain its rights and image-context limitations.

The pinned publisher commit is `5cb774f44d8fa64e288cbb9b8e96c7aa5959ad62`.
Its **6,576,449-byte ZIP** contains README, preparation code and a
**34,569,789-byte TSV**, with no images. SHA-256:
`d8f90ac159383813da5a79ead1883548356cc97f33fef0cd11a2cc0e737b17d3`.
The TSV's Git blob matches publisher metadata. It has **314,895 rows**; 6,102
verbal responses are empty/dummy. These are raw rows, not admitted sentences or
novel text. The actual header is `gf_id`, despite `gfid` in the README.

The [construction paper §3.2](https://aclanthology.org/2020.emnlp-main.267.pdf)
establishes that crowdworkers authored Japanese utterances and verbal responses.
An assistant-only development review read both spoken fields in all 96
deterministically sampled rows. Everyday requests, sports, travel and household
language are promising; terse replies, missing punctuation and image references
are common. This is not a population quality estimate or native review.

The `yahoo-vfd-ja` adapter selects only terminally punctuated spoken units and
then uses the shared text/content gates. It preserves the exact two-turn pair,
omitted-turn gaps, original text and row citations; separate candidate responses
are never joined across TSV rows. Non-verbal actions, image paths, images and
publisher code are excluded. `context:image-not-included` remains explicit.
Punctuation is only a conservative admission proxy. **Full source build, fresh
retained-output review, exact novelty and serving-size qualification are pending;
no public source archive or search activation is claimed.** Reuse the pinned
compressed acquisition rather than downloading again.

## Fiction and longer writing

Five original SCP-JP Tales are admitted with per-work credit, CC BY-SA 3.0, and
revision/body-hash pins; see the [individual review notes](sources.md#three-additional-curated-contemporary-tales).
Further original SCP-JP Tales and Backrooms JP require per-work exception checks,
separating translated international fiction from original Japanese. Preserve mixed
BY-SA versions. Hoshizora's API license filters can identify individual BY/BY-SA/PD
works but it is a small supplement. Rosebleu's exact publisher release is now
identified below; it remains disabled pending format, notice and content gates.

### Rosebleu publisher evidence — 2026-11-04

The shortlist's “Roseblue” link resolves to
[`open_contents_datasets/Rosebleu`](https://gitlab.com/open_contents_datasets/Rosebleu),
commit `b8a169893c87611c7c1c76d78acd1cbe3273a146`. The pinned
[README](https://gitlab.com/open_contents_datasets/Rosebleu/-/blob/b8a169893c87611c7c1c76d78acd1cbe3273a146/README.md)
identifies the former brand representative as the supplier and ten titles whose
rights had not been transferred. It records redistribution permission without
commercial/noncommercial restrictions and applies Apache 2.0; it also expressly
permits uses compliant with that license beyond model fine-tuning. The pinned
[LICENSE](https://gitlab.com/open_contents_datasets/Rosebleu/-/blob/b8a169893c87611c7c1c76d78acd1cbe3273a146/LICENSE)
retains `Copyright (c)Rosebleu` and an Apache 2.0 notice. README bytes/SHA-256:
3,457 / `ce2f0360de003bd1baa0ba36a074ceae37b4b9567d260c7c78dd7dc908128739`;
LICENSE: 546 / `c8b5278bf3346156a20333e20a165f219022f76e9fa0e95f60a06c7b6a0c95c1`.

This is a plausible substantial modern narrative/dialogue supplement, not an
enabled source or an admitted sentence count. Before acquisition/admission:

- Review Apache license/notice retention at the public and private interchange
  boundaries; both currently allow only reviewed CC-family text licenses.
- Complete the chapter inventory using the pinned commit. A bounded first-title
  metadata page contains 100 entries with a second page outstanding; it is not a
  full inventory. JSONL and TSV duplicate the same material; import one form.
- The README identifies adult-scene filename groups, but the converted filename
  conventions need a complete audit. Withhold whole identified adult scenes,
  unknown groups and graphic passages; filenames alone do not certify safety.
- Preserve each chapter's ordered utterances, omission gaps and speaker evidence;
  review variable/control markup, quotations and sentence quality. Do not infer
  publication dates, original-language status or native review from folder names.

Only the small pinned README, LICENSE and one metadata page were acquired during
this check. No scenario text, archive, adapter, native analysis or serving import
was produced. Preserve/reuse that evidence rather than repeating the source search.

### Rosebleu complete inventory and bounded text pilot — 2026-11-06

The earlier cache could not be located. Fresh pinned README/LICENSE responses
reproduce both November 4 SHA-256 values exactly; this is separate acquisition,
not recovery of the old files. The complete recursive publisher tree is now
verified across **37 pages / 3,622 entries**: ten title directories, **1,805 JSONL
chapter occurrences**, exactly paired TSV files, README and LICENSE. There are
**1,706 distinct JSONL Git blobs**; 99 identical-blob groups recur across paths.
These are file counts, not sentence counts or usable yield. Metadata responses
occupied **577,300 bytes**. No additional notice files appear in that pinned tree.

After removing `_converted.jsonl`, **72** chapter stems end in `h` or `H`.
Uppercase and `ah/bh/ch/dh` variants occur, so checking literal `h.txt` or lowercase
alone misses marked scenes. The `HO_` family remains ambiguous. Neither the
absence of a marker nor a seemingly early chapter number establishes suitability.

A separate bounded pilot fetched three exact Git blobs, verified Git and SHA-256
identities, and retained only Zstandard-compressed scenario bytes (**13,540 bytes;
42,982 bytes before compression**). The primary assistant read every one of the
**276 rows** in these deliberately selected, unmarked files:

- `01_StellarTheater/01_Z00_converted.jsonl`: 107 rows; sexualized youth/sibling
  references and a visible wording defect occur amid otherwise usable dialogue.
- `03_Tiny Dungeon BaW/010101_converted.jsonl`: 24 rows; includes a voyeuristic
  undressing incident despite having no adult-scene filename marker.
- `07_Endless Dungeon/010100_converted.jsonl`: 145 rows; sexual innuendo, intense
  fantasy violence, fragments and self-contained prose are interspersed.

The existing basic text gate accepts **270/276 rows**, and the sexual-content
lexicon flags **none**. Those are gate measurements, not quality endorsements or
population estimates. There is no human/native-speaker review. No chapter is
approved for whole-chapter ingestion, and no sentence has been admitted. A
future clean subset needs explicit reviewed chapter/utterance selection and
context gaps; do not silently repair wording or join disconnected fragments.
Do not bulk-download the dataset based only on the unmarked file count.

Apache support also remains pending. Its
[redistribution terms](https://www.apache.org/licenses/LICENSE-2.0) require a copy
of the license, change notices, and applicable original notices. The current
public and private allowlists reject Apache. The interchange already retains
`license.notice` and work attribution, but the public build requires identical
license objects for a given license ID. A viable implementation should retain a
canonical full Apache license once in the license inventory and preserve
publisher-specific copyright/notice text with work attribution, proving retention
through normalized export, SQLite import and the attribution display. Adding
only an allowlist entry or URL is insufficient. Do this alongside a qualified
clean subset, rather than widening admission for an unreviewed bulk source.

Wikibooks, government public-information pages, Japanese Stack Overflow, and Fandom
are additional candidates, with per-site/per-post license dates and third-party
exclusions. KAKEN and J-ResearchCorpus need original document rights checks; a mirror
label does not resolve older report exceptions. J-STAGE requires per-article screening.

## Translations and holds

StoryWeaver story text (reported BY 4.0) is separate from NC-ND readalong/video editions.
Global Voices and MDN Japanese should be classified by original versus translated
work. Common Voice is on hold pending redistribution-policy review. Open2ch remains on hold
because poster rights are unresolved. Aozora is deferred for the contemporary cut.

MultiLS-Japanese is also deferred from corpus expansion. Its
[primary dataset card](https://huggingface.co/datasets/naist-nlp/multils-japanese)
labels CC BY-SA 4.0 but gates files behind account-information sharing and says
the annotation is intentionally kept off the open web to avoid benchmark
contamination. The [publisher repository](https://github.com/naist-nlp/multils-japanese)
confirms that distribution choice. No gate was accepted or dataset downloaded.
It is a small evaluation resource rather than a high-yield expansion source.

The [news-chat corpus](https://github.com/fukanarita/newschat-with-impression)
has an MIT repository notice and crowd dialogue, but its own example explicitly
incorporates tweets and verbatim third-party newspaper quotations. Do not admit
all utterances under the repository license; first isolate authored turns and
preserve gaps, as with the reviewed JMRD policy. No acquisition or adapter is
enabled by this inspection.

Exclude Livedoor (ND), KokoroChat/Japanese Daily Dialogue/NUCC (NC/ND), restricted
BCCWJ material, MARC-ja without current source rights, Common Crawl-derived text
without underlying permissions, synthetic corpora, and copyrighted scripts copied
into otherwise open wikis. Do not report raw published unit counts as distinct,
usable sentences; report admitted occurrences, unique texts, origin, and exclusions.



### October 23 implementation update

JMultiWOZ and STAIR v1.2 now have bounded, commit/hash-pinned adapters and offline
regressions; Wikibooks uses the existing conservative Wikimedia prose adapter.
See the [exact admitted subsets and primary evidence](sources.md#additional-enabled-sources-2026-10-23).
Source counts are separate from admitted fragments, deduplicated texts, vocabulary
coverage, and independence from visual/dialogue context. Beyond the one reviewed
Tale, narrative candidates remain subject to per-work rights and original-language checks; no Narou or
unverified fiction has been imported merely to increase sentence totals.


### Caption expansion follow-up

YJ Captions is pinned to publisher commit `2f2d6de87ce90b7ff1fd318efef17b1ce0e127db`.
Its [paper](https://aclanthology.org/P16-1168.pdf), sections 3–3.1, describes
human Japanese descriptions and a subsequent cleaning task. Its published
131,740-caption count is not an admitted or novel-sentence count. The adapter
checks the archive checksum, accepts only `yjcaptions26k_clean.json`, streams
annotations, rejects incomplete captions, and never follows image URLs. Each
caption is a separate work so other descriptions of the same picture cannot
be mistaken for preceding/following context. English COCO captions are independent
descriptions, not sentence translations. Preserve image-dependency flags and
apply the serving predicate filter before activation. Measure deduplicated overlap
with STAIR and existing text, actual result quality, and compressed/index growth
before selecting how much to publish.

SNOW T15/T23 remain candidates. Archived publisher pages and download handlers
now establish the exact live January 7, 2020 corrected XLSX URLs; see the
[acquisition and rights-chain review](sources.md#snow-simplified-japanese-acquisition-recheck-2026-10-31).
The publisher grants CC BY 4.0 and describes manual Japanese simplification, but
inherited Tanaka/Tatoeba attribution and third-party origins require separate
handling. A bounded T23 prefix also contains malformed or meaning-changing
rewrites. Keep admission on hold pending source-specific provenance, quality and
exact-overlap review. Do not label inherited English as human-translated merely
because the Japanese was simplified by people.


### Parallel-text quality diagnostics

ALT's method-unknown Japanese/English pairs can contain source numeric or wording
errors. Parallel provenance and open licensing do not certify translation accuracy.
`audit-parallel-numbers` now prepares a text-free count report and an optional
bounded compressed review packet from existing builds. Numeric differences are
review signals only; magnitude/date/identifier notation is skipped conservatively.
The diagnostic rejects or corrects no pair automatically. A separate assistant
review now withholds eight exact ALT pairs with conflicting quantities/years or
unrelated content. Their paired-text hashes and article URLs are pinned in
`alt_reviewed_exclusions.json`; changed text fails closed for fresh review.
Publisher ordinals retain gaps, and no side is rewritten or certified correct.
This does not turn the remaining pairs into reviewed translations. See the
operations guide.


### Storybooks Japan narrative supplement

The two pinned sources admit only 29 explicitly CC BY 3.0/4.0 works from a
40-story Japanese catalog; eleven NC works, illustrations and audio are excluded.
Per-work translator/original-work credits, primary page units and omission gaps
survive. Japanese translation origin is explicit, while method/native review
remain unknown. See the [source decision](sources.md#storybooks-japan-narrative--2026-11-03).
These smaller narrative additions complement the large Wikipedia expansion;
they are not a ceiling on later corpus growth or already active serving content.

### ISA Plain Japanese Living and Working Guidebook v8 pilot — 2026-11-24

The [publisher's guidebook listing](https://www.moj.go.jp/isa/guidebook_all.html)
identifies separate Japanese, easy-Japanese and English editions. The
[portal announcements](https://www.moj.go.jp/isa/support/portal/index.html)
date the multilingual seventh-edition release to December 8, 2025, and the
Japanese and easy-Japanese eighth-edition release to February 26, 2026. The
publisher's [English PDF](https://www.moj.go.jp/isa/content/001450885.pdf)
identifies itself as the seventh edition. The
specified [easy-Japanese PDF](https://www.moj.go.jp/isa/content/001423934.pdf)
was identified by a web-indexed PDF rendering as *生活・仕事ガイドブック*,
第8版, supervised by the Immigration Services Agency, dated February 2026, and
covering information through August 1, 2025. This verifies source identity, but
is not a retained source snapshot or a reproducible extraction.

The ISA's [guidebook-specific commercial-use notice](https://www.moj.go.jp/isa/support/portal/12_00134.html)
says the guidebook may be freely used, including commercially, under its general
website terms. ISA's [content terms](https://www.moj.go.jp/isa/copyright/index2.html)
say PDL 1.0 applies absent a different rights statement and describe third-party
rights exceptions. PDL 1.0 §1 permits commercial reuse, reproduction and
modification of covered content with attribution; §1.2 and §1.4 exclude uncleared
third-party content and content under other terms, while [§1.7.3 of the official
English PDL 1.0](https://www.digital.go.jp/en/resources/open_data/public_data_license_v1.0)
makes covered content compatible with CC BY 4.0. These terms support covered publisher text,
not blanket clearance of every element in this illustrated guidebook.

A bounded `curl` request for the specified PDF returned HTTP 403. The web index
could render PDF text, but it is not used as a substitute for a routine bounded,
reproducible fetch. **No text was extracted or admitted.** The text-only pilot is
on hold until the intended PDF can be fetched routinely and its embedded rights
notices and publisher exceptions are screened in that fetched copy. At that gate,
retain the PDF hash and page attribution; keep prose distinct from headings,
tables, signs/labels embedded in illustrations, and ruby readings; exclude tables,
visual/sign text, logos/characters, and any uncleared third-party material unless
rights are explicitly cleared. Preserve omissions and page boundaries. The
English edition is a separate publication; do not treat it as a verified human
translation or create alignments. No translation is proposed.
