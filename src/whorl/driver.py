"""Build and install a community driver from a pinned catalog recipe.

Building happens as the normal user in the cache directory. Only the finished package is
handed to the helper. Nothing here writes to the sensor.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import signal
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Event, Thread

from whorl import catalog, privileged
from whorl.catalog import Entry, Recipe

BRANCH = "whorl-pinned"
# Parallel builds of libfprint crashed a 7 GB laptop, so stay at two CPUs.
BUILD_CPUS = 2
Output = Callable[[str], None]


class DriverError(RuntimeError):
    """Building or installing failed. The message is fit for the user."""


@dataclass(frozen=True)
class Step:
    title: str
    argv: tuple[str, ...]
    cwd: Path
    env: dict[str, str]


def read_os_release(path: Path = Path("/etc/os-release")) -> dict[str, str]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    pairs = (line.split("=", 1) for line in text.splitlines() if "=" in line)
    return {k: v.strip().strip("\"'") for k, v in pairs}


def distro_family(os_release: Path = Path("/etc/os-release")) -> str:
    """``arch`` for Arch and derivatives, else the plain distribution id."""
    data = read_os_release(os_release)
    ids = [data.get("ID", ""), *data.get("ID_LIKE", "").split()]
    return "arch" if "arch" in ids else ids[0]


def recipe_for(entry: Entry | None, family: str | None = None) -> Recipe | None:
    if entry is None:
        return None
    return entry.recipes.get(distro_family() if family is None else family)


def is_installed(recipe: Recipe) -> bool:
    if not shutil.which("pacman"):
        return False
    done = subprocess.run(["pacman", "-Qq", recipe.package], capture_output=True, check=False)
    return done.returncode == 0 and done.stdout.decode().strip() == recipe.package


def missing_deps(recipe: Recipe) -> list[str]:
    done = subprocess.run(
        ["pacman", "-T", *recipe.build_deps], capture_output=True, text=True, check=False
    )
    return done.stdout.split()


def describe(entry: Entry, recipe: Recipe) -> list[str]:
    """What installing does, in plain sentences. Shown before asking for consent."""
    lines = [
        f"Download the driver source: {recipe.source_url} at commit {recipe.source_commit[:12]}.",
        f"Download the build recipe: {recipe.packaging_url} at commit "
        f"{recipe.packaging_commit[:12]}.",
        *(
            [f"Apply the fixes that Whorl ships for this driver: {len(recipe.patches)}."]
            if recipe.patches
            else []
        ),
        "Build it on this computer as your user. This takes a few minutes.",
        f"Install {recipe.package}. It REPLACES the system package {recipe.replaces}; "
        f"you can go back to {recipe.replaces} at any time.",
    ]
    if entry.risk.get("writes_key"):
        lines.append(
            "Installing does not write to the sensor. If the sensor already holds an unknown "
            "pairing key, the driver cannot use it until you overwrite that key yourself, "
            "which is irreversible. Whorl never does that for you."
        )
    return lines


def cache_dir(entry: Entry) -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "whorl" / "build" / entry.id.replace(":", "-")


def build_steps(recipe: Recipe, work: Path) -> list[Step]:
    src, pkg = work / "source", work / "packaging"
    git_env = {"GIT_TERMINAL_PROMPT": "0"}

    def checkout(title: str, url: str, commit: str, into: Path) -> list[Step]:
        git = ("git", "-C", str(into))
        select = (*git, "checkout", "-B", BRANCH, commit)
        return [
            Step(title, ("git", "clone", "--no-checkout", "--", url, str(into)), work, git_env),
            # Asking for the commit itself also works after the branch was force-pushed.
            Step("Fetching pinned commit", (*git, "fetch", "origin", commit), work, git_env),
            Step("Selecting pinned commit", select, work, git_env),
        ]

    git = ("git", "-C", str(src), "-c", "user.name=whorl", "-c", "user.email=whorl@localhost")
    git += ("-c", "commit.gpgSign=false", "-c", "core.hooksPath=/dev/null")
    files = [str(catalog.patch_path(name)) for name in recipe.patches]
    fixes = [
        Step("Applying fixes", (*git, "apply", "--index", "--", *files), work, git_env),
        # makepkg builds the branch, so the fixes have to be committed.
        Step("Recording fixes", (*git, "commit", "-q", "-m", "Whorl fixes"), work, git_env),
    ]
    if not files:
        fixes = []

    make_env = {
        recipe.env_repo: src.as_uri(),
        recipe.env_branch: BRANCH,
        "SRCDEST": str(work / "srcdest"),
        "PKGDEST": str(work / "out"),
        "BUILDDIR": str(work / "build"),
    }
    cpus = ",".join(str(c) for c in sorted(os.sched_getaffinity(0))[:BUILD_CPUS])
    make = ("taskset", "-c", cpus, "makepkg", "--force", "--noconfirm", "--nosign")
    return [
        *checkout("Downloading driver source", recipe.source_url, recipe.source_commit, src),
        *fixes,
        *checkout("Downloading recipe", recipe.packaging_url, recipe.packaging_commit, pkg),
        Step("Building the package", make, pkg / recipe.packaging_path, make_env),
    ]


def _run_step(step: Step, output: Output, cancel: Event) -> None:
    output(f"== {step.title}")
    try:
        proc = subprocess.Popen(
            step.argv,
            cwd=step.cwd,
            env={**os.environ, **step.env},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            start_new_session=True,
        )
    except OSError as exc:
        raise DriverError(f"{step.title}: {exc}") from exc
    assert proc.stdout is not None
    done = Event()

    def watch() -> None:
        while not done.wait(0.3):
            if cancel.is_set():
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                return

    watcher = Thread(target=watch, daemon=True)
    watcher.start()
    try:
        for line in proc.stdout:
            output(line.rstrip())
        code = proc.wait()
    finally:
        done.set()
        watcher.join()
    if cancel.is_set():
        raise DriverError("Cancelled. Nothing was installed.")
    if code != 0:
        raise DriverError(f"{step.title} failed (exit code {code}). See the log above.")


def find_package(recipe: Recipe, out: Path) -> Path:
    """The built package by name; makepkg may also have made a -debug package."""
    for path in sorted(out.glob("*.pkg.tar*")):
        if path.suffix == ".sig":
            continue
        done = subprocess.run(
            ["pacman", "-Qpq", "--", str(path)], capture_output=True, text=True, check=False
        )
        if done.stdout.strip() == recipe.package:
            return path
    raise DriverError("The build finished but produced no usable package.")


def build(entry: Entry, recipe: Recipe, output: Output, cancel: Event | None = None) -> Path:
    """Build from scratch and return the package file."""
    cancel = cancel or Event()
    if os.geteuid() == 0:
        raise DriverError("Build drivers as your normal user, not as root.")
    work = cache_dir(entry)
    if work.exists():
        shutil.rmtree(work)
    for sub in ("srcdest", "out", "build"):
        (work / sub).mkdir(parents=True)
    for step in build_steps(recipe, work):
        _run_step(step, output, cancel)
    return find_package(recipe, work / "out")


def install(entry: Entry, recipe: Recipe, output: Output, cancel: Event | None = None) -> str:
    """Dependencies, build, install. The caller must have obtained consent."""
    if not privileged.available():
        raise DriverError(privileged.MISSING)  # say so before a long build
    missing = missing_deps(recipe)
    if missing:
        output(f"== Installing build tools: {', '.join(missing)}")
        output(privileged.call(["build-tools", entry.id]))
    package = build(entry, recipe, output, cancel)
    sha256 = hashlib.sha256(package.read_bytes()).hexdigest()
    output(f"== Installing {package.name}")
    return privileged.call(["install-driver", entry.id, sha256], stdin_file=package)


def restore(entry: Entry) -> str:
    return privileged.call(["restore-driver", entry.id])
