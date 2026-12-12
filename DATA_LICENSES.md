# Data licenses and attribution

This repository builds a **collection of separately licensed sources**. It does
not grant one new permissive license over all imported text. The repository's
MIT license covers its software and original documentation. Original synthetic
fixture sentences are also available under CC0 1.0.

The initial source grants are:

| Source | Recorded license and evidence |
| --- | --- |
| Wikipedia / Wikivoyage / Wikibooks covered text | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); [Wikimedia Terms of Use](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use) |
| Tatoeba sentence text | [CC BY 2.0 France](https://creativecommons.org/licenses/by/2.0/fr/); [publisher reuse guide](https://en.wiki.tatoeba.org/articles/show/using-the-tatoeba-corpus) |
| Japanese Wikinews archive | `LicenseRef-Wikinews-JA`, preserving [BY 4.0](https://creativecommons.org/licenses/by/4.0/), [BY 2.5](https://creativecommons.org/licenses/by/2.5/), and [BY 2.1 Japan](https://creativecommons.org/licenses/by/2.1/jp/) notices; [Japanese historical policy](https://ja.wikinews.org/wiki/ウィキニュース:ウィキニュースについて) |

`LicenseRef-Wikinews-JA` is a project identifier for historical requirements,
not a new license. Its full required notice travels in every imported document,
source configuration, SQLite license table, and generated license inventory.
The latest page revision does not identify the creation date of every sentence
or contribution. This archive does not incorrectly assign the English edition's
early public-domain rule to Japanese text.

Redistributed records retain source and revision URLs, contributor/history
attribution, precise license URLs and notices, and transformation descriptions.
Translations carry their own source URL, attribution, and license. The current
Tatoeba export names a current owner; the data does not falsely identify that
person as the sole author or prove native-speaker/human-translation status.

Consumers should retain this information in downloads and make the relevant
credit, license links, and modification notice available alongside displayed
examples. When adapting ShareAlike content, follow its applicable ShareAlike
requirements. Merely placing an entry in a database does not erase those terms.
The [Wikimedia reuse terms](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use)
and each Creative Commons license explain the actual obligations.

Source-level licenses do not cover every possible third-party quotation, image,
or contribution included under an exception. This pipeline is text-only and
conservatively excludes marked quotations, media, and recognized rights-problem
templates. That is a bounded extraction policy, not a claim to resolve the
copyright history of every sentence. Rights corrections should identify the
source, document/sentence ID, snapshot, and affected release so maintainers can
exclude the record and publish a corrected dataset. Old downloaded copies are
not silently rewritten.

NC and unreviewed license identifiers fail admission. ND material is outside the
initial transformation/translation pipeline. Adding a new license requires a
source review, an explicit allowlist entry, and tests; a dataset card or an
open-source scraping script alone is insufficient evidence. See the
[source review](docs/sources.md) for decisions and deferred sources.

## Global Voices: one reviewed work

`globalvoices-65906-ja` contains only reviewed Japanese narrative paragraphs from
[article 65906](https://jp.globalvoices.org/2026/10/23/65906/), under
[CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). Credit **Jo Carter as
writer (English) and translator (Japanese)**, Global Voices, both the Japanese
article and its
[English original](https://globalvoices.org/2026/09/25/young-japanese-find-new-outlets-for-peace-activism-amid-rising-tensions-in-the-pacific/),
and indicate paragraph selection, HTML markup removal and sentence segmentation.
The [publisher policy](https://globalvoices.org/about/global-voices-attribution-policy/)
requires the original story link and author credit at the top of a republished
work. Keep attribution and the license link alongside displayed examples.
The original was published on 2026-09-25; the Japanese translation on 2026-10-23.

Media, photo captions, direct quotations and dependent quote introductions are
excluded. The English original is retained in the immutable snapshot only as
rights/provenance evidence; it contributes no English corpus text or aligned
sentence pairs. The wider site and partner republications are not admitted.
Exact page/metadata/inventory pins fail on changes, including new rights notices.
This source review makes no sentence-level human/native-speaker certification.

## RealPersonaChat

The pinned human dialogue corpus is CC BY-SA 4.0. Credit Sanae Yamashita,
Koji Inoue, Ao Guo, Shota Mochizuki, Tatsuya Kawahara, and Ryuichiro Higashinaka,
*RealPersonaChat* (2023), with the [publisher link](https://github.com/nu-dialogue/real-persona-chat)
and [license](https://creativecommons.org/licenses/by-sa/4.0/).
Each work retains its immutable dialogue URL and source text hash. Extraction,
normalization, and filtering are recorded as transformations. Participant profiles,
evaluations, masked personal information, and separately published model conversations
are excluded. Japanese text remains under its original content license; MIT covers
this repository's software only.



## JMultiWOZ and STAIR Captions

JMultiWOZ human turns are CC BY-SA 4.0. Credit Atsumoto Ohashi, Ryu Hirai,
Shinya Iizuka, and Ryuichiro Higashinaka, *JMultiWOZ* (2024), with the
[publisher URL](https://github.com/nu-dialogue/jmultiwoz) and
[license](https://creativecommons.org/licenses/by-sa/4.0/). Human wizard turns
are distinct from the excluded generated-model experiments.

STAIR caption text is CC BY 4.0. Credit Yuya Yoshikawa, Yutaro Shigeto,
and Akikazu Takeuchi, *STAIR Captions* (2017), version 1.2, with the
[publisher URL](https://github.com/STAIR-Lab-CIT/STAIR-captions) and
[license](https://creativecommons.org/licenses/by/4.0/). This grant is not an
image license. Images are neither downloaded nor redistributed by the adapter.

Each source manifest pins its reviewed release and license evidence. Sentence
segmentation and normalization are explicit transformations. When a publisher
unit is split, any translations retain their separate rights and attribution
inside `source_unit.translations`; they do not become sentence-aligned translations.

## JEC Basic Sentence Data

The Japanese, English, and Chinese components are each available under
[CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). The Japanese component
is attributed to Kyoto University Kurohashi–Kawahara Laboratory; Kyoto University
describes it as case-frame-derived sentences that were human corrected, without
identifying individual sentence authors. The aligned English and Chinese
translations are attributed separately to NICT Master Project Multilingual
Translation Laboratory. The primary source does not identify their translation
method, so records do not label them human or machine translated. The source
row is the alignment unit; row order is not asserted to provide discourse
context. The adapter excludes unresolved `X` and quotation placeholders while
retaining numeric ranges such as `2～3`. It pins the v1.3 archive, workbook,
and README hashes. See the [source page](https://alaginrc.nict.go.jp/jecbs/index.htm)
and the [Kyoto University data description](https://nlp.ist.i.kyoto-u.ac.jp/index.php?%E6%97%A5%E8%8B%B1%E4%B8%AD%E5%9F%BA%E6%9C%AC%E6%96%87%E3%83%87%E3%83%BC%E3%82%BF).

## NICT Kyoto Wikipedia Corpus

Japanese source text and NICT English translations are covered by
[CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). The publisher
requires attribution to NICT and the underlying Japanese Wikipedia material;
each article preserves its source copyright notice, Wikipedia page/history
reference, and NICT notice. Only the final checked English translation is
imported; earlier translation stages and their comments are not presented as
examples. The adapter excludes source-marked translation errors, incomplete or
classical examples, quotations, and reference sections. It pins the NICT Kyoto
corpus v2.01 archive and associated index and readme hashes. See the
[publisher license and documentation](https://alaginrc.nict.go.jp/WikiCorpus/index_E.html).


## Curated SCP-JP narrative

The single reviewed work [『適性』](https://scp-jp.wikidot.com/aptitude),
by terukami (2023), is [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
Its title, author, source URL, revision 10 / timestamp, license link, and
modification notice accompany the extracted sentences. The adapter excludes all
site navigation, rating and credit modules, comments, scripts, and media. It
preserves paragraph context and records extraction and segmentation changes.
The [publisher licensing guide](https://scp-jp.wikidot.com/licensing-guide)
explains attribution and ShareAlike obligations. This admission applies only to
the pinned work; it does not admit other SCP-JP pages, translations, or images.

NICT ALT parallel Japanese (`alt-parallel-ja`, 20191206): NICT translations are
CC BY 4.0; original English Wikinews text is CC BY 2.5. Preserve per-article URLs,
history attribution, translation direction, and the requested citation: Riza et
al. (2016), “Introduction of the Asian Language Treebank”, Oriental COCOSDA.
Only parallel text is imported; separate noncommercial treebank annotations are
excluded. Primary license evidence and every archive member hash are pinned in
`sources/alt-parallel-ja.yaml`.

Global Voices raw HTML snapshots are local evidence and include the withheld third-party material; they are excluded from raw snapshot release packaging. Only the processed, reviewed Japanese subset belongs in public corpus exports.


## Storybooks Japan Japanese narrative

`storybooks-japan-ja` selects 20 works explicitly offered under
[CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) and
`storybooks-japan-by4-ja` selects nine offered under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Each exact pinned HTML
page supplies its own grant, writer, Japanese translator, illustrator credit and
original African Storybook link. Retain those credits and the extraction/change
notice. The eleven NC works in the 40-work Japanese catalog are excluded.

The source is the [pinned Storybooks Japan site](https://github.com/global-asp/storybooks-japan/tree/812deb4d7089a6f616363c92c21750e077aac4d2/stories/ja).
The website's MIT license covers its wrapper/software; it does not substitute
for a story license. That separate LICENSE is retained as raw snapshot evidence.
Acquisition takes only the explicitly eligible HTML and that license file, never
images, audio, or the mixed-license repository ZIP. The older Global ASP slides,
current Markdown repository and Storybooks Japan can differ in text or license
version; do not silently substitute them.

## Meeting turns, visual dialogue and questions

| Source | Rights and credit to preserve |
| --- | --- |
| [AMI Meeting Parallel Corpus](https://github.com/tsuruoka-lab/AMI-Meeting-Parallel-Corpus/tree/3f72877bf50b8ca83df79eb8d729e2dd5d79bea5) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit © 2020 The University of Tokyo, [Rikters, Ri, Li and Nakazawa](https://aclanthology.org/2020.wmt-1.74/), and the [original English AMI Meeting Corpus](https://groups.inf.ed.ac.uk/ami/corpus/) contributors. Keep the split, meeting, turn and change notice with both languages. |
| [VFD](https://github.com/yahoojapan/VFD-Dataset/tree/5cb774f44d8fa64e288cbb9b8e96c7aa5959ad62) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit [Kamezawa et al.](https://aclanthology.org/2020.emnlp-main.267/), Yahoo Japan Corporation and contributing crowdworkers. The selection includes speech only. The release grants no rights here to referenced images. |
| [JCommonsenseQA](https://github.com/yahoojapan/JGLUE/tree/6f071c09316baae89c3d083a90985b4b1cb9968c) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Credit Yahoo Japan Corporation, Kawahara Lab at Waseda University, contributing crowdworkers and [Kurihara, Kawahara and Shibata](https://aclanthology.org/2022.lrec-1.317/). Retain the ConceptNet seed credit and selection notice. Share adaptations under the applicable ShareAlike terms. |

The AMI README link label includes “ShareAlike”. Its link target and the
[pinned legal code](https://github.com/tsuruoka-lab/AMI-Meeting-Parallel-Corpus/blob/3f72877bf50b8ca83df79eb8d729e2dd5d79bea5/LICENSE.md)
both specify Attribution 4.0. The adapter verifies both files before emitting
any pairs. See the [selection notes](docs/corpus-expansion.md) for scope.

## Travel examples and Wikipedia

[Quasi Japanese Reviews](https://github.com/megagonlabs/quasi_japanese_reviews/tree/2a69131592b85d30b33ebb99860b101e9f3c8d27)
by Yuta Hayashibe (2023), Megagon Labs and contributing crowdworkers is
distributed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Keep the attribution and change notice with each selected unit. The reviews
are human-written simulations. The adapter retains only selected original
sentences with NFC normalization and edge whitespace trimming.

The selected Japanese Wikipedia text remains under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Keep the
article title, contributor credit, permanent revision link, contributor
history, license and extraction notice. Share adaptations under the applicable
ShareAlike terms. No media is included.

## Conversation Initiation

[Yahoo Japan Conversation Initiation](https://github.com/yahoojapan/yj-ci-dataset/tree/5419a5be7a06ea37cb4aa99919955f9fed8dc0ae)
is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit [Satoshi Akasaki and Nobuhiro Kaji (2019)](https://aclanthology.org/N19-1400/),
Yahoo Japan Corporation and contributing crowdworkers. Preserve the line link
and Manabi's selection and normalization notice. The export includes only
the conversational field. The linked social posts are outside this grant.

## Japanese Visual Genome VQA

[Yahoo Japan's Japanese Visual Genome VQA annotations](https://github.com/yahoojapan/ja-vg-vqa/tree/9a19236618563ca9b08d9f1e5cfa8b2869714063#license)
are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Credit [Nobuyuki Shimizu, Na Rong and Takashi Miyazaki (2018)](https://aclanthology.org/C18-1163/),
Yahoo Japan Corporation and contributing crowdworkers. Preserve the QA ID,
release link, selection and normalization notice with each question. The
license covers annotations. No rights to the photographs are implied.
