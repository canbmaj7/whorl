"""Command line entry point."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from whorl import __version__, catalog, detect

_LABELS = {
    "supported": "supported by libfprint",
    "community": "community driver available",
    "unsupported": "unsupported",
    "unknown": "unknown reader",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="whorl",
        description="Set up fingerprint login on Linux.",
    )
    parser.add_argument("--version", action="version", version=f"whorl {__version__}")
    sub = parser.add_subparsers(dest="command")
    det = sub.add_parser("detect", help="find fingerprint readers and check driver support")
    det.add_argument("--json", action="store_true", help="machine-readable output")
    sub.add_parser("gui", help="open the graphical app (needs the 'gui' extra)")
    return parser


def _cmd_detect(as_json: bool) -> int:
    readers = detect.find_readers(catalog.load())
    if as_json:
        data = [
            {
                "id": r.device.id,
                "title": r.title,
                "state": r.state,
                "libfprint_driver": r.libfprint_driver,
                "risk": r.entry.risk if r.entry else {},
                "hint": r.hint,
            }
            for r in readers
        ]
        print(json.dumps(data, indent=2))
        return 0
    if not readers:
        print("No fingerprint reader found.")
        return 1
    for r in readers:
        print(f"{r.device.id}  {r.title}\n  status: {_LABELS[r.state]}")
        if r.hint:
            print(f"  {r.hint}")
        flags = [k for k, v in (r.entry.risk if r.entry else {}).items() if v]
        if flags:
            print(f"  risk: {', '.join(flags)}")
    return 0


def _cmd_gui() -> int:
    try:
        from whorl.gui.app import run
    except ImportError as exc:
        print(f"The GUI needs PySide6: pip install 'whorl-cli[gui]' ({exc})", file=sys.stderr)
        return 2
    return run()


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "detect":
        return _cmd_detect(args.json)
    if args.command == "gui":
        return _cmd_gui()
    build_parser().print_help()
    return 0
