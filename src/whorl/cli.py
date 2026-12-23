"""Command line entry point."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from whorl import __version__, catalog, detect, driver, pam, privileged, report

_LABELS = {
    "supported": "supported by libfprint",
    "community": "community driver available",
    "unsupported": "unsupported",
    "unknown": "unknown reader",
}
_PLACE_STATES = {
    "on": "on",
    "off": "off",
    "custom": "on (file edited by hand)",
    "builtin": "on (built into the desktop)",
    "unavailable": "not available",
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

    p = sub.add_parser("pam", help="switch fingerprint login on or off (sudo, polkit)")
    psub = p.add_subparsers(dest="pam_command", required=True)
    psub.add_parser("status", help="show where the fingerprint is accepted")
    psub.add_parser("backups", help="list backups made before each change")
    editable = [place.id for place in pam.PLACES.values() if place.managed]
    for name, text in (("enable", "accept the fingerprint"), ("disable", "stop accepting it")):
        cmd = psub.add_parser(name, help=text)
        cmd.add_argument("target", choices=editable, metavar="PLACE", help=" or ".join(editable))
        if name == "enable":
            cmd.add_argument(
                "--tries", type=int, choices=range(1, pam.MAX_TRIES + 1), help="default: 2"
            )
            cmd.add_argument(
                "--wait",
                choices=[*map(str, pam.WAITS), "forever"],
                help="seconds before the password is asked for (default: 10); forever: only for "
                "sudo, Ctrl+C leads to the password",
            )
            cmd.add_argument(
                "--messages",
                action=argparse.BooleanOptionalAction,
                help="show how many attempts are left",
            )
        _change_flags(cmd)
    back = psub.add_parser("rollback", help="restore a backup")
    back.add_argument("target", metavar="BACKUP", help="id from 'whorl pam backups'")
    _change_flags(back)

    d = sub.add_parser("driver", help="build, install or remove a community driver")
    d.add_argument("action", choices=("info", "install", "restore"))
    d.add_argument("--sensor", metavar="ID", help="sensor id, if more than one is connected")
    d.add_argument("-y", "--yes", action="store_true", help="do not ask for confirmation")

    r = sub.add_parser("report", help="prepare a public sensor report (sends nothing)")
    r.add_argument("--sensor", metavar="ID", help="only this sensor")

    c = sub.add_parser("catalog", help="validate a sensor catalog file")
    c.add_argument("file", nargs="?", type=Path, help="default: the catalog Whorl uses")

    sub.add_parser("gui", help="open the graphical app (needs the 'gui' extra)")
    return parser


def _change_flags(cmd: argparse.ArgumentParser) -> None:
    cmd.add_argument("--dry-run", action="store_true", help="only show the change")
    cmd.add_argument("-y", "--yes", action="store_true", help="do not ask for confirmation")


def _confirm(question: str, yes: bool) -> bool:
    if yes:
        return True
    try:
        answer = input(f"{question} [y/N] ")
    except EOFError:
        answer = ""
    if answer.strip().lower() in ("y", "yes"):
        return True
    print("Nothing was changed.")
    return False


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


def _cmd_pam(args: argparse.Namespace) -> int:
    if args.pam_command == "status":
        for st in pam.all_status():
            print(f"{st.place.id:<12}{_PLACE_STATES[st.state]}")
            if st.note:
                print(f"{'':<12}{st.note}")
        return 0
    if args.pam_command == "backups":
        backups = pam.list_backups()
        for b in backups:
            print(f"{b.id}  {b.created}  {b.reason}")
        if not backups:
            print("No backups yet.")
        return 0
    options = None
    if args.pam_command == "enable":
        # What is not named stays as it is.
        now = pam.status(args.target).options or pam.Options()
        wait = pam.FOREVER if args.wait == "forever" else int(args.wait or now.wait)
        messages = now.messages if args.messages is None else args.messages
        options = pam.Options(args.tries or now.tries, wait, messages)
    change = pam.plan(args.pam_command, args.target, options=options)
    print(change.diff())
    if args.dry_run:
        return 0
    print("\nKeep a second terminal with a root shell open until you have tested the result.")
    if not _confirm("Apply this change?", args.yes):
        return 1
    print(privileged.call(change.request(args.target)))
    return 0


def _pick_driver(sensor: str | None) -> tuple[catalog.Entry, catalog.Recipe]:
    entries = catalog.load()
    if sensor:
        found = [entries[sensor.lower()]] if sensor.lower() in entries else []
    else:
        found = [r.entry for r in detect.find_readers(entries) if r.entry]
    usable = [(e, recipe) for e in found if (recipe := driver.recipe_for(e))]
    if not usable:
        raise driver.DriverError("No driver recipe for this sensor and distribution.")
    if len(usable) > 1:
        ids = ", ".join(e.id for e, _ in usable)
        raise driver.DriverError(f"More than one sensor found, choose with --sensor: {ids}")
    return usable[0]


def _cmd_driver(args: argparse.Namespace) -> int:
    entry, recipe = _pick_driver(args.sensor)
    installed = driver.is_installed(recipe)
    if args.action == "restore":
        if not installed:
            raise driver.DriverError(f"{recipe.package} is not installed.")
        print(f"This removes {recipe.package} and reinstalls {recipe.replaces}.")
        if not _confirm("Continue?", args.yes):
            return 1
        print(driver.restore(entry))
        return 0
    print(f"{entry.name} ({entry.id}), driver {entry.driver}")
    print(f"Installed: {'yes' if installed else 'no'}\n")
    for i, line in enumerate(driver.describe(entry, recipe), 1):
        print(f"{i}. {line}")
    for source in entry.sources:
        print(f"   {source.label}: {source.url}")
    if args.action == "info":
        return 0
    if not _confirm("\nBuild and install this driver?", args.yes):
        return 1
    print(driver.install(entry, recipe, lambda line: print(line, flush=True)))
    return 0


def _cmd_report(sensor: str | None) -> int:
    readers = detect.find_readers(catalog.load())
    if sensor:
        readers = [r for r in readers if r.device.id == sensor.lower()]
    if not readers:
        print("No fingerprint reader found.")
        return 1
    for reader in readers:
        prepared = report.create(reader)
        print(f"{prepared.text()}\n\nNothing was sent. To report it, open this link, complete the")
        print(f"form and submit it. The report will be public:\n{prepared.url()}\n")
    return 0


def _cmd_catalog(path: Path | None) -> int:
    entries = catalog.load(path)
    print(f"OK: {len(entries)} {'entry' if len(entries) == 1 else 'entries'}")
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
    try:
        if args.command == "detect":
            return _cmd_detect(args.json)
        if args.command == "pam":
            return _cmd_pam(args)
        if args.command == "driver":
            return _cmd_driver(args)
        if args.command == "report":
            return _cmd_report(args.sensor)
        if args.command == "catalog":
            return _cmd_catalog(args.file)
        if args.command == "gui":
            return _cmd_gui()
    except (
        pam.PamError,
        driver.DriverError,
        privileged.PrivilegedError,
        catalog.CatalogError,
        OSError,
    ) as exc:
        print(f"whorl: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
    build_parser().print_help()
    return 0
