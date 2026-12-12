import hashlib
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def diversity(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    return importlib.import_module("wiki_diversity")


def row(page, text, **kwargs):
    return dict(
        page_id=page,
        tier=2,
        text=text,
        text_sha256=hashlib.sha256(text.encode()).hexdigest(),
        **kwargs,
    )


def test_common_tail_and_numbers(diversity):
    assert diversity.family("北町には１２軒の店が集まっている。") == diversity.family(
        "西の町には23軒の店が集まっている。"
    )
    assert diversity.family("夕日は赤い。") != diversity.family("朝日は赤い。")


def test_review_only_and_stable_order(diversity):
    rows = [
        row("1", "北町には大きな工場が建っている。"),
        row("2", "西町には大きな工場が建っている。"),
        row("3", "子供は庭で遊ぶ。"),
        row("3", "小鳥は窓辺に集まる。"),
        row("4", "次の式で表される。"),
        row("5", "料理の本を読む。", content_flags=["sensitive"]),
        row("6", "旅行に出かける。"),
    ]
    args = dict(seed="qa", size=50, excluded={rows[-1]["text_sha256"]})
    packet, counts = diversity.review_packet(rows, **args)
    assert (packet, counts) == diversity.review_packet(reversed(rows), **args)
    assert packet[0] is rows[2] and len(packet) == 2
    assert counts == dict(
        input=7,
        repeated_pattern=1,
        repeated_page=1,
        needs_context=2,
        previously_selected=1,
        selected_for_review=2,
        not_reached=0,
    )
    packet, counts = diversity.review_packet(rows, seed="qa", size=1)
    assert counts["not_reached"] == 4 and len(packet) == 1


def test_queue_integrity(diversity):
    item = row("1", "明日は晴れる。")
    for rows in ([item, item], [dict(item, text="違う。")]):
        with pytest.raises(ValueError):
            diversity.review_packet(rows, seed="a", size=1)
    with pytest.raises(ValueError):
        diversity.review_packet([], seed="a", size=0)


def test_generic_profile_slots_are_optional(diversity):
    rows = [
        row("1", "食性は植物食で、草を食べる。"),
        row("2", "食性は植物食で、主に木の葉を食べる。"),
        row("3", "パンダの食性は成長とともに変わる。"),
    ]
    for limit, expected in ((False, 3), (True, 2)):
        packet, stats = diversity.review_packet(rows, seed="p", size=5, limit_profiles=limit)
        assert len(packet) == expected and rows[2] in packet
        assert stats.get("repeated_pattern", 0) == 3 - expected
