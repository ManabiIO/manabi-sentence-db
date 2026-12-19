"""Measure process peak RSS for disk-backed compact search in a fresh process."""

import argparse
import json
import random
import resource
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from compact_storage import SEARCHES

from manabi_sentence_db.compact_database import CompactCorpusReader


def peak_bytes():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def measure(path, readers, citations):
    report = {
        "readers": readers,
        "citations_per_reader": citations,
        "searches_per_reader": len(SEARCHES),
        "before_open_peak_bytes": peak_bytes(),
    }
    barrier = Barrier(readers)

    def run(worker):
        try:
            start = time.perf_counter()
            with CompactCorpusReader(path, preload_index=False) as reader:
                if reader._resident:
                    raise ValueError("Use a disk-backed generation, such as v6")
                opened = time.perf_counter() - start
                if barrier.wait() == 0:
                    report["open_peak_bytes"] = peak_bytes()
                barrier.wait()
                for _, query, options in SEARCHES:
                    reader.search_with_meta(query, **options)
                if barrier.wait() == 0:
                    report["search_peak_bytes"] = peak_bytes()
                barrier.wait()
                rng = random.Random(worker)
                count = reader.summary["counts"]["sentences"]
                for _ in range(citations):
                    reader.get_sentence(
                        rng.randrange(count), include_context=False, include_extra_works=False
                    )
                barrier.wait()
                return opened
        except BaseException:
            barrier.abort()
            raise

    with ThreadPoolExecutor(readers) as pool:
        report["slowest_open_ms"] = round(max(pool.map(run, range(readers))) * 1000, 3)
    report["peak_bytes"] = peak_bytes()
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--readers", type=int, default=1)
    parser.add_argument("--citations", type=int, default=7100)
    args = parser.parse_args()
    if args.readers < 1 or args.citations < 0:
        parser.error("Specify at least one reader and a nonnegative citation count")
    print(json.dumps(measure(**vars(args)), indent=2))
