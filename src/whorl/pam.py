"""PAM manager: switch fingerprint login on or off for a fixed set of places.

Rules this module enforces (see docs/PLAN.md, section 5):

- Whorl only ever adds or removes *its own* marked block. A file where someone already wired
  up ``pam_fprintd`` by hand is reported as ``custom`` and never edited.
- The block sits before the existing auth lines, which are left alone. Only a matching finger
  ends the check; everything else continues to the password.
- The block is one of a fixed set (``block``). Anything else between the markers is refused.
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


MAX_TRIES = 5
WAITS = (5, 10, 30)  # seconds
FOREVER = 86400  # "until a finger is read"


class PamError(RuntimeError):
    """The request cannot be carried out safely. The message is fit for the user."""


@dataclass(frozen=True)
class Place:
    id: str
    title: str
    detail: str
    services: tuple[str, ...]  # first one that exists is used
    managed: bool = True  # False: the desktop ships it, Whorl only reports it
    # In a terminal Ctrl+C leads to the password. A dialog has no such way out, so an endless
    # wait there would lock the password out.
    waits: tuple[int, ...] = WAITS
    confirms: bool = False  # can say "Fingerprint matched"; a dialog just closes


PLACES = {
    p.id: p
    for p in (
        Place(
            "sudo",
            "Terminal (sudo)",
            "Confirm sudo commands with a finger.",
            ("sudo",),
            waits=(*WAITS, FOREVER),
            confirms=True,
        ),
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
class Options:
    """How a place asks for the finger. ``str()`` and ``parse`` are the form the helper takes."""

    tries: int = 2
    wait: int = 10
    messages: bool = False

    def __str__(self) -> str:
        return f"tries={self.tries},wait={self.wait},messages={'on' if self.messages else 'off'}"

    @classmethod
    def parse(cls, text: str) -> Options:
        m = re.fullmatch(r"tries=([0-9]),wait=([0-9]{1,5}),messages=(on|off)", text)
        if not m:
            raise PamError("Invalid fingerprint settings.")
        return cls(int(m[1]), int(m[2]), m[3] == "on")

    def check(self, place: Place) -> None:
        if not 1 <= self.tries <= MAX_TRIES or self.wait not in place.waits:
            raise PamError("These fingerprint settings are not possible here.")


def _rule(control: str, module: str) -> str:
    return f"auth       {control:<48} {module}"


def block(place: Place, options: Options) -> list[str]:
    """The lines between the markers."""
    options.check(place)
    if not options.messages:
        tries = f"max-tries={options.tries} timeout={options.wait}"
        return [f"auth       sufficient   pam_fprintd.so {tries}"]
    # One rule per touch, with the text in between. A jump counts the rules it skips.
    finger = f"pam_fprintd.so max-tries=1 timeout={options.wait}"
    # Never "optional": its success would count, and a stack whose password rules only ignore
    # failures would then accept a wrong finger followed by a wrong password.
    say = "pam_exec.so quiet stdout /usr/bin/echo"
    end = 2 * options.tries - 1  # rules for the touches and the texts between them
    after = 2 if place.confirms else 0  # rules that only a matching finger may reach
    lines = []
    for i in range(options.tries):
        here = 2 * i + 1
        left = options.tries - 1 - i
        success = f"success={end - here or 'ignore'}" if after else "success=done"
        if left:
            # No reader, no finger enrolled, or time is up: straight to the password.
            skip = end - here + after
            lines.append(_rule(f"[{success} authinfo_unavail={skip} default=ignore]", finger))
            noun = "attempt" if left == 1 else "attempts"
            lines.append(_rule("[default=ignore]", f"{say} {left} {noun} left"))
        else:
            # "default" also covers a module that cannot be loaded: it must never fall through.
            lines.append(_rule(f"[{success} default={after or 'ignore'}]", finger))
    if after:
        lines.append(_rule("[default=ignore]", f"{say} Fingerprint matched"))
        lines.append(_rule("sufficient", "pam_permit.so"))
    return lines


def _known_blocks() -> dict[tuple[str, ...], Options]:
    every = (
        (place, Options(tries, wait, messages))
        for place in PLACES.values()
        if place.managed
        for tries in range(1, MAX_TRIES + 1)
        for wait in place.waits
        for messages in (False, True)
    )
    return {tuple(block(place, options)): options for place, options in every}


_BLOCKS = _known_blocks()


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
    options: Options | None = None  # while Whorl's block is there


@dataclass(frozen=True)
class Change:
    """One planned file change. ``None`` means the file does not exist in /etc/pam.d."""

    service: str
    action: str
    before: str | None
    after: str | None
    base: str  # what is in effect now (the vendor file when /etc has none)
    result: str  # what will be in effect afterwards
    options: Options | None = None  # for "enable"

    def request(self, target: str) -> list[str]:
        """Arguments for the helper."""
        settings = [str(self.options)] if self.options else []
        return [self.action, target, *settings, self.digest]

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


def _strip_block(text: str) -> tuple[str, Options | None]:
    """Remove Whorl's block. Returns the rest and the settings of the block, if there was one."""
    lines = text.splitlines(keepends=True)
    begins = [i for i, line in enumerate(lines) if line.startswith(BEGIN)]
    ends = [i for i, line in enumerate(lines) if line.startswith(END)]
    if not begins and not ends:
        return text, None
    if len(begins) != 1 or len(ends) != 1 or ends[0] < begins[0]:
        raise PamError("The Whorl markers in this file are damaged. Fix or roll back the file.")
    options = _BLOCKS.get(tuple(line.strip() for line in lines[begins[0] + 1 : ends[0]]))
    if options is None:
        raise PamError("The lines between the Whorl markers were edited by hand.")
    return "".join(lines[: begins[0]] + lines[ends[0] + 1 :]), options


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


def _check_rest(rest: str, modules: list[str]) -> None:
    """Refuses a stack that a matching finger must not end."""
    extra = sorted(set(modules) - PASSWORD_MODULES)
    if extra:
        raise PamError(
            f"This also requires {', '.join(extra)}. A fingerprint would bypass that, "
            "so Whorl does not offer it here."
        )
    if "\\\n" in rest:
        raise PamError("This file has rules split over several lines; not editing it.")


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
                return Status(place, "on", "Managed by Whorl.", ours)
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
                _check_rest(rest, modules)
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


def _insert_block(text: str, created: bool, rules: list[str]) -> str:
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    for i, line in enumerate(lines):
        # Before every other auth rule: counted jumps only look forward, so none can hit us.
        if not (_AUTH_RE.match(line) or _INCLUDE_RE.match(line)):
            continue
        begin = f"{BEGIN} {CREATED}" if created else BEGIN
        block = [f"{begin}\n", *(f"{rule}\n" for rule in rules), f"{END}\n"]
        return "".join(lines[:i] + block + lines[i:])
    raise PamError("No auth rule found in this file; refusing to edit it.")


def plan_enable(place_id: str, paths: Paths = SYSTEM, options: Options | None = None) -> Change:
    """Switch it on, or change the settings where it is on already."""
    place, current = _place(place_id), status(place_id, paths)
    if current.state not in ("off", "on"):
        raise PamError(current.note or "Fingerprint login cannot be switched on here.")
    options = options or Options()
    rules = block(place, options)
    service = place.services[0]
    before = _read(paths.etc / service)
    base = before if before is not None else _read(paths.vendor / service)
    assert base is not None  # it is on or off, so one of them exists
    rest, created = base, before is None
    if current.options:
        if before is None:
            raise PamError("The Whorl block is not in /etc/pam.d; refusing to edit it.")
        if current.options == options:
            raise PamError("These settings are already in use.")
        rest, _ = _strip_block(base)
        created = f"{BEGIN} {CREATED}" in base
        # The file may have been edited since: the same conditions as for switching it on.
        _check_rest(rest, _auth_modules(rest, paths))
    after = _insert_block(rest, created, rules)
    if current.options and _around_block(after) != _around_block(base):
        raise PamError("Rules were added above the Whorl block; not editing this file.")
    return Change(service, "enable", before, after, base, after, options)


def _around_block(text: str) -> tuple[str, str]:
    head, _, tail = text.partition(BEGIN)
    return head, tail.partition(END)[2]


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


def plan(action: str, target: str, paths: Paths = SYSTEM, options: Options | None = None) -> Change:
    if action == "enable":
        return plan_enable(target, paths, options)
    planners = {"disable": plan_disable, "rollback": plan_rollback}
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
