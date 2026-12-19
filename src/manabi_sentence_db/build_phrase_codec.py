"""Build the optional CPython extension into a new, private directory."""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
import sysconfig
from pathlib import Path


def build(directory: Path) -> Path:
    source = Path(__file__).resolve().with_name("phrases.cpp")
    if source.is_symlink() or not source.is_file():
        raise FileNotFoundError(source)
    target = directory.parent.resolve(strict=True) / directory.name
    target.mkdir(mode=0o700)
    library = target / ("_manabi_phrases" + sysconfig.get_config_var("EXT_SUFFIX"))
    link = (
        ["-bundle", "-undefined", "dynamic_lookup"]
        if sys.platform == "darwin"
        else ["-shared", "-fPIC"]
    )
    subprocess.run(
        [
            *shlex.split(os.environ.get("CXX", "c++")),
            "-std=c++17",
            "-O3",
            "-Wall",
            *link,
            "-I" + sysconfig.get_path("include"),
            str(source),
            "-o",
            str(library),
        ],
        check=True,
    )
    return library


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(build(parser.parse_args().directory))
