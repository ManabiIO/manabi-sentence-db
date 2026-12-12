"""Rank immutable Japanese Wikipedia text for review. No rewriting or approval."""

import argparse
import hashlib
import re
from collections import Counter
from pathlib import Path

import zstandard
from wiki_bucket_yield import baseline_hashes

from manabi_sentence_db.build import iter_records, verify_build
from manabi_sentence_db.document_selection import validate_selection
from manabi_sentence_db.serialization import DataError, canonical_json, read_json

FORM = re.compile(r"[一-龥々ぁ-ゖァ-ヺーヶ、]{13,71}。")
TOPIC = re.compile(
    r"事故|虐待|自殺|強姦|銃|殺人|戦争|戦闘|武器|兵器|軍事|軍人|軍用|武装|戦艦|"
    r"刑事事件|事件$|犯罪|暴力|アダルト|ポルノ|性的|性行為|性風俗|薬物|感染症|疾患|"
    r"テレビ番組|声優|芸能人|俳優|漫画|アニメ|特撮|映画|架空|ゲーム|小説|キャラクター|"
    r"アイドル|アルバム|シングル|バンド|楽曲|プロレス|野球選手|サッカー選手|競走馬|"
    r"フィクション|小惑星|曖昧さ回避|一覧|の人物|年生(?:$|\|)|年没(?:$|\|)"
)
HARM = re.compile(
    r"事故|姦淫|誘惑|性風俗|刀剣|強盗|火災|妊婦|頭痛|アヤワスカ|強心|投与|殺|死|虐|血|暴力|遺体|遺骨|拷問|凶器|爆|武器|兵|銃|戦闘|戦争|軍|戦車|侵攻|"
    r"処刑|暗殺|射撃|武装|弾薬|戦艦|大戦|戦隊|奴隷|テロリスト|拉致|人質|差別|"
    r"性器|妊娠|精子|性交|性的|交尾|交配|陰茎|生殖|肛門|糞|排泄|尿|強姦|売春|"
    r"アダルト|ポルノ|風俗店|賭博|麻薬|覚醒剤|感染|毒|治療|患者|病|薬|がん|癌|腫瘍|"
    r"手術|症状|診断|有害|発症|副作用|アレルギー|致命|犯人|被害者|傷害"
)
CONTEXT = re.compile(
    r"^(?:上|前)に(?:挙げた|述べた|示した)|本記事では|後ほど説明|次の(?:表|もの|要素|者|論点|問題|類型|順序|等式|問い)(?:が|を|から|は|に|で)|"
    r"この|こうした|こういった|これ|その|それ|あの|あれ|ここ|そこ|あそこ|こちら|"
    r"上述|上記|下記|以下|後述|前述|先述|前者|後者|両者|同地|同国|同県|同市|同駅|"
    r"同年|翌年|同社|同校|当時|当初|現在も|彼女|彼ら|彼[はがをにとも]|自ら|"
    r"(?<!日)本[稿書項作種校社市町駅誌編文人]|当[地駅社校市館]|作中|劇中|主人公|登場人物|"
    r"に対しては|ようになったのは|理由である|からである。|ためである。|からだ。|"
    r"の一つ。|とも。|とされるが|ことも。|ことから。|だという。|したという。"
)
START = re.compile(
    r"^(?:また|さらに|なお|しかし|だが|ただし|そして|ところが|その後|しかも|従って|"
    r"したがって|そこで|すなわち|つまり|一方|例えば|たとえば|加えて|特に|とくに|"
    r"ちなみに|もっとも|他方|他に|他の|ほか|逆に|次に|それでも|実際|実は|"
    r"対して|同じく|当然|以後|以降|のちに|後に|やがて|両|同|だいたい|"
    r"現在|近年|最近|かつては|基本的|一般に|当|現地|付近|周辺|地元|名前|名称|"
    r"特徴|由来|起源|理由|目的|最大の特徴|最初の|通常|原則|結果|ただ|一部|ほとんどの)"
)
HARD = re.compile(
    r"[一-龥]{6}|[ァ-ヺー]{9}|表記|略称|呼称|名称|由来|語源|命名|定義|記述|諸説|正式名|命じ|政権|藩主|天皇|王朝|官職|法律|条例|法令|条約|議会|省令|代議士|登記|内閣|経営者|監督|優勝|所属|放送|出演|デビュー|記録した|本塁打|リーグ|試合|選手|主演|ファン|レーベル|チーム|代表取締役|取締役|就任|退任|卒業|出身|大学|専門学校|高校|中学校|小学校|株式会社|法人|設置|開業|開通|廃止|設立|開設|合併|国道|県道|路線|運行|停車|系統|運転開始|駅前|建設|国鉄|鉄道会社|インターチェンジ|年度|年代"
)
EASY = re.compile(
    r"生活|習慣|伝統|遊び|遊ぶ|遊ん|お祭り|家庭|食事|料理|食べ|お茶|牛乳|野菜|魚介|味わ|風味|香り|生地|飲み|調理|焼き|食材|散歩|自転車|旅行|登山|観光|温泉|衣服|日常|睡眠|子供|子ども|赤ちゃん|家族|親子|動物|鳥類|生き物|昆虫|植物|野生|気温|季節|日光|自然|太陽|天気|冬に|夏に|春に|秋に|雨が|雪が|言葉|会話|音楽|学校|学習|教育|運動|読書|買い物|仕事|写真|本を|楽器|踊り|公園|家屋|栽培|農業|森林|海岸|砂浜|草原|水田|住宅|気候|日本語"
)
VAGUE = re.compile(
    r"^(?:島|湖|山|山頂|村|町|市|湾|駅|公園|川|道路|池|建物|橋|港|海岸|地方|地域|住民|住人|周囲|市内|園内|園|幼虫|成虫|雌|雄|雛|幼鳥|成鳥|果実|花|葉|幹|体|体色|父|母|妻|娘|息子|気候|城|ダム|会場|料理|祭り|人口|水深|施設|観光客|地形|夏|冬|春|秋|南部|北部|東部|西部|山腹|登山道|露天風呂|晴れた日|店内|地区|種類|色|主な産業|メンバー|生息地|教会|道路|歴史|言語|民族|交通|駅舎|列車|学校|会社|大会|作品)(?:の|に|を|で|は|が|も|から|まで|と|内|周辺|付近)"
)
HIRAGANA = re.compile("[ぁ-ゖ]")
# Keep these out of standalone practice queues without changing the source archive.
# The particle matters here. 直通する, 共通する and 流通する are common valid endings.
BROKEN_END = re.compile(
    r"(?:を(?:指|通|示)する|をの伸ばしている|生み出する|描かれいる|言われれている|"
    r"ものよるものである|しつつも|書きかけの項目です)。$"
)


def rank(text, title, tagger):
    if not FORM.fullmatch(text) or text.count("、") > 2 or "、、" in text:
        return 0
    if "手掴かみ" in text or BROKEN_END.search(text) or HARM.search(text) or CONTEXT.search(text) or START.match(text):
        return 0
    kana = len(HIRAGANA.findall(text)) / len(text)
    if kana < 0.29 or not re.match(r"^[^、]{1,20}[はが]", text):
        return 0
    tokens = list(tagger(text))
    if len(tokens) < 5 or tokens[-2].feature.pos1 not in {"動詞", "形容詞", "助動詞"}:
        return 0
    if tokens[0].feature.pos1 in {"代名詞", "助詞", "接続詞", "助動詞"}:
        return 0
    index = next(
        (
            i
            for i, t in enumerate(tokens)
            if t.surface in {"は", "が"} and t.feature.pos2 in {"係助詞", "格助詞"}
        ),
        None,
    )
    if not index or not any(t.feature.pos1 == "名詞" for t in tokens[:index]):
        return 0
    head = "".join(t.surface for t in tokens[:index])
    if "、" in head or len(head) > 20 or VAGUE.match(text):
        return 0
    if any(t.feature.pos3 == "人名" for t in tokens):
        return 0
    if any(t.feature.pos1 == "代名詞" for t in tokens) or HARD.search(text):
        return 0
    exact = len(title) >= 2 and title in head
    simple = len(text) <= 53 and kana >= 0.35 and text.count("、") <= 1
    if not simple:
        return 1
    if exact:
        return 4 if EASY.search(text) else 3
    if EASY.search(text) and not any(t.feature.pos1 in {"動詞", "助動詞"} for t in tokens[:index]):
        return 2
    return 1


def candidates(records, excluded, tagger):
    """Take the first unflagged, non-specialist occurrence per text in source order."""
    seen = set()
    for doc in records:
        if doc.get("source_id") != "wikipedia-ja" or doc.get("language") != "ja":
            raise DataError("Expected Japanese Wikipedia documents")
        title = doc["title"]
        skip = TOPIC.search("|".join([title, *doc["tags"]]))
        for item in doc["sentences"]:
            if item["content_flags"] or "style:specialist-vocabulary" in item["tags"]:
                continue
            key = bytes.fromhex(item["text_sha256"])
            if key in seen or key in excluded:
                continue
            seen.add(key)
            text = item["text"]
            if skip or not 14 <= len(text) <= 72 or not ("は" in text or "が" in text):
                continue
            tier = rank(text, title, tagger)
            if tier:
                yield dict(
                    tier=tier,
                    page_id=doc["native_id"],
                    revision_id=doc["revision"]["id"],
                    ordinal=item["ordinal"],
                    occurrence_id=item["id"],
                    text_sha256=item["text_sha256"],
                    text=text,
                )


def order_key(row):
    return (-row["tier"], hashlib.sha256(b"wiki-standalone-v1" + row["text"].encode()).digest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", required=True, type=Path)
    parser.add_argument("--baseline-list", type=Path, required=True)
    parser.add_argument("--exclude-selection", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    import fugashi

    path = args.output.absolute()
    if path.resolve() != path or path.is_symlink() or path.exists():
        parser.error("Use a new output path without symlinks")
    catalog = verify_build(args.build)
    snapshots = [read_json(args.build / s["manifest"]) for s in catalog["snapshots"]]
    paths = [Path(s) for s in args.baseline_list.read_text().splitlines() if s.strip()]
    if not paths:
        parser.error("At least one baseline ZIP is required")
    excluded = baseline_hashes(paths)
    for selection in args.exclude_selection:
        pins = read_json(selection)
        validate_selection(pins, snapshots)
        if pins["schema_version"] != 2 or pins["source_id"] != "wikipedia-ja":
            parser.error("Expected exact Japanese Wikipedia sentence pins")
        for page in pins["examples"].values():
            excluded.update(bytes.fromhex(h) for _, h in page["sentences"])
    rows = sorted(
        candidates(iter_records(args.build, catalog, "wikipedia-ja"), excluded, fugashi.Tagger()),
        key=order_key,
    )
    if not rows:
        raise DataError("No Japanese Wikipedia candidates")
    with (
        path.open("xb") as target,
        zstandard.ZstdCompressor(write_checksum=True).stream_writer(target) as writer,
    ):
        for row in rows:
            writer.write(canonical_json(dict(row, build_id=catalog["build_id"])) + b"\n")
    print(catalog["build_id"], dict(Counter(row["tier"] for row in rows)))


if __name__ == "__main__":
    main()
