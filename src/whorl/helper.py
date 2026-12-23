"""Privileged helper. The only Whorl code that runs as root, started through pkexec.

It accepts a fixed set of verbs, validates every argument, never uses a shell and never takes
a path from the caller. What it may do is decided by code and catalog installed as root, not
by the unprivileged side.

    whorl-helper enable PLACE SETTINGS DIGEST     (tries=2,wait=10,messages=off)
    whorl-helper disable PLACE DIGEST
    whorl-helper rollback BACKUP DIGEST
    whorl-helper build-tools SENSOR
    whorl-helper install-driver SENSOR SHA256     (package on standard input)
    whorl-helper restore-driver SENSOR

The verb comes first because polkit picks the prompt by the first argument.
"""

from __future__ import annotations

import fcntl
import hashlib
import os
import re
import signal
import subprocess
import sys
import syslog
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from whorl import catalog, pam

STATE = Path("/var/lib/whorl")
MAX_PACKAGE = 200 * 1024 * 1024
ENV = {"PATH": "/usr/bin:/usr/sbin:/bin:/sbin", "LC_ALL": "C.UTF-8", "HOME": "/root"}
# pacman's bit for "replace the conflicting package?"; --noconfirm alone would answer no.
ASK_CONFLICT = ("--ask", "4")


class HelperError(RuntimeError):
    pass


def _run(argv: Sequence[str]) -> str:
    """Run a fixed command. Its output goes to us, not to the caller: if the GUI is closed
    during an installation, pacman must not die half way from a broken pipe."""
    done = subprocess.run(
        list(argv),
        env=ENV,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        errors="replace",
        start_new_session=True,
        check=False,
    )
    if done.returncode != 0:
        detail = "\n".join((done.stderr or done.stdout).strip().splitlines()[-15:])
        raise HelperError(f"{argv[0]} failed (exit code {done.returncode}).\n{detail}")
    return done.stdout


def _log(message: str) -> None:
    uid = os.environ.get("PKEXEC_UID", str(os.getuid()))
    uid = uid if uid.isdigit() else "?"
    line = f"uid={uid} {message}"
    syslog.openlog("whorl-helper", 0, syslog.LOG_AUTHPRIV)
    syslog.syslog(syslog.LOG_NOTICE, line)
    with open(STATE / "actions.log", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now(UTC).isoformat(timespec='seconds')} {line}\n")


def _recipe(sensor: str) -> catalog.Recipe:
    entry = catalog.load().get(sensor)
    recipe = entry.recipes.get("arch") if entry else None
    if recipe is None:
        raise HelperError("The catalog has no driver recipe for this sensor.")
    if not Path("/usr/bin/pacman").is_file():
        raise HelperError("Driver recipes need pacman (Arch-based distributions).")
    return recipe


# -- verbs --------------------------------------------------------------------------------


def do_pam(
    action: str, target: str, digest: str, paths: pam.Paths = pam.SYSTEM, settings: str = ""
) -> str:
    options = pam.Options.parse(settings) if action == "enable" else None
    change = pam.plan(action, target, paths, options)
    if change.digest != digest:
        raise HelperError("The file changed since you looked at it. Review the change again.")
    backup = pam.apply(change, paths)
    return f"{action} {change.service}: done. Backup: {backup}"


def do_deps(sensor: str) -> str:
    recipe = _recipe(sensor)
    # Only what is missing: naming installed packages could upgrade them on their own (a
    # partial upgrade) and would mark them as dependencies.
    check = subprocess.run(
        ["pacman", "-T", "--", *recipe.build_deps],
        env=ENV,
        capture_output=True,
        text=True,
        check=False,
    )
    missing = [d for d in recipe.build_deps if d in check.stdout.split()]
    if check.returncode not in (0, 127):
        raise HelperError("pacman could not check the build tools.")
    if missing:
        _run(["pacman", "-S", "--needed", "--noconfirm", "--asdeps", "--", *missing])
    return "Build tools installed."


def receive_package(src: BinaryIO, sha256: str, dest: Path) -> None:
    """Copy the package into a root-owned file, accepting only the announced content."""
    digest, size = hashlib.sha256(), 0
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as out:
            while chunk := src.read(1 << 20):
                size += len(chunk)
                if size > MAX_PACKAGE:
                    raise HelperError("The package is implausibly large.")
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != sha256:
            raise HelperError("The package does not match its checksum.")
    except BaseException:
        dest.unlink(missing_ok=True)
        raise


def do_install(sensor: str, sha256: str) -> str:
    recipe = _recipe(sensor)
    if not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise HelperError("Invalid checksum.")
    folder = STATE / "packages"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    incoming = folder / "incoming.pkg.tar"
    receive_package(sys.stdin.buffer, sha256, incoming)
    try:
        name = _run(["pacman", "-Qpq", "--", str(incoming)]).strip()
        if name != recipe.package:
            raise HelperError(f"Expected package {recipe.package}, got {name!r}.")
        # The recipe has no install script; one that appears would run as root.
        if ".INSTALL" in _run(["bsdtar", "-tf", str(incoming)]).split():
            raise HelperError("The package contains an unexpected install script.")
        try:
            _run(["pacman", "-U", "--noconfirm", *ASK_CONFLICT, "--", str(incoming)])
        except HelperError as exc:
            raise HelperError(
                f"{exc}\nYour password still works. If the reader stopped working, run: "
                "whorl driver restore"
            ) from exc
        # Kept for a manual reinstall; replaced only once the new one is really installed.
        os.replace(incoming, folder / f"{recipe.package}.pkg.tar")
    finally:
        incoming.unlink(missing_ok=True)
    _restart_fprintd()
    return f"Installed {recipe.package} (replaces {recipe.replaces})."


def do_restore(sensor: str) -> str:
    recipe = _recipe(sensor)
    _run(["pacman", "-S", "--noconfirm", *ASK_CONFLICT, "--", recipe.replaces])
    _restart_fprintd()
    return f"Restored the distribution package {recipe.replaces}."


def _restart_fprintd() -> None:
    # fprintd is started on demand; stopping it makes the next use load the new library.
    subprocess.run(["systemctl", "stop", "fprintd.service"], env=ENV, check=False)


VERBS: dict[str, tuple[int, Callable[..., str]]] = {
    "enable": (3, lambda place, s, digest: do_pam("enable", place, digest, settings=s)),
    "disable": (2, lambda *a: do_pam("disable", *a)),
    "rollback": (2, lambda *a: do_pam("rollback", *a)),
    "build-tools": (1, do_deps),
    "install-driver": (2, do_install),
    "restore-driver": (1, do_restore),
}


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    count, verb = VERBS.get(args[0] if args else "", (-1, None))
    if verb is None or len(args) != 1 + count:
        print("whorl-helper: invalid request", file=sys.stderr)
        return 2
    if os.geteuid() != 0:
        print("whorl-helper: must run as root", file=sys.stderr)
        return 2
    os.umask(0o022)
    for sig in (signal.SIGINT, signal.SIGHUP, signal.SIGPIPE):
        signal.signal(sig, signal.SIG_IGN)  # finish or fail cleanly, never stop half way
    what = " ".join(ascii(a)[1:-1] for a in args)
    try:
        STATE.mkdir(mode=0o755, parents=True, exist_ok=True)
        with open(STATE / "lock", "w", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            _log(f"start: {what}")
            try:
                message = verb(*args[1:])
            except Exception as exc:
                _log(f"failed: {what}: {exc}")
                raise
            _log(f"done: {what}")
    except (HelperError, pam.PamError, catalog.CatalogError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(message)
    return 0


if __name__ == "__main__":
    sys.exit(main())
