"""Translations are complete, keep their placeholders, and reach the interface."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import translations  # noqa: E402

from whorl.gui import guide, i18n  # noqa: E402

LANGUAGES = i18n.available()


@pytest.fixture
def language():
    yield lambda name: i18n.use(i18n.load(name))
    i18n.use({})


def _placeholders(text: str) -> list[str]:
    return sorted(re.findall(r"\{\d*\}|%\d|\$\(command_line\)", text))


def test_turkish_is_there() -> None:
    assert "tr" in LANGUAGES


@pytest.mark.parametrize("name", LANGUAGES)
def test_language_is_complete(name: str) -> None:
    texts = i18n.load(name)
    assert list(texts) == translations.collect(), "run tools/translations.py"
    assert [key for key, text in texts.items() if not text.strip()] == []
    broken = [k for k, t in texts.items() if _placeholders(k) != _placeholders(t)]
    assert broken == []


def test_desktop_and_policy_files_are_in_sync() -> None:
    texts = translations.languages()
    hint = "run tools/translations.py"
    assert translations.synced_policy(texts) == translations.POLICY.read_text("utf-8"), hint
    assert translations.synced_desktop(texts) == translations.DESKTOP.read_text("utf-8"), hint


@pytest.mark.parametrize(
    ("wanted", "expected"),
    [
        (["tr-Latn-TR", "tr-TR", "tr"], "tr"),
        (["en-US", "en", "tr"], ""),  # English comes first: do not skip to Turkish
        (["ja-JP", "tr-TR"], "tr"),
        (["ja-JP"], ""),
        (["pt-Latn-PT", "pt"], "pt_BR"),
        (["C"], ""),
        ([], ""),
    ],
)
def test_pick(wanted: list[str], expected: str) -> None:
    assert i18n.pick(wanted, ["tr", "de", "pt_BR"]) == expected


def test_message_translates_filled_in_sentences(language) -> None:
    language("tr")
    assert i18n.message("Lock screen") == "Kilit ekranı"
    assert i18n.message("Left thumb was deleted.") == "Sol başparmak silindi."
    assert i18n.message("fprintd reported an internal error. (Open {x} failed)").endswith(
        "(Open {x} failed)"
    )
    assert i18n.message("enable sudo: done. Backup: sudo.1") == "enable sudo: tamam. Yedek: sudo.1"
    assert i18n.message("something new") == "something new"
    language("")
    assert i18n.message("Lock screen") == "Lock screen"


@pytest.mark.parametrize("stages", [0, 1, 3, 5, 8, 13, 20])
def test_guide_plan(stages: int) -> None:
    plan = [guide.area(stage, stages) for stage in range(stages)]
    assert set(plan) <= set(guide.AREAS)
    assert plan[:1] in ([], ["natural"])
    if stages >= 8:
        assert set(plan) == set(guide.AREAS)
        assert plan.count("natural") == max(plan.count(a) for a in guide.AREAS)
