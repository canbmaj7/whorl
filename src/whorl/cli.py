"""Command line entry point."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from whorl import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="whorl",
        description="Set up fingerprint login on Linux.",
    )
    parser.add_argument("--version", action="version", version=f"whorl {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    build_parser().parse_args(argv)
    return 0
