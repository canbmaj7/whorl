"""Interface language: follows the system, English when there is no translation.

A language is one JSON file in ``i18n/``: the English text and its translation. There is no
compile step. QML asks through ``qsTr``; ``message`` translates finished sentences that come from
the core library or the helper, which stay English there (terminal, logs, code that compares).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QLocale, QTranslator

FOLDER = Path(__file__).resolve().parent / "i18n"

_texts: dict[str, str] = {}
_templates: list[tuple[re.Pattern[str], str]] = []


def available() -> list[str]:
    return sorted(path.stem for path in FOLDER.glob("*.json"))


def pick(wanted: Iterable[str], have: Iterable[str]) -> str:
    """First wanted language there is a file for; "" means English."""
    have = {name.replace("_", "-").lower(): name for name in have}
    for tag in wanted:
        parts = tag.replace("_", "-").lower().split("-")
        if parts[0] in ("en", "c"):
            return ""
        # "pt-Latn-BR" matches "pt_BR"; any Portuguese is better served by it than by English.
        for name in (f"{parts[0]}-{parts[-1]}", parts[0]):
            if name in have:
                return have[name]
        for name, original in sorted(have.items()):
            if name.startswith(f"{parts[0]}-"):
                return original
    return ""


def _pattern(template: str) -> re.Pattern[str]:
    return re.compile("(.+?)".join(re.escape(p) for p in template.split("{}")), re.S)


def use(texts: Mapping[str, str]) -> None:
    """Make these translations current. An empty mapping is English."""
    _texts.clear()
    _texts.update(texts)
    found = [(key, text) for key, text in texts.items() if "{}" in key]
    # The most specific template first: the one with the most fixed text.
    found.sort(key=lambda item: -len(item[0].replace("{}", "")))
    _templates[:] = [(_pattern(key), text) for key, text in found]


def load(language: str) -> dict[str, str]:
    if not language:
        return {}
    return json.loads((FOLDER / f"{language}.json").read_text(encoding="utf-8"))


def message(text: str) -> str:
    """Translate a finished sentence, also when values were already filled in."""
    if not text or not _texts:
        return text
    if text in _texts:
        return _texts[text]
    for pattern, translation in _templates:
        if match := pattern.fullmatch(text):
            return translation.format(*(message(value) for value in match.groups()))
    return text


class Translator(QTranslator):
    """Serves ``qsTr`` from the current translations."""

    def isEmpty(self) -> bool:
        return not _texts

    def translate(self, _context, source, _disambiguation=None, _n=-1):
        return _texts.get(source)  # None: Qt falls back to the source text


_translator: Translator | None = None


def install(app: QCoreApplication, language: str | None = None) -> str:
    """Set the language, by default the system's. Returns the one in use, "" for English."""
    global _translator
    uninstall(app)
    if language is None:
        language = pick(QLocale.system().uiLanguages(), available())
    use(load(language))
    if language:
        _translator = Translator()  # Qt does not keep it alive
        app.installTranslator(_translator)
    return language


def uninstall(app: QCoreApplication) -> None:
    """Back to English."""
    global _translator
    use({})
    if _translator is not None:
        app.removeTranslator(_translator)
        _translator = None
