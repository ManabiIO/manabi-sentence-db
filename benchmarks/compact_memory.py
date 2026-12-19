"""Measure current and peak RSS for disk-backed compact search in a fresh process."""

import argparse
import json
import os
import random
import resource
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from compact_storage import SEARCHES, percentile

from manabi_sentence_db.compact_database import CompactCorpusReader


def peak_bytes():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def current_bytes():
    # ps reports KiB on both Darwin and Linux. Only sample at barriers,
    # outside the timed operations, while all reader caches are still live.
    return int(subprocess.check_output(["ps", "-o", "rss=", "-p", str(os.getpid())])) * 1024


def measure(path, readers, citations, rounds=1):
    report = {
        "readers": readers,
        "rounds": rounds,
        "citations_per_reader": citations * rounds,
        "searches_per_reader": len(SEARCHES) * rounds,
        "before_open_peak_bytes": peak_bytes(),
    }
    barrier = Barrier(readers)

    def snapshot(stage):
        if barrier.wait() == 0:
            report[f"{stage}_peak_bytes"] = peak_bytes()
            report[f"{stage}_rss_bytes"] = current_bytes()
        barrier.wait()

    def run(worker):
        try:
            start = time.perf_counter()
            with CompactCorpusReader(path, preload_index=False) as reader:
                if reader._resident:
                    raise ValueError("Use a disk-backed generation, such as v6")
                opened = time.perf_counter() - start
                snapshot("open")
                rng = random.Random(worker)
                count = reader.summary["counts"]["sentences"]
                queries = list(SEARCHES)
                durations = []
                for i in range(rounds):
                    if i:
                        rng.shuffle(queries)
                    for _, query, options in queries:
                        start = time.perf_counter_ns()
                        reader.search_with_meta(query, **options)
                        durations.append((time.perf_counter_ns() - start) / 1e6)
                    if not i:
                        snapshot("search")
                    for _ in range(citations):
                        reader.get_sentence(
                            rng.randrange(count), include_context=False, include_extra_works=False
                        )
                    if not i and rounds > 1:
                        snapshot("first_round")
                snapshot("final")
                return opened, durations
        except BaseException:
            barrier.abort()
            raise

    with ThreadPoolExecutor(readers) as pool:
        results = list(pool.map(run, range(readers)))
    report["slowest_open_ms"] = round(max(opened for opened, _ in results) * 1000, 3)
    samples = [ms for _, durations in results for ms in durations]
    report["search_wall_p50_ms"] = percentile(samples, 0.5)
    report["search_wall_p95_ms"] = percentile(samples, 0.95)
    report["peak_bytes"] = peak_bytes()
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--readers", type=int, default=1)
    parser.add_argument("--citations", type=int, default=7100)
    parser.add_argument(
        "--rounds", type=int, default=1, help="repeat searches and random reads on live readers"
    )
    args = parser.parse_args()
    if args.readers < 1 or args.rounds < 1 or args.citations < 0:
        parser.error("Specify positive readers and rounds and a nonnegative citation count")
    print(json.dumps(measure(**vars(args)), indent=2))
