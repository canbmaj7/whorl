"""Which fprintd entries hold the sides of a finger.

A template that mixes the natural touch with far parts of the finger matches worse, so the sides
are a second fingerprint. fprintd only knows the ten finger names, so it is stored under one that
is free. This file remembers names only, never fingerprint data.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from pathlib import Path

from whorl.gui.texts import FINGERS

# The least used fingers first.
SLOTS = [
    f"{h}-{f}-finger" for f in ("little", "ring", "middle", "index") for h in ("left", "right")
]
SLOTS += ["left-thumb", "right-thumb"]


def default_path(name: str = "sides.json") -> Path:
    base = os.environ.get("XDG_CONFIG_HOME", "")
    return (Path(base) if base.startswith("/") else Path.home() / ".config") / "whorl" / name


def free_slot(enrolled: Iterable[str], finger: str) -> str:
    """An unused name; fprintd would delete the old fingerprint of a used one."""
    used = {*enrolled, finger}
    return next((slot for slot in SLOTS if slot not in used), "")


class Edges:
    """Entry name -> finger. Without a path it is kept in memory."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path
        self._slots: dict[str, str] = {}
        try:
            data = json.loads(path.read_text(encoding="utf-8")) if path else {}
        except (OSError, ValueError):
            data = {}
        if isinstance(data, dict):
            self._slots = {
                s: f for s, f in data.items() if s in FINGERS and f in FINGERS and s != f
            }

    def active(self, enrolled: Iterable[str]) -> dict[str, str]:
        """Entries whose two fingerprints both exist."""
        have = set(enrolled)
        return {s: f for s, f in self._slots.items() if s in have and f in have}

    def add(self, slot: str, finger: str) -> None:
        self._slots[slot] = finger
        self._save()

    def forget(self, *fingers: str) -> None:
        kept = {s: f for s, f in self._slots.items() if s not in fingers and f not in fingers}
        if kept != self._slots:
            self._slots = kept
            self._save()

    def _save(self) -> None:
        if not self._path:
            return
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(json.dumps(self._slots, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass  # the fingerprint works anyway, it is only shown under the other name
