"""Sensor catalog: loads ``sensors.yaml`` and answers "what do we know about this id?"."""

from __future__ import annotations

import re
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
class Recipe:
    """How to build a driver package on one distribution family, pinned to commits."""

    package: str
    replaces: str
    source_url: str
    source_commit: str
    packaging_url: str
    packaging_commit: str
    packaging_path: str
    env_repo: str
    env_branch: str
    build_deps: tuple[str, ...] = ()
    patches: tuple[str, ...] = ()  # names below data/patches, shipped with Whorl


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
    recipes: dict[str, Recipe] = field(default_factory=dict)
    retry_means_shift: bool = False
    matches_all_prints: bool = False


def default_path() -> Path:
    """Packaged copy first, then the repository checkout (development)."""
    packaged = resources.files("whorl") / "data" / "sensors.yaml"
    if packaged.is_file():
        return Path(str(packaged))
    return Path(__file__).resolve().parents[2] / "data" / "sensors.yaml"


def patch_path(name: str) -> Path:
    return default_path().parent / "patches" / name


_ID = r"[0-9a-f]{4}:[0-9a-f]{4}|acpi:[a-z0-9]{7,8}"
_PACKAGE = r"[a-z0-9@_+][a-z0-9@._+-]*"
_COMMIT = r"[0-9a-f]{40}"
_URL = r"https://[A-Za-z0-9./_~-]+"
_ENV = r"[A-Z][A-Z0-9_]*"
_PATCH = r"[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9-]*\.patch"
_SUBDIR = r"[A-Za-z0-9_][A-Za-z0-9_-]*(/[A-Za-z0-9_][A-Za-z0-9_-]*)*"


def _parse_recipe(raw: Any, where: str) -> Recipe:
    """Strict on purpose: these values end up in command lines, some of them as root."""

    def get(data: Any, key: str, pattern: str) -> str:
        value = data.get(key) if isinstance(data, dict) else None
        if not isinstance(value, str) or not re.fullmatch(pattern, value):
            raise CatalogError(f"{where}: recipe has a missing or invalid '{key}'")
        return value

    source = raw.get("source") if isinstance(raw, dict) else None
    packaging = raw.get("packaging") if isinstance(raw, dict) else None
    deps = (raw.get("build_deps") if isinstance(raw, dict) else None) or []
    if not isinstance(deps, list):
        raise CatalogError(f"{where}: build_deps must be a list")
    patches = (raw.get("patches") if isinstance(raw, dict) else None) or []
    if not isinstance(patches, list):
        raise CatalogError(f"{where}: patches must be a list")
    return Recipe(
        package=get(raw, "package", _PACKAGE),
        replaces=get(raw, "replaces", _PACKAGE),
        source_url=get(source, "url", _URL),
        source_commit=get(source, "commit", _COMMIT),
        packaging_url=get(packaging, "url", _URL),
        packaging_commit=get(packaging, "commit", _COMMIT),
        packaging_path=get(packaging, "path", _SUBDIR),
        env_repo=get(packaging, "env_repo", _ENV),
        env_branch=get(packaging, "env_branch", _ENV),
        build_deps=tuple(get({"build_deps": d}, "build_deps", _PACKAGE) for d in deps),
        patches=tuple(get({"patches": p}, "patches", _PATCH) for p in patches),
    )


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
        if not re.fullmatch(_ID, sid):
            raise CatalogError(f"{where}: id must look like 27c6:5125 or acpi:elan7001")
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
        recipes = {
            str(family): _parse_recipe(raw_recipe, f"{sid} ({family})")
            for family, raw_recipe in (item.get("recipes") or {}).items()
        }
        if recipes and not risk.get("replaces_system_package"):
            raise CatalogError(f"{sid}: a recipe replaces a system package; say so in risk")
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
            recipes=recipes,
            retry_means_shift=item.get("retry_means_shift") is True,
            matches_all_prints=item.get("matches_all_prints") is True,
        )
    return entries


def load(path: Path | None = None) -> dict[str, Entry]:
    return parse((path or default_path()).read_text(encoding="utf-8"))
