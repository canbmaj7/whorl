"""Sensor catalog: loads ``sensors.yaml`` and answers "what do we know about this id?"."""

from __future__ import annotations

from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

STATUSES = ("supported", "community", "unsupported")
RISK_FLAGS = ("writes_key", "replaces_system_package", "firmware_flash")


class CatalogError(ValueError):
    """The catalog file is malformed."""


@dataclass(frozen=True)
class Source:
    label: str
    url: str


@dataclass(frozen=True)
class Entry:
    id: str
    name: str
    status: str
    driver: str | None = None
    sources: tuple[Source, ...] = ()
    risk: dict[str, bool] = field(default_factory=dict)
    notes: str = ""
    tested_on: tuple[dict[str, Any], ...] = ()
    last_verified: str = ""


def default_path() -> Path:
    """Packaged copy first, then the repository checkout (development)."""
    packaged = resources.files("whorl") / "data" / "sensors.yaml"
    if packaged.is_file():
        return Path(str(packaged))
    return Path(__file__).resolve().parents[2] / "data" / "sensors.yaml"


def parse(text: str) -> dict[str, Entry]:
    raw = yaml.safe_load(text) or []
    if not isinstance(raw, list):
        raise CatalogError("catalog root must be a list")
    entries: dict[str, Entry] = {}
    for i, item in enumerate(raw):
        where = f"entry #{i + 1}"
        if not isinstance(item, dict):
            raise CatalogError(f"{where}: must be a mapping")
        for key in ("id", "name", "status"):
            if key not in item:
                raise CatalogError(f"{where}: missing '{key}'")
        sid = str(item["id"]).lower()
        if item["status"] not in STATUSES:
            raise CatalogError(f"{sid}: status must be one of {STATUSES}")
        risk = {k: bool(v) for k, v in (item.get("risk") or {}).items()}
        unknown = set(risk) - set(RISK_FLAGS)
        if unknown:
            raise CatalogError(f"{sid}: unknown risk flags {sorted(unknown)}")
        if risk.get("firmware_flash"):
            raise CatalogError(f"{sid}: firmware_flash entries are rejected")
        if item["status"] == "community" and not risk:
            raise CatalogError(f"{sid}: community entries must state risk flags")
        if sid in entries:
            raise CatalogError(f"{sid}: duplicate id")
        entries[sid] = Entry(
            id=sid,
            name=str(item["name"]),
            status=item["status"],
            driver=item.get("driver"),
            sources=tuple(Source(s["label"], s["url"]) for s in item.get("sources") or []),
            risk=risk,
            notes=" ".join(str(item.get("notes", "")).split()),
            tested_on=tuple(item.get("tested_on") or ()),
            last_verified=str(item.get("last_verified", "")),
        )
    return entries


def load(path: Path | None = None) -> dict[str, Entry]:
    return parse((path or default_path()).read_text(encoding="utf-8"))
