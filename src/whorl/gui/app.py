"""Application entry point for the graphical interface."""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from whorl import __version__
from whorl.gui import i18n
from whorl.gui.backend import Backend
from whorl.gui.edges import default_path
from whorl.gui.setup import Setup


def qml_dir() -> Path:
    """The QML files ship inside the package."""
    return Path(__file__).resolve().parent / "qml"


def use_material_style() -> None:
    """Must run before the first QML engine is created."""
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Material")


def create_engine(backend: Backend, setup: Setup) -> QQmlApplicationEngine:
    """Load ``Main.qml`` with both context properties. Check ``rootObjects()``."""
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("backend", backend)
    engine.rootContext().setContextProperty("setup", setup)
    engine.load(QUrl.fromLocalFile(str(qml_dir() / "Main.qml")))
    return engine


def run(argv: Sequence[str] | None = None) -> int:
    use_material_style()
    app = QGuiApplication(list(argv) if argv is not None else sys.argv)
    app.setApplicationName("Whorl")
    app.setApplicationDisplayName("Whorl")
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("io.github.canbmaj7.whorl")
    i18n.install(app)
    backend, setup = Backend(), Setup(store=default_path("use.json"))
    # Whatever is going on when the window closes, the reader must not stay claimed.
    app.aboutToQuit.connect(backend.shutdown)
    app.aboutToQuit.connect(setup.shutdown)
    engine = create_engine(backend, setup)
    if not engine.rootObjects():
        return 1
    backend.refresh()
    setup.refresh()
    code = app.exec()
    del engine
    return code
