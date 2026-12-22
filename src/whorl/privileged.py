"""Unprivileged side of the helper: start it through pkexec and explain failures."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

# Fixed on purpose: running a helper from a checkout or a venv would let any program of the
# user change code that then runs as root.
HELPER = Path("/usr/lib/whorl/whorl-helper")
MISSING = (
    "The privileged helper is not installed. Install the whorl package "
    "(packaging/arch in the repository) to change system settings."
)


class PrivilegedError(RuntimeError):
    """The privileged action did not happen. The message is fit for the user."""


def available() -> bool:
    return os.geteuid() == 0 or HELPER.is_file()


def call(args: Sequence[str], stdin_file: Path | None = None) -> str:
    """Run one helper verb and return its message."""
    if not available():
        raise PrivilegedError(MISSING)
    if os.geteuid() == 0:
        # Already root (recovery shell, no polkit agent): same verbs, same checks.
        argv = [sys.executable, "-P", "-m", "whorl.helper", *args]
    else:
        argv = ["pkexec", str(HELPER), *args]
    try:
        if stdin_file:
            with open(stdin_file, "rb") as src:
                done = subprocess.run(argv, stdin=src, capture_output=True, check=False)
        else:
            done = subprocess.run(argv, capture_output=True, check=False)
    except FileNotFoundError:
        raise PrivilegedError("pkexec was not found. Install polkit.") from None
    out = done.stdout.decode(errors="replace").strip()
    err = done.stderr.decode(errors="replace").strip()
    if done.returncode == 0:
        return out
    if done.returncode == 126:
        raise PrivilegedError("Authorization was cancelled. Nothing was changed.")
    if done.returncode == 127:
        raise PrivilegedError("Authorization failed. Nothing was changed.")
    raise PrivilegedError(err or out or f"The helper failed (exit code {done.returncode}).")
