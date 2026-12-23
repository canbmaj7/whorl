"""Bridge between the QML interface and the core library / fprintd."""

from __future__ import annotations

import getpass
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from whorl import catalog, detect, report
from whorl.detect import Reader
from whorl.gui import guide, texts
from whorl.gui.edges import Edges, default_path, free_slot
from whorl.gui.i18n import message as tr
from whorl.gui.texts import status_text


def reader_to_dict(reader: Reader) -> dict[str, Any]:
    """Flatten a ``Reader`` into plain data for QML."""
    entry = reader.entry
    risk = entry.risk if entry else {}
    flags = [flag for flag, on in risk.items() if on]
    prepared = report.create(reader)
    return {
        "id": reader.device.id,
        "bus": reader.device.bus,
        "title": reader.title,
        "state": reader.state,
        "stateLabel": tr(texts.STATE_LABELS.get(reader.state, reader.state)),
        "hint": tr(reader.hint),
        "driver": reader.libfprint_driver or (entry.driver if entry and entry.driver else ""),
        "driverInstalled": bool(reader.libfprint_driver),
        "risk": flags,
        "riskLabels": [tr(texts.RISK_LABELS.get(flag, flag)) for flag in flags],
        "sources": [{"label": s.label, "url": s.url} for s in (entry.sources if entry else ())],
        "retryMeansShift": bool(entry and entry.retry_means_shift),
        "matchesAllPrints": bool(entry and entry.matches_all_prints),
        "notes": tr(entry.notes.strip()) if entry else "",
        "reportText": prepared.text(),
        "reportUrl": prepared.url(),
    }


PRACTICE_TOUCHES = 5


def _default_readers() -> list[Reader]:
    return detect.find_readers(catalog.load())


class Backend(QObject):
    """State and actions exposed to QML as the ``backend`` context property."""

    readersChanged = Signal()
    deviceChanged = Signal()
    fingersChanged = Signal()
    stateChanged = Signal()

    def __init__(
        self,
        client: Any = None,
        readers_provider: Callable[[], list[Reader]] | None = None,
        parent: QObject | None = None,
        edges: Edges | None = None,
    ) -> None:
        super().__init__(parent)
        if client is None:
            from whorl.gui.fprintd import FprintdClient

            client = FprintdClient(self)
            edges = edges or Edges(default_path())
        self._edges = edges or Edges()
        self._sides: dict[str, str] = {}  # entry name -> finger, both enrolled
        self._client = client
        self._provider = readers_provider or _default_readers
        self._readers: list[dict[str, Any]] = []
        self._readers_error = ""
        self._available = False
        self._unavailable = "Looking for the fingerprint service…"
        self._device_name = ""
        self._scan_type = "press"
        self._enrolled: list[str] = []
        self._mode = "idle"  # idle | enroll | verify | delete
        self._phase = ""  # claiming | running | stopping
        self._cancel = False
        self._finger = ""
        self._slot = ""  # the name fprintd stores it under
        self._edge = False  # enrolling or testing the sides
        self._stage = 0
        self._stage_count = 0
        self._checked = False  # fprintd's duplicate check has passed
        self._nudges = 0  # how often the reader asked for another spot
        self._practice = 0  # touches of this practice round, 0 for a single test
        self._practice_done = 0
        self._practice_hits = 0
        self._message = ""
        self._error = ""
        self._verify_result = ""  # "" | match | no-match
        self._key_hint = ""
        client.enrollStatus.connect(self._on_enroll_status)
        client.verifyStatus.connect(self._on_verify_status)
        client.serviceLost.connect(self._on_service_lost)

    # -- properties -----------------------------------------------------------------------

    readers = Property("QVariantList", lambda self: self._readers, notify=readersChanged)
    readersError = Property(str, lambda self: tr(self._readers_error), notify=readersChanged)
    available = Property(bool, lambda self: self._available, notify=deviceChanged)
    unavailableReason = Property(str, lambda self: tr(self._unavailable), notify=deviceChanged)
    deviceName = Property(str, lambda self: self._device_name, notify=deviceChanged)
    userName = Property(str, lambda self: getpass.getuser(), constant=True)
    enrolledFingers = Property("QVariantList", lambda self: self._enrolled, notify=fingersChanged)
    sides = Property("QVariantMap", lambda self: self._sides, notify=fingersChanged)
    canAddSides = Property(
        bool,
        lambda self: self._scan_type != "swipe" and self._driver_has("matchesAllPrints"),
        notify=readersChanged,
    )
    busy = Property(bool, lambda self: self._mode != "idle", notify=stateChanged)
    mode = Property(str, lambda self: self._mode, notify=stateChanged)
    canCancel = Property(
        bool,
        lambda self: self._mode in ("enroll", "verify") and not self._cancel,
        notify=stateChanged,
    )
    activeFinger = Property(str, lambda self: self._finger, notify=stateChanged)
    stage = Property(int, lambda self: self._stage, notify=stateChanged)
    stageCount = Property(int, lambda self: self._stage_count, notify=stateChanged)
    guided = Property(bool, lambda self: self._area() != "", notify=stateChanged)
    practiceTotal = Property(int, lambda self: self._practice, notify=stateChanged)
    practiceDone = Property(int, lambda self: self._practice_done, notify=stateChanged)
    practiceHits = Property(int, lambda self: self._practice_hits, notify=stateChanged)
    area = Property(str, lambda self: self._area(), notify=stateChanged)
    areaText = Property(
        str,
        lambda self: tr({**guide.AREAS, **guide.EDGES}.get(self._area(), "")),
        notify=stateChanged,
    )
    message = Property(str, lambda self: tr(self._message), notify=stateChanged)
    error = Property(str, lambda self: tr(self._error), notify=stateChanged)
    keyHint = Property(str, lambda self: tr(self._key_hint), notify=stateChanged)
    verifyResult = Property(str, lambda self: self._verify_result, notify=stateChanged)

    @Slot(str, result=str)
    def fingerLabel(self, finger: str) -> str:
        return tr(texts.finger_label(finger))

    def _area(self) -> str:
        """The spot to show; empty for readers you swipe."""
        if self._mode != "enroll" or self._scan_type == "swipe":
            return ""
        if self._edge:
            return guide.edge(self._stage, self._stage_count, self._nudges)
        return guide.area(self._stage, self._stage_count, self._nudges)

    # -- sensors --------------------------------------------------------------------------

    @Slot()
    def refresh(self) -> None:
        """Re-scan readers and re-query fprintd."""
        try:
            self._readers = [reader_to_dict(r) for r in self._provider()]
            self._readers_error = ""
        except (OSError, ValueError) as exc:
            self._readers, self._readers_error = [], f"Could not read the sensor catalog: {exc}"
        self.readersChanged.emit()
        if self._mode == "idle":
            self.refreshDevice()

    @Slot()
    def refreshDevice(self) -> None:
        def opened(err: str | None, info: Any) -> None:
            self._available = err is None
            self._unavailable = err or ""
            if info:
                self._device_name = str(info.get("name", ""))
                self._scan_type = str(info.get("scan_type", "press"))
                self._set_stages(int(info.get("stages") or 0))
            self.deviceChanged.emit()
            self.stateChanged.emit()
            if err:
                self._set_fingers([])
            else:
                self._refresh_fingers()

        self._client.open(opened)

    def _set_stages(self, reported: int) -> None:
        # fprintd counts its duplicate check as the first stage. It is not part of the enrolled
        # finger, and without other enrolled fingers it passes before any touch.
        self._stage_count = max(reported - 1, 1)

    def _refresh_fingers(self) -> None:
        self._client.list_fingers(lambda err, value: self._set_fingers(value or []))

    def _set_fingers(self, fingers: list[str]) -> None:
        self._sides = self._edges.active(fingers)
        self._enrolled = [str(f) for f in fingers if f not in self._sides]
        self.fingersChanged.emit()

    # -- operations -----------------------------------------------------------------------

    def _begin(self, mode: str, finger: str, message: str) -> bool:
        if self._mode != "idle" or not self._available:
            return False
        self._mode, self._phase, self._cancel = mode, "claiming", False
        self._finger, self._stage, self._verify_result = finger, 0, ""
        self._slot, self._edge = finger, False
        self._message, self._error, self._key_hint = message, "", ""
        self._checked, self._nudges = False, 0
        self._practice = self._practice_done = self._practice_hits = 0
        self.stateChanged.emit()
        return True

    def _say(self, message: str) -> None:
        self._message = message
        self.stateChanged.emit()

    def _finish(self, message: str = "", error: str = "") -> None:
        """Release the device (always) and return to idle."""

        def released(_err: str | None, _value: Any) -> None:
            self._mode, self._phase, self._cancel = "idle", "", False
            self._message, self._error = message, error
            self._key_hint = texts.KEY_HINT if self._maybe_wrong_key(error) else ""
            self.stateChanged.emit()
            self._refresh_fingers()

        self._phase = "stopping"
        self._client.release(released)

    def _maybe_wrong_key(self, error: str) -> bool:
        """A driver failure on a sensor whose driver depends on a key stored in the sensor."""
        return error.startswith(texts.INTERNAL_ERROR) and any(
            r["driverInstalled"] and "writes_key" in r["risk"] for r in self._readers
        )

    def _claimed(
        self, then: Callable[[], None], cancelled: str
    ) -> Callable[[str | None, Any], None]:
        def done(err: str | None, _value: Any) -> None:
            if err:
                self._finish(error=err)
            elif self._cancel:
                self._finish(message=cancelled)
            else:
                then()

        return done

    @Slot(str)
    def enroll(self, finger: str) -> None:
        if finger not in texts.FINGERS or finger in self._sides:
            return
        if self._begin("enroll", finger, "Waiting for the fingerprint reader…"):
            self._client.claim(self._claimed(self._enroll_start, "Enrollment cancelled."))

    @Slot(str)
    def enrollSides(self, finger: str) -> None:
        """Enroll the sides of an enrolled finger as a second fingerprint."""
        if finger not in self._enrolled or finger in self._sides.values():
            return
        if not self.canAddSides:
            return
        if self._begin("enroll", finger, "Waiting for the fingerprint reader…"):
            self._edge = True
            self._client.claim(self._claimed(self._choose_slot, "Enrollment cancelled."))

    def _choose_slot(self) -> None:
        # Ask again: another program may have enrolled a finger since.
        def listed(err: str | None, fingers: Any) -> None:
            self._slot = "" if err else free_slot(fingers or [], self._finger)
            if err or not self._slot:
                self._finish(error=err or texts.EDGE_NO_SLOT)
            elif self._cancel:
                self._finish(message="Enrollment cancelled.")
            else:
                self._enroll_start()

        self._client.list_fingers(listed)

    def _enroll_start(self) -> None:
        def started(err: str | None, _value: Any) -> None:
            if err:
                self._finish(error=err)
                return
            self._phase = "running"
            if self._edge:
                self._say(texts.EDGE_KNOWN if self._nudges else texts.EDGE_CHECK_TEXT)
            elif self._enrolled and self._area():
                self._say(texts.CHECK_TEXT)
            else:
                self._say(texts.prompt(self._scan_type, self._finger))
            if self._cancel:
                self._stop("Enrollment cancelled.")

        def stages(_err: str | None, value: Any) -> None:
            if isinstance(value, int) and value > 0:
                self._set_stages(value)
            self._client.enroll_start(self._slot, started)

        self._client.read_stages(stages)

    @Slot()
    def verify(self) -> None:
        """One touch."""
        self._verify(0)

    @Slot()
    def practice(self) -> None:
        """Several touches in a row. Drivers that learn from matches get better this way."""
        self._verify(PRACTICE_TOUCHES, self._edge)

    def _verify(self, touches: int, edge: bool = False) -> None:
        if self._begin("verify", "", "Waiting for the fingerprint reader…"):
            self._practice, self._edge = touches, edge
            self._client.claim(self._claimed(self._verify_start, "Test cancelled."))

    def _verify_start(self) -> None:
        def started(err: str | None, _value: Any) -> None:
            if err:
                self._finish(error=err)
                return
            self._mode, self._phase = "verify", "running"
            if self._practice_done == 0:
                self._say(
                    texts.EDGE_TEST
                    if self._edge
                    else texts.prompt(self._scan_type, "", testing=True)
                )
            if self._cancel:
                self._stop("Test cancelled.")

        self._client.verify_start(started)

    @Slot()
    def deleteAll(self) -> None:
        """Delete all enrolled fingerprints. QML asks for confirmation before calling this."""
        self._delete(self._client.delete_all, "All enrolled fingerprints were deleted.", "")

    @Slot(str)
    def deleteFinger(self, finger: str) -> None:
        """Delete one enrolled fingerprint. QML asks for confirmation before calling this."""
        if finger not in self._enrolled:
            return
        slot = next((s for s, f in self._sides.items() if f == finger), "")

        def action(cb: Callable[..., None]) -> None:
            def sides_deleted(err: str | None, _value: Any) -> None:
                if err:
                    cb(err, None)
                else:
                    self._client.delete_finger(finger, cb)

            # The sides first: alone they would show up as another finger.
            if slot:
                self._client.delete_finger(slot, sides_deleted)
            else:
                self._client.delete_finger(finger, cb)

        self._delete(action, f"{texts.finger_label(finger)} was deleted.", finger)

    @Slot(str)
    def deleteSides(self, finger: str) -> None:
        """Delete only the sides. The finger itself stays enrolled."""
        slot = next((s for s, f in self._sides.items() if f == finger), "")
        if slot:
            self._delete(
                lambda cb: self._client.delete_finger(slot, cb),
                "The sides were deleted. The finger itself is still enrolled.",
                slot,
            )

    def _delete(
        self, action: Callable[[Callable[..., None]], None], success: str, finger: str
    ) -> None:
        if not self._begin("delete", "", "Deleting…"):
            return

        def deleted(err: str | None, _value: Any) -> None:
            if err:
                self._finish(error=err)
            else:
                self._edges.forget(*([finger] if finger else texts.FINGERS))
                self._finish(message=success)

        self._client.claim(self._claimed(lambda: action(deleted), ""))

    @Slot()
    def cancel(self) -> None:
        if self._mode not in ("enroll", "verify") or self._cancel:
            return
        self._cancel = True
        self.stateChanged.emit()
        if self._phase == "running":
            if self._mode == "enroll":
                self._stop("Enrollment cancelled.")
            else:
                self._stop(texts.PRACTICE_END if self._practice else "Test cancelled.")

    def _stop(self, message: str = "", error: str = "") -> None:
        """Stop the running scan, then release."""
        stop = self._client.enroll_stop if self._mode == "enroll" else self._client.verify_stop
        self._phase = "stopping"
        stop(lambda _err, _value: self._finish(message, error))

    @Slot()
    def shutdown(self) -> None:
        """Called when the window closes: never leave the reader claimed."""
        self._client.release_blocking()

    # -- fprintd signals ------------------------------------------------------------------

    def _on_service_lost(self) -> None:
        # Outside a running scan a D-Bus call is pending and reports the failure itself.
        if self._phase == "running":
            self._finish(error="The fingerprint service stopped unexpectedly. Try again.")

    def _on_enroll_status(self, result: str, done: bool) -> None:
        if self._mode != "enroll" or self._phase != "running":
            return
        if result == "enroll-completed":
            self._stage = self._stage_count = max(self._stage_count, self._stage, 1)
            self._phase = "stopping"
            self._practice = PRACTICE_TOUCHES
            self._edges.forget(self._slot)  # an old note about this name is no longer true
            if self._edge:
                self._edges.add(self._slot, self._finger)
            self._say(status_text(result))
            # Mandatory test: keep the claim and go straight to verification.
            self._client.enroll_stop(lambda _err, _value: self._verify_start())
        elif result == "enroll-duplicate" and self._edge:
            self._edge_known()
        elif done:
            self._stop(error=status_text(result))
        else:
            if result == "enroll-stage-passed" and not self._checked:
                self._checked = True
                if self._edge:
                    self._say(status_text(result))
                    return
                self._say(texts.prompt(self._scan_type, self._finger))
                return
            if result == "enroll-stage-passed":
                self._stage += 1
                self._stage_count = max(self._stage_count, self._stage)
            if result == "enroll-finger-not-centered" and self._driver_has("retryMeansShift"):
                if self._edge:
                    self._say(texts.EDGE_SHIFT_TEXT)
                    return
                self._nudges += 1
                self._say(texts.SHIFT_TEXT)
            else:
                self._say(status_text(result))

    def _edge_known(self) -> None:
        """The check recognized the finger, which ends the enrollment: start with the next area."""
        self._nudges += 1
        if self._nudges >= len(guide.EDGES):
            self._stop(message=texts.EDGE_ALL_KNOWN)
            return
        self._phase = "stopping"
        self._say(texts.EDGE_KNOWN)
        self._client.enroll_stop(
            lambda _err, _value: self._claimed(self._enroll_start, "Enrollment cancelled.")(
                None, None
            )
        )

    def _driver_has(self, flag: str) -> bool:
        return any(r[flag] and r["driverInstalled"] for r in self._readers)

    def _practised(self, hit: bool) -> None:
        self._practice_done += 1
        self._practice_hits += hit
        if self._practice_done < self._practice:
            self._phase = "stopping"
            self._say(texts.PRACTICE_HIT if hit else texts.PRACTICE_MISS)
            self._client.verify_stop(
                lambda _err, _value: self._claimed(self._verify_start, texts.PRACTICE_END)(
                    None, None
                )
            )
            return
        hits, total = self._practice_hits, self._practice
        self._verify_result = "match" if hits * 5 >= total * 4 else "weak" if hits else "no-match"
        good = self._verify_result == "match"
        text = texts.edge_practice_text if self._edge and not good else texts.practice_text
        self._stop(message=text(hits, total))

    def _on_verify_status(self, result: str, done: bool) -> None:
        if self._mode != "verify" or self._phase != "running":
            return
        if self._practice and result in ("verify-match", "verify-no-match"):
            self._practised(result == "verify-match")
        elif result in ("verify-match", "verify-no-match"):
            self._verify_result = result.removeprefix("verify-")
            self._stop(message=status_text(result))
        elif done:
            self._stop(error=status_text(result))
        else:
            self._say(status_text(result))
