"""Keep the translations complete.

    uv run --extra gui python tools/translations.py

Collects every text the interface can show, adds the missing ones to each language file as ``""``,
drops the ones no longer used, and writes the translated entries of the desktop and polkit files.
Values that are filled in later are ``{}`` (Python) or ``%1`` (QML) and must be kept.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src/whorl"
I18N = SRC / "gui/i18n"
DESKTOP = ROOT / "packaging/common/io.github.canbmaj7.whorl.desktop"
POLICY = ROOT / "packaging/common/io.github.canbmaj7.whorl.policy"
MODULES = ("pam", "detect", "driver", "privileged", "helper", "gui/backend", "gui/fprintd")
MODULES += ("gui/texts", "gui/guide", "gui/setup")
# Texts the rules in _python() cannot see: labels without punctuation, and parts of messages.
EXTRA = ["Terminal (sudo)", "System prompts (polkit)", "Lock screen", "Fingerprint reader"]
EXTRA += ["before enable", "before disable", "before rollback", "Deleting…"]
EXTRA += ["pkexec was not found. Install polkit.", "fprintd reported an internal error. ({})"]
EXTRA += ["{}\nYour password still works. If the reader stopped working, run: whorl driver restore"]
# Reads like a sentence but is a Qt signal signature.
SKIP = re.compile(r"\(QString")

_STRING = r'"(?:[^"\\]|\\.)*"'
_QSTR = re.compile(rf"qsTr\(({_STRING}(?:\s*\+\s*{_STRING})*)\)")
_SENTENCE = re.compile(r"^[A-Zf{].*( .*)?[.…)?}]$", re.S)


def _qml(path: Path) -> set[str]:
    calls = _QSTR.findall(path.read_text(encoding="utf-8"))
    return {"".join(json.loads(s) for s in re.findall(_STRING, call)) for call in calls}


def _python(path: Path) -> set[str]:
    """String literals and f-strings that read like a sentence, without docstrings."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    skip: set[int] = set()
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            skip.add(id(node.value))
        if isinstance(node, ast.JoinedStr):
            skip.update(id(part) for part in ast.walk(node) if part is not node)
        if id(node) in skip:
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            text = node.value
        elif isinstance(node, ast.JoinedStr):
            text = "".join(p.value if isinstance(p, ast.Constant) else "{}" for p in node.values)
        else:
            continue
        words = re.findall(r"[A-Za-z]{2,}", text.replace("{}", ""))
        if len(words) >= 2 and _SENTENCE.match(text) and not SKIP.search(text):
            found.add(text)
    return found


def policy_texts() -> list[str]:
    text = POLICY.read_text(encoding="utf-8")
    return re.findall(r"<(?:description|message)>(.*?)</", text)


def desktop_texts() -> dict[str, str]:
    text = DESKTOP.read_text(encoding="utf-8")
    return dict(re.findall(r"^(GenericName|Comment)=(.*)$", text, re.M))


def collect() -> list[str]:
    from whorl.gui import texts

    found = set(EXTRA) | set(policy_texts()) | set(desktop_texts().values())
    for table in (texts.FINGERS, texts.STATE_LABELS, texts.RISK_LABELS):
        found |= set(table.values())
    for path in (SRC / "gui/qml").glob("*.qml"):
        found |= _qml(path)
    for name in MODULES:
        found |= _python(SRC / f"{name}.py")
    for entry in yaml.safe_load((ROOT / "data/sensors.yaml").read_text(encoding="utf-8")):
        found.add(entry.get("notes", "").strip())
    return sorted(found - {""})


def languages() -> dict[str, dict[str, str]]:
    files = sorted(I18N.glob("*.json"))
    return {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in files}


def synced_policy(translations: dict[str, dict[str, str]]) -> str:
    text = re.sub(r"\n *<\w+ xml:lang=.*", "", POLICY.read_text(encoding="utf-8"))

    def add(match: re.Match[str]) -> str:
        indent, tag, source = match.groups()
        lines = [
            f'{indent}<{tag} xml:lang="{lang}">{texts[source]}</{tag}>'
            for lang, texts in translations.items()
            if texts.get(source)
        ]
        return "".join([match.group(0), *lines])

    return re.sub(r"(\n *)<(description|message)>(.*?)</\2>", add, text)


def synced_desktop(translations: dict[str, dict[str, str]]) -> str:
    text = re.sub(r"(GenericName|Comment)\[.*\n", "", DESKTOP.read_text(encoding="utf-8"))
    for key, source in desktop_texts().items():
        lines = [
            f"{key}[{lang}]={texts[source]}\n"
            for lang, texts in translations.items()
            if texts.get(source)
        ]
        text = text.replace(f"{key}={source}\n", "".join([f"{key}={source}\n", *lines]))
    return text


def main() -> None:
    sources = collect()
    for lang, texts in languages().items():
        full = {source: texts.get(source, "") for source in sources}
        path = I18N / f"{lang}.json"
        path.write_text(json.dumps(full, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{lang}: {sum(1 for t in full.values() if not t)} of {len(full)} missing")
    translations = languages()
    POLICY.write_text(synced_policy(translations), encoding="utf-8")
    DESKTOP.write_text(synced_desktop(translations), encoding="utf-8")


if __name__ == "__main__":
    main()
