"""Compare sampled outputs and latency for two compact databases of the same corpus."""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from collections import defaultdict
from collections.abc import Callable
from functools import partial
from operator import methodcaller
from pathlib import Path

from manabi_sentence_db.compact_database import CompactCorpusReader

Result = dict | list[dict]
Operation = Callable[[CompactCorpusReader], Result]

SEARCHES = (
    ("japanese", "パン", {}),
    ("common_term", "する", {}),
    ("source", "語彙 source:kaken-ja -source:wikipedia-ja", {}),
    ("rare", "憂鬱", {}),
    ("cold_term", "天邪鬼", {}),
    ("common_translation", "日本", {"has_en": True}),
    ("japanese_inflection", "食べる", {"match_inflections": True}),
    ("english_phrase", '"weather forecast"', {"lang": "en"}),
    ("filtered", "図書館", {"has_en": True, "max_len": 18, "sort": "shortest"}),
    ("paging", "食べる", {"limit": 20, "offset": 100}),
    ("multiple_terms", "日本 東京", {}),
    ("exclusion", "写真 -撮らない", {}),
    ("mixed_language", "食べる en:bread", {}),
    ("three_terms", "日本 東京 ある", {}),
    ("deep_intersection", "日本 東京", {"offset": 500}),
    ("mixed_group_sizes", "東京 京都", {}),
)


def read_sentences(reader: CompactCorpusReader, sids: list[int]) -> list[dict]:
    return [reader.get_sentence(sid) for sid in sids]


def hydrate_primary_citations(reader: CompactCorpusReader, sids: list[int]) -> list[dict]:
    return [
        reader.get_sentence(sid, include_context=False, include_extra_works=False) for sid in sids
    ]


def measure(reader: CompactCorpusReader, operation: Operation) -> tuple[Result, float, float]:
    wall_start = time.perf_counter_ns()
    cpu_start = time.process_time_ns()
    result = operation(reader)
    cpu_ms = (time.process_time_ns() - cpu_start) / 1_000_000
    wall_ms = (time.perf_counter_ns() - wall_start) / 1_000_000
    return result, wall_ms, cpu_ms


def percentile(samples: list[float], fraction: float) -> float:
    return round(sorted(samples)[math.ceil(len(samples) * fraction) - 1], 3)


def benchmark(
    baseline: Path,
    candidate: Path,
    *,
    rounds: int,
    citation_query: str,
    baseline_reader=CompactCorpusReader,
) -> dict:
    readers = {"baseline": baseline_reader, "candidate": CompactCorpusReader}
    paths = {"baseline": baseline, "candidate": candidate}
    with baseline_reader(baseline) as before, CompactCorpusReader(candidate) as after:
        count = before.summary["counts"]["sentences"]
        if count != after.summary["counts"]["sentences"]:
            raise ValueError("Sentence counts differ between databases")
        if count < 1:
            raise ValueError("Both databases must contain sentences")
        citation_sids = [row["sid"] for row in before.search(citation_query, limit=20)]
        candidate_sids = [row["sid"] for row in after.search(citation_query, limit=20)]
        if citation_sids != candidate_sids:
            raise ValueError("Primary citation search returned different sentence IDs")
        if not citation_sids:
            raise ValueError("Primary citation search returned no rows. Set --citation-query.")

    random_sids = random.Random(0).sample(range(count), k=min(64, count))
    workloads: dict[str, Operation] = {
        name: methodcaller("search_with_meta", query=query, **options)
        for name, query, options in SEARCHES
    }
    workloads["scattered_reads"] = partial(read_sentences, sids=random_sids)
    workloads["primary_citation_hydration"] = partial(hydrate_primary_citations, sids=citation_sids)

    workloads["scattered_100_citations"] = partial(
        hydrate_primary_citations, sids=random.Random(17).sample(range(count), k=min(count, 100))
    )
    samples: defaultdict[tuple[str, str, str, str], list[float]] = defaultdict(list)
    result_counts = {}
    for round_index in range(rounds):
        for workload_index, (name, operation) in enumerate(workloads.items()):
            order = tuple(paths)
            if (round_index + workload_index) % 2:
                order = order[::-1]
            outputs = []
            for variant in order:
                with readers[variant](paths[variant]) as reader:
                    for mode in ("fresh_reader", "repeated_reader"):
                        result, wall_ms, cpu_ms = measure(reader, operation)
                        outputs.append(result)
                        samples[name, variant, mode, "wall"].append(wall_ms)
                        samples[name, variant, mode, "cpu"].append(cpu_ms)
            if any(result != outputs[0] for result in outputs[1:]):
                raise ValueError(f"Results differ for {name} in round {round_index + 1}")
            result = outputs[0]
            result_counts[name] = len(result["results"] if isinstance(result, dict) else result)

    timings = {}
    for name in workloads:
        timings[name] = {
            "result_count": result_counts[name],
            **{
                variant: {
                    mode: {
                        f"{clock}_p{percent}_ms": percentile(
                            samples[name, variant, mode, clock], percent / 100
                        )
                        for clock in ("wall", "cpu")
                        for percent in (50, 95)
                    }
                    for mode in ("fresh_reader", "repeated_reader")
                }
                for variant in paths
            },
        }
    return {
        "rounds": rounds,
        "databases": {
            variant: {"path": str(path), "bytes": path.stat().st_size}
            for variant, path in paths.items()
        },
        "sampled_results_equal": True,
        "sentence_count": count,
        "citation_query": citation_query,
        "timings": timings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=(
            "Each timing excludes reader setup. The fresh reader starts with empty reader caches. "
            "The repeated measurement runs the same operation immediately on that reader. "
            "The OS cache is uncontrolled. Citation hydration uses existing search result IDs "
            "and excludes search time."
        ),
    )
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--citation-query", default="食べる")
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be positive")
    print(
        json.dumps(
            benchmark(
                args.baseline,
                args.candidate,
                rounds=args.rounds,
                citation_query=args.citation_query,
            ),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
