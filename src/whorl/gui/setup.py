"""System changes offered by the GUI: PAM switches and driver installation.

Everything slow or blocking (pkexec prompts, builds) runs in a worker thread and reports back
through signals. Changes are always planned first and shown to the user; ``apply`` only sends
the plan that was shown.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from threading import Event, Thread
from typing import Any

from PySide6.QtCore import Property, QObject, Qt, Signal, Slot

from whorl import catalog, driver, pam, privileged
from whorl.gui.i18n import message as tr

LOG_LINES = 400
_ERRORS = (
    pam.PamError,
    driver.DriverError,
    privileged.PrivilegedError,
    catalog.CatalogError,
    OSError,
)


def _in_thread(job: Callable[[], None]) -> Thread:
    thread = Thread(target=job, daemon=True)
    thread.start()
    return thread


class Setup(QObject):
    """Exposed to QML as the ``setup`` context property."""

    placesChanged = Signal()
    previewChanged = Signal()
    stateChanged = Signal()
    logChanged = Signal()
    driverChanged = Signal()  # a driver was installed or removed: re-scan the readers
    _line = Signal(str)
    _done = Signal(str, str, str)  # kind, message, error

    def __init__(
        self,
        paths: pam.Paths = pam.SYSTEM,
        call: Callable[..., str] = privileged.call,
        run: Callable[[Callable[[], None]], Thread | None] = _in_thread,
        parent: QObject | None = None,
        store: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self._paths, self._call, self._run = paths, call, run
        self._store = store  # remembers the settings of a place that is switched off
        self._options = self._load_options()
        self._places: list[dict[str, Any]] = []
        self._backups: list[dict[str, Any]] = []
        self._change: pam.Change | None = None
        self._target = ""
        self._preview_error = ""
        self._job = ""  # "" | pam | install | restore
        self._message = ""
        self._error = ""
        self._log: list[str] = []
        self._cancel = Event()
        self._thread: Thread | None = None
        queued = Qt.ConnectionType.QueuedConnection
        self._line.connect(self._on_line, queued)
        self._done.connect(self._on_done, queued)

    # -- properties -----------------------------------------------------------------------

    places = Property("QVariantList", lambda self: self._places, notify=placesChanged)
    backups = Property("QVariantList", lambda self: self._backups, notify=placesChanged)
    diff = Property(
        str, lambda self: self._change.diff() if self._change else "", notify=previewChanged
    )
    previewAction = Property(
        str, lambda self: self._change.action if self._change else "", notify=previewChanged
    )
    previewIsSettings = Property(
        bool,
        lambda self: bool(self._change and self._change.options and pam.BEGIN in self._change.base),
        notify=previewChanged,
    )
    previewError = Property(str, lambda self: tr(self._preview_error), notify=previewChanged)
    busy = Property(bool, lambda self: self._job != "", notify=stateChanged)
    job = Property(str, lambda self: self._job, notify=stateChanged)
    message = Property(str, lambda self: tr(self._message), notify=stateChanged)
    error = Property(str, lambda self: tr(self._error), notify=stateChanged)
    log = Property(str, lambda self: "\n".join(self._log), notify=logChanged)
    helperMissing = Property(
        str,
        lambda self: "" if privileged.available() else tr(privileged.MISSING),
        notify=placesChanged,
    )

    # -- PAM ------------------------------------------------------------------------------

    @Slot()
    def refresh(self) -> None:
        statuses = pam.all_status(self._paths)
        self._remember({st.place.id: st.options for st in statuses if st.options})
        self._places = [
            {
                "id": st.place.id,
                "title": tr(st.place.title),
                "detail": tr(st.place.detail),
                "state": st.state,
                "note": tr(st.note),
                "waits": list(st.place.waits),
                **self._shown_options(st),
            }
            for st in statuses
        ]
        self._backups = [
            {"id": b.id, "service": b.service, "created": b.created, "reason": tr(b.reason)}
            for b in pam.list_backups(self._paths)[:5]
        ]
        self.placesChanged.emit()

    @Slot(str, str, result=bool)
    def preview(self, action: str, target: str) -> bool:
        """Plan a change so the dialog can show it. Reads only."""
        return self._plan(action, target, self._options.get(target))

    @Slot(str, int, int, bool, result=bool)
    def previewSettings(self, target: str, tries: int, wait: int, messages: bool) -> bool:
        """Plan other settings for a place that is switched on. Reads only."""
        return self._plan("enable", target, pam.Options(tries, wait, messages))

    def _plan(self, action: str, target: str, options: pam.Options | None) -> bool:
        self._change, self._target, self._preview_error = None, target, ""
        try:
            self._change = pam.plan(action, target, self._paths, options)
        except _ERRORS as exc:
            self._preview_error = str(exc)
        self.previewChanged.emit()
        return self._change is not None

    @Slot()
    def apply(self) -> None:
        """Carry out the change that was previewed, and only that one."""
        change, target = self._change, self._target
        if change is None:
            return
        self._start("pam", lambda: self._call(change.request(target)))

    def _shown_options(self, st: pam.Status) -> dict[str, Any]:
        options = st.options or self._options.get(st.place.id) or pam.Options()
        return {"tries": options.tries, "wait": options.wait, "messages": options.messages}

    def _load_options(self) -> dict[str, pam.Options]:
        found = {}
        try:
            data = json.loads(self._store.read_text(encoding="utf-8")) if self._store else {}
            for place, text in data.items():
                options = pam.Options.parse(text)
                options.check(pam.PLACES[place])
                found[place] = options
        except (OSError, ValueError, KeyError, TypeError, AttributeError, pam.PamError):
            pass  # only a convenience: the defaults are used instead
        return found

    def _remember(self, options: dict[str, pam.Options]) -> None:
        merged = {**self._options, **options}
        if merged == self._options:
            return
        self._options = merged
        if self._store:
            try:
                self._store.parent.mkdir(parents=True, exist_ok=True)
                data = {place: str(o) for place, o in merged.items()}
                self._store.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            except OSError:
                pass

    # -- driver ---------------------------------------------------------------------------

    @Slot(str, result="QVariantMap")
    def driverInfo(self, sensor: str) -> dict[str, Any]:
        """Whether this sensor has a recipe here, and what installing it would do."""
        try:
            entry = catalog.load().get(sensor)
            recipe = driver.recipe_for(entry)
            if entry is None or recipe is None:
                return {"available": False, "installed": False, "steps": [], "replaces": ""}
            return {
                "available": True,
                "installed": driver.is_installed(recipe),
                "steps": [tr(step) for step in driver.describe(entry, recipe)],
                "replaces": recipe.replaces,
            }
        except _ERRORS:
            return {"available": False, "installed": False, "steps": [], "replaces": ""}

    @Slot(str)
    def installDriver(self, sensor: str) -> None:
        """Build and install. QML asks for consent, listing every step, before calling this."""

        def job() -> str:
            entry = catalog.load()[sensor]
            recipe = driver.recipe_for(entry)
            if recipe is None:
                raise driver.DriverError("No driver recipe for this distribution.")
            return driver.install(entry, recipe, self._line.emit, self._cancel)

        self._start("install", job)

    @Slot(str)
    def restoreDriver(self, sensor: str) -> None:
        self._start("restore", lambda: driver.restore(catalog.load()[sensor]))

    @Slot()
    def cancel(self) -> None:
        """Stops a build. An installation that already started is not interrupted."""
        self._cancel.set()

    @Slot()
    def shutdown(self) -> None:
        """Called when the app quits: do not leave a compiler running in the background."""
        self._cancel.set()
        if self._thread:
            self._thread.join(3)

    # -- jobs -----------------------------------------------------------------------------

    def _start(self, kind: str, work: Callable[[], str]) -> None:
        if self._job:
            return
        self._job, self._message, self._error = kind, "", ""
        self._cancel.clear()
        self._log = []
        self.logChanged.emit()
        self.stateChanged.emit()

        def job() -> None:
            try:
                self._done.emit(kind, work(), "")
            except _ERRORS as exc:
                self._done.emit(kind, "", str(exc))
            except Exception as exc:  # a dead worker must not leave the window busy forever
                self._done.emit(kind, "", f"Unexpected error: {exc!r}")

        self._thread = self._run(job)

    @Slot(str)
    def _on_line(self, line: str) -> None:
        self._log = [*self._log[-LOG_LINES:], line]
        self.logChanged.emit()

    @Slot(str, str, str)
    def _on_done(self, kind: str, message: str, error: str) -> None:
        self._job, self._message, self._error = "", message, error
        self._change = None
        self.previewChanged.emit()
        self.stateChanged.emit()
        self.refresh()
        if kind != "pam":
            self.driverChanged.emit()
