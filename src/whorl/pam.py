"""PAM manager: switch fingerprint login on or off for a fixed set of places.

Rules this module enforces (see docs/PLAN.md, section 5):

- Whorl only ever adds or removes *its own* marked block. A file where someone already wired
  up ``pam_fprintd`` by hand is reported as ``custom`` and never edited.
- The block uses ``sufficient`` and sits before the existing auth lines, which are left alone,
  so the password keeps working.
- Every write is preceded by a backup and can be rolled back.

Planning (``plan_*``) is read-only and works as a normal user. ``apply`` needs root and is
called by the helper only.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

BEGIN = "# BEGIN whorl"
END = "# END whorl"
CREATED = "(file created by whorl)"
RULE = "auth       sufficient   pam_fprintd.so max-tries=2 timeout=10"
KEEP_BACKUPS = 50

# libpam ignores leading blanks, so these must as well.
_AUTH_RE = re.compile(r"^\s*-?auth\s", re.I)
_INCLUDE_RE = re.compile(r"^\s*(?:-?auth\s+(?:include|substack)|@include)\s+(\S+)", re.I)
_MODULE_RE = re.compile(r"^\s*-?auth\s+(?:\[[^]]*\]|\S+)\s+(\S+)", re.I)
# A matching finger ends the auth stack, so everything after our block is skipped. That is
# only acceptable when the stack is nothing but the ordinary password check. Anything else
# (security keys, one-time codes, access rules) would silently stop being required.
PASSWORD_MODULES = frozenset(
    f"pam_{name}.so"
    for name in (
        "unix sss krb5 ldap winbind systemd_home faillock faildelay env permit deny cap "
        "gnome_keyring kwallet5"
    ).split()
)
_BACKUP_RE = re.compile(r"^(?P<service>[a-z0-9-]+)\.\d{8}T\d{12}Z$")


class PamError(RuntimeError):
    """The request cannot be carried out safely. The message is fit for the user."""


@dataclass(frozen=True)
class Place:
    id: str
    title: str
    detail: str
    services: tuple[str, ...]  # first one that exists is used
    managed: bool = True  # False: the desktop ships it, Whorl only reports it


PLACES = {
    p.id: p
    for p in (
        Place("sudo", "Terminal (sudo)", "Confirm sudo commands with a finger.", ("sudo",)),
        Place(
            "polkit",
            "System prompts (polkit)",
            "Authorization dialogs of desktop apps and pkexec.",
            ("polkit-1",),
        ),
        Place(
            "lockscreen",
            "Lock screen",
            "Unlock the session without typing.",
            ("kde-fingerprint", "gdm-fingerprint"),
            managed=False,
        ),
    )
}


@dataclass(frozen=True)
class Paths:
    """Filesystem locations; tests point ``root`` at a temporary directory."""

    root: Path = Path("/")

    @property
    def etc(self) -> Path:
        return self.root / "etc/pam.d"

    @property
    def vendor(self) -> Path:
        return self.root / "usr/lib/pam.d"

    @property
    def backups(self) -> Path:
        return self.root / "var/lib/whorl/backups/pam"

    def has_module(self) -> bool:
        dirs = ("usr/lib/security", "usr/lib64/security", "lib/security", "lib64/security")
        if any((self.root / d / "pam_fprintd.so").is_file() for d in dirs):
            return True
        return any((self.root / "usr/lib").glob("*/security/pam_fprintd.so"))  # Debian multiarch


SYSTEM = Paths()


@dataclass(frozen=True)
class Status:
    place: Place
    state: str  # on | off | custom | builtin | unavailable
    note: str = ""


@dataclass(frozen=True)
class Change:
    """One planned file change. ``None`` means the file does not exist in /etc/pam.d."""

    service: str
    action: str
    before: str | None
    after: str | None
    base: str  # what is in effect now (the vendor file when /etc has none)
    result: str  # what will be in effect afterwards

    @property
    def digest(self) -> str:
        """Ties an approval to exactly this change: the helper recomputes and compares it."""
        blob = json.dumps([self.service, self.action, self.before, self.after])
        return hashlib.sha256(blob.encode()).hexdigest()

    def diff(self) -> str:
        path = f"/etc/pam.d/{self.service}"
        lines = difflib.unified_diff(
            self.base.splitlines(), self.result.splitlines(), path, f"{path} (new)", lineterm=""
        )
        return "\n".join(lines)


@dataclass(frozen=True)
class Backup:
    id: str
    service: str
    created: str
    reason: str
    existed: bool


# -- reading ------------------------------------------------------------------------------


def _read(path: Path) -> str | None:
    if path.is_symlink():
        raise PamError(f"{path} is a symbolic link managed by another tool; not touching it.")
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as exc:
        raise PamError(f"Cannot read {path}: {exc}") from exc


def _strip_block(text: str) -> tuple[str, bool]:
    """Remove Whorl's block. Returns the rest and whether there was a block."""
    lines = text.splitlines(keepends=True)
    begins = [i for i, line in enumerate(lines) if line.startswith(BEGIN)]
    ends = [i for i, line in enumerate(lines) if line.startswith(END)]
    if not begins and not ends:
        return text, False
    if len(begins) != 1 or len(ends) != 1 or ends[0] < begins[0]:
        raise PamError("The Whorl markers in this file are damaged. Fix or roll back the file.")
    inside = [line.strip() for line in lines[begins[0] + 1 : ends[0]]]
    if inside != [RULE]:
        raise PamError("The lines between the Whorl markers were edited by hand.")
    return "".join(lines[: begins[0]] + lines[ends[0] + 1 :]), True


def _auth_modules(text: str, paths: Paths, seen: frozenset[str] = frozenset()) -> list[str]:
    """Module names of the auth stack, following includes. Refuses what it cannot follow."""
    modules: list[str] = []
    for line in text.replace("\\\n", " ").splitlines():
        line = line.split("#", 1)[0]
        if include := _INCLUDE_RE.match(line):
            name = include.group(1)
            if name in seen:
                continue
            if "/" in name:
                raise PamError(f"This file includes {name}, which Whorl cannot check.")
            for folder in (paths.etc, paths.vendor):
                try:
                    included = (folder / name).read_text(encoding="utf-8", errors="replace")
                except FileNotFoundError:
                    continue
                except OSError as exc:
                    raise PamError(f"Cannot check the included file {name}: {exc}") from exc
                modules += _auth_modules(included, paths, seen | {name})
                break
            else:
                raise PamError(f"The included file {name} does not exist.")
        elif _AUTH_RE.match(line):
            module = _MODULE_RE.match(line)
            if not module:
                raise PamError(f"Cannot understand this rule: {line.strip()}")
            modules.append(module.group(1).rsplit("/", 1)[-1])
    return modules


def _place(place_id: str) -> Place:
    try:
        return PLACES[place_id]
    except KeyError:
        raise PamError(f"Unknown place: {place_id}") from None


def status(place_id: str, paths: Paths = SYSTEM) -> Status:
    place = _place(place_id)
    if not paths.has_module():
        return Status(place, "unavailable", "pam_fprintd is missing. Install the fprintd package.")
    try:
        for service in place.services:
            text = _read(paths.etc / service)
            if text is None:
                text = _read(paths.vendor / service)
            if text is None:
                continue
            rest, ours = _strip_block(text)
            if ours:
                return Status(place, "on", "Managed by Whorl.")
            modules = _auth_modules(rest, paths)
            if "pam_fprintd.so" in modules:
                if not place.managed:
                    return Status(
                        place,
                        "builtin",
                        "Your desktop does this by itself for enrolled fingers. "
                        "There is no switch.",
                    )
                return Status(
                    place,
                    "custom",
                    "This settings file was edited by hand, so Whorl leaves it alone.",
                )
            if place.managed:
                extra = sorted(set(modules) - PASSWORD_MODULES)
                if extra:
                    raise PamError(
                        f"This also requires {', '.join(extra)}. A fingerprint would bypass that, "
                        "so Whorl does not offer it here."
                    )
                if "\\\n" in text:
                    raise PamError("This file has rules split over several lines; not editing it.")
                return Status(place, "off")
    except PamError as exc:
        return Status(place, "unavailable", str(exc))
    if not place.managed:
        return Status(place, "unavailable", "Your lock screen has no fingerprint service.")
    return Status(place, "unavailable", "This program is not installed.")


def all_status(paths: Paths = SYSTEM) -> list[Status]:
    return [status(p, paths) for p in PLACES]


# -- planning -----------------------------------------------------------------------------


def _password_path_ok(text: str) -> bool:
    """The stack must keep at least one auth rule besides ours."""
    rest, _ = _strip_block(text)
    return any(_AUTH_RE.match(x) or _INCLUDE_RE.match(x) for x in rest.splitlines())


def _insert_block(text: str, created: bool) -> str:
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    for i, line in enumerate(lines):
        # Before every other auth rule: counted jumps only look forward, so none can hit us.
        if not (_AUTH_RE.match(line) or _INCLUDE_RE.match(line)):
            continue
        begin = f"{BEGIN} {CREATED}" if created else BEGIN
        block = [f"{begin}\n", f"{RULE}\n", f"{END}\n"]
        return "".join(lines[:i] + block + lines[i:])
    raise PamError("No auth rule found in this file; refusing to edit it.")


def plan_enable(place_id: str, paths: Paths = SYSTEM) -> Change:
    place, current = _place(place_id), status(place_id, paths)
    if current.state != "off":
        raise PamError(current.note or "Fingerprint login cannot be switched on here.")
    service = place.services[0]
    before = _read(paths.etc / service)
    base = before if before is not None else _read(paths.vendor / service)
    assert base is not None  # status() said "off", so one of them exists
    after = _insert_block(base, created=before is None)
    return Change(service, "enable", before, after, base, after)


def plan_disable(place_id: str, paths: Paths = SYSTEM) -> Change:
    place, current = _place(place_id), status(place_id, paths)
    if current.state != "on":
        raise PamError(current.note or "Fingerprint login is not switched on here.")
    service = place.services[0]
    before = _read(paths.etc / service)
    if before is None:
        raise PamError("The Whorl block is not in /etc/pam.d; refusing to edit it.")
    rest, _ = _strip_block(before)
    vendor = _read(paths.vendor / service)
    # We created the file and nobody changed it since: drop it so package updates apply again.
    after = None if f"{BEGIN} {CREATED}" in before and rest == vendor else rest
    return Change(service, "disable", before, after, before, rest)


def list_backups(paths: Paths = SYSTEM) -> list[Backup]:
    """Newest first."""
    found = []
    for meta in paths.backups.glob("*.json"):
        if not _BACKUP_RE.match(meta.stem):
            continue
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
            found.append(
                Backup(
                    meta.stem,
                    str(data["service"]),
                    str(data["created"]),
                    str(data["reason"]),
                    bool(data["existed"]),
                )
            )
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return sorted(found, key=lambda b: b.id.split(".")[1], reverse=True)


def plan_rollback(backup_id: str, paths: Paths = SYSTEM) -> Change:
    managed = {s for p in PLACES.values() if p.managed for s in p.services}
    m = _BACKUP_RE.match(backup_id)
    if not m or m["service"] not in managed:
        raise PamError(f"Not a valid backup id: {backup_id}")
    service = m["service"]
    backup = next((b for b in list_backups(paths) if b.id == backup_id), None)
    if backup is None or backup.service != service:
        raise PamError(f"No such backup: {backup_id}")
    vendor = _read(paths.vendor / service)
    before = _read(paths.etc / service)
    after = _read(paths.backups / f"{backup_id}.pam") if backup.existed else None
    if backup.existed and after is None:
        raise PamError("The backup file is missing.")
    result = after if after is not None else vendor
    if result is None:
        raise PamError("Rolling back would leave no PAM file for this service; refusing.")
    if before == after:
        raise PamError("The current file is already identical to this backup.")
    return Change(service, "rollback", before, after, before or vendor or "", result)


def plan(action: str, target: str, paths: Paths = SYSTEM) -> Change:
    planners = {"enable": plan_enable, "disable": plan_disable, "rollback": plan_rollback}
    if action not in planners:
        raise PamError(f"Unknown action: {action}")
    return planners[action](target, paths)


# -- writing (root only) ------------------------------------------------------------------


def _write_atomic(path: Path, text: str, mode: int = 0o644) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.whorl-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    dirfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dirfd)
    finally:
        os.close(dirfd)


def _put(path: Path, text: str | None) -> None:
    if text is None:
        path.unlink(missing_ok=True)
    else:
        mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
        _write_atomic(path, text, mode)


def _backup(change: Change, paths: Paths) -> str:
    paths.backups.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)
    backup_id = f"{change.service}.{now:%Y%m%dT%H%M%S%f}Z"
    if change.before is not None:
        mode = (paths.etc / change.service).stat().st_mode & 0o777
        _write_atomic(paths.backups / f"{backup_id}.pam", change.before, mode)
    meta = {
        "service": change.service,
        "created": now.isoformat(timespec="seconds"),
        "reason": f"before {change.action}",
        "existed": change.before is not None,
    }
    _write_atomic(paths.backups / f"{backup_id}.json", json.dumps(meta, indent=2) + "\n")
    mine = [b for b in list_backups(paths) if b.service == change.service]
    for old in mine[KEEP_BACKUPS:]:
        (paths.backups / f"{old.id}.json").unlink(missing_ok=True)
        (paths.backups / f"{old.id}.pam").unlink(missing_ok=True)
    return backup_id


def apply(change: Change, paths: Paths = SYSTEM) -> str:
    """Back up, write, verify. Returns the backup id. Restores the old file on any failure."""
    if not _password_path_ok(change.result):
        raise PamError("The result would have no password rule left; refusing.")
    path = paths.etc / change.service
    if _read(path) != change.before:
        raise PamError(f"{path} changed in the meantime. Look at the change again.")
    backup_id = _backup(change, paths)
    try:
        paths.etc.mkdir(parents=True, exist_ok=True)
        _put(path, change.after)
        if _read(path) != change.after:
            raise PamError(f"{path} does not contain what was written.")
    except (OSError, PamError) as exc:
        _put(path, change.before)
        raise PamError(f"Writing failed, the previous file was restored: {exc}") from exc
    return backup_id
