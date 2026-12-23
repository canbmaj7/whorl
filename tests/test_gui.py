"""GUI tests: run offscreen and never talk to the real fprintd."""

from __future__ import annotations

import os
from dataclasses import replace

import pytest

pytest.importorskip("PySide6")
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QMetaObject, QObject, QtMsgType, Signal, qInstallMessageHandler  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from whorl import pam  # noqa: E402
from whorl.catalog import Entry, Source  # noqa: E402
from whorl.detect import Device, Reader  # noqa: E402
from whorl.gui import app as gui_app
from whorl.gui import guide, i18n, texts  # noqa: E402  # noqa: E402
from whorl.gui.backend import Backend, reader_to_dict  # noqa: E402
from whorl.gui.edges import Edges, free_slot  # noqa: E402
from whorl.gui.fprintd import NO_SERVICE_TEXT, describe_error  # noqa: E402
from whorl.gui.setup import Setup  # noqa: E402


class FakeClient(QObject):
    """Stands in for FprintdClient; answers every call at once and records it."""

    enrollStatus = Signal(str, bool)
    verifyStatus = Signal(str, bool)
    serviceLost = Signal()

    def __init__(self, open_error: str | None = None, claim_error: str | None = None) -> None:
        super().__init__()
        self.open_error = open_error
        self.claim_error = claim_error
        self.fingers: list[str] = ["right-index-finger"]
        self.calls: list[str] = []
        self.claimed = False

    def open(self, cb):
        self.calls.append("open")
        info = {"name": "Fake Reader", "stages": 3, "scan_type": "press"}
        cb(self.open_error, None if self.open_error else info)

    def read_stages(self, cb):
        cb(None, 3)

    def list_fingers(self, cb):
        cb(None, list(self.fingers))

    def claim(self, cb):
        self.calls.append("claim")
        self.claimed = self.claim_error is None
        cb(self.claim_error, None)

    def release(self, cb=None):
        self.calls.append("release")
        self.claimed = False
        if cb:
            cb(None, None)

    def enroll_start(self, finger, cb):
        self.calls.append(f"enroll_start:{finger}")
        cb(None, None)

    def enroll_stop(self, cb=None):
        self.calls.append("enroll_stop")
        if cb:
            cb(None, None)

    def verify_start(self, cb):
        self.calls.append("verify_start")
        cb(None, None)

    def verify_stop(self, cb=None):
        self.calls.append("verify_stop")
        if cb:
            cb(None, None)

    def delete_all(self, cb):
        self.calls.append("delete_all")
        self.fingers = []
        cb(None, None)

    def delete_finger(self, finger, cb):
        self.calls.append(f"delete_finger:{finger}")
        self.fingers.remove(finger)
        cb(None, None)

    def release_blocking(self):
        self.calls.append("release_blocking")
        self.claimed = False


def _readers() -> list[Reader]:
    entry = Entry(
        id="27c6:5125",
        name="Goodix Test Reader",
        status="community",
        driver="goodix5125",
        sources=(Source("Merge request", "https://example.org/mr"),),
        risk={"writes_key": True, "replaces_system_package": True, "firmware_flash": False},
        notes="Needs one key write.",
    )
    return [
        Reader(Device("27c6:5125", "Goodix", "FP"), "community", None, entry, "A driver exists."),
        Reader(Device("06cb:00bd", "Synaptics", "Prometheus"), "supported", "synaptics"),
        Reader(Device("138a:0091", "Validity", "Sensor"), "unsupported", hint="Unsupported."),
        Reader(Device("04f3:0c00", "Elan", "Touch FP"), "unknown", hint="Not in the catalog."),
    ]


@pytest.fixture(scope="module")
def qapp():
    gui_app.use_material_style()
    return QGuiApplication.instance() or QGuiApplication([])


def _backend(client: FakeClient | None = None) -> tuple[Backend, FakeClient]:
    client = client or FakeClient()
    backend = Backend(client=client, readers_provider=_readers)
    backend.refresh()
    return backend, client


def test_status_text_covers_fprintd_codes() -> None:
    assert "centered" in texts.status_text("enroll-finger-not-centered")
    assert "too short" in texts.status_text("enroll-swipe-too-short")
    assert texts.status_text("verify-match").startswith("Match")
    assert "No match" in texts.status_text("verify-no-match")
    assert "made-up-code" in texts.status_text("made-up-code")
    assert all(not text.startswith("enroll-") for text in texts.STATUS_TEXT.values())
    assert len(texts.FINGERS) == 10


def test_describe_error_is_readable() -> None:
    assert describe_error("org.freedesktop.DBus.Error.ServiceUnknown") == NO_SERVICE_TEXT
    assert describe_error("org.freedesktop.DBus.Error.Spawn.ChildExited") == NO_SERVICE_TEXT
    assert "No fingerprint reader" in describe_error("net.reactivated.Fprint.Error.NoSuchDevice")
    assert "Permission denied" in describe_error("net.reactivated.Fprint.Error.PermissionDenied")
    assert "in use" in describe_error("net.reactivated.Fprint.Error.AlreadyInUse")
    assert describe_error("x.Unknown", "raw detail") == "raw detail"


def test_reader_to_dict() -> None:
    community, supported, _unsupported, unknown = (reader_to_dict(r) for r in _readers())
    assert community["id"] == "27c6:5125"
    assert community["title"] == "Goodix Test Reader"
    assert community["state"] == "community"
    assert community["risk"] == ["writes_key", "replaces_system_package"]
    assert community["riskLabels"] == ["writes a key to the sensor", "replaces a system package"]
    assert community["sources"] == [{"label": "Merge request", "url": "https://example.org/mr"}]
    assert community["driver"] == "goodix5125" and community["driverInstalled"] is False
    assert supported["driver"] == "synaptics" and supported["driverInstalled"] is True
    assert supported["risk"] == [] and supported["sources"] == []
    assert unknown["title"] == "Touch FP" and unknown["stateLabel"] == "Unknown reader"


def test_enroll_releases_device(qapp) -> None:
    backend, client = _backend()
    assert backend.available and backend.enrolledFingers == ["right-index-finger"]
    backend.enroll("left-thumb")
    assert backend.busy and backend.mode == "enroll" and backend.message == texts.CHECK_TEXT
    assert backend.guided and backend.area == "natural"
    client.enrollStatus.emit("enroll-stage-passed", False)  # fprintd's duplicate check
    assert backend.stage == 0 and backend.stageCount == 2 and backend.area == "natural"
    assert "Left thumb" in backend.message
    client.enrollStatus.emit("enroll-stage-passed", False)
    assert backend.area == "left" and "left" in backend.areaText
    client.enrollStatus.emit("enroll-finger-not-centered", False)
    assert backend.area == "left"  # a failed scan does not move on
    assert backend.stage == 1 and "centered" in backend.message
    client.enrollStatus.emit("enroll-completed", True)
    # This driver compares one fingerprint only, so there is no second round.
    assert not backend.busy and not client.claimed and backend.message == "Fingerprint saved."
    assert client.calls[-2:] == ["enroll_stop", "release"]


def test_single_test(qapp) -> None:
    backend, client = _backend()
    backend.verify()
    client.verifyStatus.emit("verify-retry-scan", False)
    assert backend.busy
    client.verifyStatus.emit("verify-no-match", True)
    assert not backend.busy and backend.verifyResult == "no-match" and not client.claimed


def _backend_with_sides(client: FakeClient | None = None) -> tuple[Backend, FakeClient]:
    backend, client = _backend(client)
    for reader in backend._readers:
        reader.update(retryMeansShift=True, matchesAllPrints=True, driverInstalled=True)
    return backend, client


def _first_round(backend: Backend, client: FakeClient) -> None:
    client.read_stages = lambda cb: cb(None, 13)
    backend.enroll("right-thumb")
    for _ in range(13):
        client.enrollStatus.emit("enroll-stage-passed", False)
    client.fingers.append("right-thumb")
    client.enrollStatus.emit("enroll-completed", True)


def test_the_sides_follow_without_a_click(qapp) -> None:
    backend, client = _backend_with_sides()
    _first_round(backend, client)
    assert backend.mode == "enroll" and backend.sidesRound and client.claimed
    assert backend.stage == 0 and backend.area == "edge-left"
    assert client.calls[-2:] == ["enroll_stop", "enroll_start:left-little-finger"]
    # Touching with the middle once more must not count as "the sides are known".
    client.enrollStatus.emit("enroll-duplicate", True)
    assert backend.area == "edge-left" and backend.message == texts.EDGE_FLAT
    client.enrollStatus.emit("enroll-stage-passed", False)
    for _ in range(12):
        client.enrollStatus.emit("enroll-stage-passed", False)
    assert set(backend.edgeProgress.values()) == {1.0}
    client.fingers.append("left-little-finger")
    client.enrollStatus.emit("enroll-completed", True)
    assert not backend.busy and not client.claimed and backend.message == texts.EDGE_SAVED
    assert backend.sides == {"left-little-finger": "right-thumb"}


def test_stopping_in_the_second_round_keeps_the_first(qapp) -> None:
    for stop in ("cancel", "error"):
        backend, client = _backend_with_sides()
        _first_round(backend, client)
        if stop == "cancel":
            backend.cancel()
        else:
            client.enrollStatus.emit("enroll-failed", True)
        assert not backend.busy and not client.claimed
        assert backend.message == texts.SAVED_NO_SIDES and (backend.error != "") == (
            stop == "error"
        )
        assert "right-thumb" in backend.enrolledFingers and backend.sides == {}


def test_a_part_that_does_not_work_is_put_off(qapp) -> None:
    backend, client = _backend_with_sides()
    _first_round(backend, client)
    client.enrollStatus.emit("enroll-stage-passed", False)
    for _ in range(guide.EdgeRound.MISSES):
        assert backend.area == "edge-left"
        client.enrollStatus.emit("enroll-retry-scan", False)
    assert backend.area == "edge-right" and backend.message == texts.EDGE_MOVE
    assert backend.misses == guide.EdgeRound.MISSES
    for _ in range(9):  # right, tip and lower part
        client.enrollStatus.emit("enroll-stage-passed", False)
    assert backend.area == "edge-left"  # comes back at the end
    for _ in range(guide.EdgeRound.MISSES):
        client.enrollStatus.emit("enroll-retry-scan", False)
    assert backend.area != "edge-left"  # still not stuck
    client.enrollStatus.emit("enroll-stage-passed", False)
    assert backend.area == "edge-left"
    backend.cancel()


def test_repeated_failures_change_the_advice_and_done_is_dismissed(qapp) -> None:
    backend, client = _backend()
    backend.enroll("left-thumb")
    client.enrollStatus.emit("enroll-stage-passed", False)
    for _ in range(3):
        client.enrollStatus.emit("enroll-retry-scan", False)
    assert backend.message == texts.FIRM_TEXT
    client.enrollStatus.emit("enroll-stage-passed", False)
    client.enrollStatus.emit("enroll-retry-scan", False)
    assert backend.message == texts.status_text("enroll-retry-scan")
    client.enrollStatus.emit("enroll-completed", True)
    assert backend.ready and not backend.guided
    backend.dismiss()
    assert not backend.ready and backend.message == ""


def test_sides_are_a_second_fingerprint(qapp) -> None:
    backend, client = _backend_with_sides()
    client.fingers = ["right-index-finger", "left-little-finger"]  # enrolled elsewhere meanwhile
    client.read_stages = lambda cb: cb(None, 13)
    backend.enrollSides("right-index-finger")
    assert client.calls[-1] == "enroll_start:right-little-finger"  # never a used name
    assert backend.area == "edge-left"
    client.enrollStatus.emit("enroll-stage-passed", False)
    client.enrollStatus.emit("enroll-finger-not-centered", False)
    assert backend.area == "edge-left" and backend.message == texts.EDGE_SHIFT_TEXT
    seen = []
    for _ in range(12):
        seen.append(backend.area)
        client.enrollStatus.emit("enroll-stage-passed", False)
    assert [seen.count(a) for a in guide.EDGES] == [3, 3, 3, 3]
    client.fingers.append("right-little-finger")
    client.enrollStatus.emit("enroll-completed", True)
    assert backend.message == texts.EDGE_SAVED and not client.claimed
    assert backend.sides == {"right-little-finger": "right-index-finger"}
    assert backend.enrolledFingers == ["right-index-finger", "left-little-finger"]

    backend.enroll("right-little-finger")  # would replace the sides
    backend.enrollSides("right-index-finger")  # already there
    assert not backend.busy
    backend.deleteFinger("right-index-finger")
    assert client.fingers == ["left-little-finger"] and backend.sides == {}


def test_known_sides_move_on_and_end_well(qapp) -> None:
    backend, client = _backend_with_sides()
    backend.enrollSides("right-index-finger")
    for _ in range(guide.EdgeRound.KNOWN):
        client.enrollStatus.emit("enroll-duplicate", True)
    assert backend.area == "edge-right" and client.claimed
    assert client.calls[-2:] == ["enroll_stop", "enroll_start:left-little-finger"]
    for _ in range(guide.EdgeRound.KNOWN * (len(guide.EDGES) - 1)):
        client.enrollStatus.emit("enroll-duplicate", True)
    assert not backend.busy and not client.claimed
    assert backend.message == texts.EDGE_ALL_KNOWN and backend.error == "" and backend.sides == {}


def test_deleting_a_finger_deletes_its_sides(qapp) -> None:
    client = FakeClient()
    client.fingers = ["right-thumb", "left-little-finger", "left-thumb"]
    backend, client = _backend_with_sides(client)
    backend._edges.add("left-little-finger", "right-thumb")
    backend.refreshDevice()
    assert backend.enrolledFingers == ["right-thumb", "left-thumb"]
    backend.deleteFinger("right-thumb")
    assert client.fingers == ["left-thumb"] and backend.sides == {}


def test_sides_need_a_driver_that_compares_all_prints(qapp) -> None:
    backend, client = _backend()
    assert not backend.canAddSides
    backend.enrollSides("right-index-finger")
    assert not backend.busy and "claim" not in client.calls


def test_edges_file_holds_names_only_and_survives_damage(tmp_path) -> None:
    path = tmp_path / "whorl/sides.json"
    Edges(path).add("left-little-finger", "right-thumb")
    both = ["left-little-finger", "right-thumb"]
    assert Edges(path).active(both) == {"left-little-finger": "right-thumb"}
    assert Edges(path).active(["left-little-finger"]) == {}  # shown as an ordinary finger
    Edges(path).forget("right-thumb")
    assert Edges(path).active(both) == {}
    for text in ("nonsense", "[]", '{"x": "right-thumb"}', '{"left-thumb": 3}'):
        path.write_text(text)
        assert Edges(path).active([*both, "left-thumb"]) == {}
    assert free_slot(texts.FINGERS, "right-thumb") == ""


def test_not_centered_asks_for_another_spot_when_the_driver_means_that(qapp) -> None:
    backend, client = _backend()
    for reader in backend._readers:
        reader.update(retryMeansShift=True, driverInstalled=True)
    backend.enroll("left-thumb")
    assert backend.area == "natural"
    client.enrollStatus.emit("enroll-finger-not-centered", False)
    assert backend.message == texts.SHIFT_TEXT and backend.area == "lower"
    client.enrollStatus.emit("enroll-finger-not-centered", False)
    assert backend.area == "right" and backend.stage == 0
    backend.cancel()


def test_swipe_readers_get_no_guide(qapp) -> None:
    backend, _client = _backend()
    backend._scan_type = "swipe"
    backend.enroll("left-thumb")
    assert not backend.guided and backend.area == "" and "Swipe" in backend.message
    backend.cancel()


def test_cancel_and_failures_release_device(qapp) -> None:
    backend, client = _backend()
    backend.enroll("left-thumb")
    backend.cancel()
    assert not backend.busy and not client.claimed and "cancelled" in backend.message
    backend.enroll("left-thumb")
    client.enrollStatus.emit("enroll-data-full", True)
    assert not backend.busy and not client.claimed and "no room" in backend.error
    backend.enroll("not-a-finger")
    assert not backend.busy
    backend.shutdown()
    assert client.calls[-1] == "release_blocking"


def test_claim_denied_and_missing_service_do_not_crash(qapp) -> None:
    backend, client = _backend(FakeClient(claim_error="Permission denied."))
    backend.verify()
    assert not backend.busy and backend.error == "Permission denied."
    backend.deleteAll()
    assert "delete_all" not in client.calls and client.fingers == ["right-index-finger"]

    backend, client = _backend(FakeClient(open_error=NO_SERVICE_TEXT))
    assert not backend.available and backend.unavailableReason == NO_SERVICE_TEXT
    backend.enroll("left-thumb")
    backend.deleteAll()
    assert "claim" not in client.calls and backend.enrolledFingers == []


@pytest.mark.parametrize("installed", [True, False])
def test_driver_failure_explains_the_pairing_key(qapp, installed: bool) -> None:
    error = describe_error("net.reactivated.Fprint.Error.Internal", "Open failed")
    client = FakeClient(claim_error=error)
    readers = [replace(_readers()[0], libfprint_driver="goodix5125" if installed else None)]
    backend = Backend(client=client, readers_provider=lambda: readers)
    backend.refresh()
    backend.enroll("left-thumb")
    assert backend.error == error and bool(backend.keyHint) is installed
    client.claim_error = None
    backend.enroll("left-thumb")  # a new attempt clears the old hint
    assert backend.keyHint == ""


def test_service_crash_during_scan_ends_it(qapp) -> None:
    backend, client = _backend()
    client.serviceLost.emit()  # idle: fprintd exits on its own when unused
    assert backend.error == ""
    backend.enroll("left-thumb")
    client.serviceLost.emit()
    assert not backend.busy and "stopped" in backend.error


def test_delete_all(qapp) -> None:
    backend, client = _backend()
    backend.deleteAll()
    assert client.calls[-3:] == ["claim", "delete_all", "release"]
    assert backend.enrolledFingers == [] and "deleted" in backend.message


def test_delete_one_finger(qapp) -> None:
    backend, client = _backend()
    client.fingers = ["left-thumb", "right-thumb"]
    backend.refresh()
    backend.deleteFinger("left-index-finger")  # not enrolled: ignored
    assert "claim" not in client.calls
    backend.deleteFinger("left-thumb")
    assert client.calls[-3:] == ["claim", "delete_finger:left-thumb", "release"]
    assert backend.enrolledFingers == ["right-thumb"]


@pytest.fixture
def pam_root(tmp_path):
    paths = pam.Paths(tmp_path)
    paths.etc.mkdir(parents=True)
    (tmp_path / "usr/lib/security").mkdir(parents=True)
    (tmp_path / "usr/lib/security/pam_fprintd.so").touch()
    (paths.etc / "sudo").write_text("auth include system-auth\n")
    (paths.etc / "system-auth").write_text("auth required pam_unix.so\n")
    return paths


def _setup(paths: pam.Paths) -> tuple[Setup, list[list[str]]]:
    calls: list[list[str]] = []

    def call(args, **_kwargs):
        """What the helper does, minus root."""
        calls.append(args)
        options = pam.Options.parse(args[2]) if args[0] == "enable" else None
        change = pam.plan(args[0], args[1], paths, options)
        assert change.digest == args[-1]
        pam.apply(change, paths)
        return "done"

    setup = Setup(paths=paths, call=call, run=lambda job: job())
    setup.refresh()
    return setup, calls


def _state(setup: Setup, place: str) -> str:
    return next(p["state"] for p in setup.places if p["id"] == place)


def test_setup_previews_then_applies_and_rolls_back(qapp, pam_root) -> None:
    setup, calls = _setup(pam_root)
    setup.apply()  # nothing previewed: nothing happens
    assert calls == [] and _state(setup, "sudo") == "off"
    assert setup.preview("enable", "sudo") and "pam_fprintd.so max-tries=2 timeout=10" in setup.diff
    assert calls == []
    setup.apply()
    assert setup.busy
    qapp.processEvents()
    assert not setup.busy and setup.message == "done" and _state(setup, "sudo") == "on"
    assert setup.diff == ""
    assert setup.preview("rollback", setup.backups[0]["id"])
    setup.apply()
    qapp.processEvents()
    assert _state(setup, "sudo") == "off"
    assert not setup.preview("enable", "polkit") and setup.previewError


def test_settings_are_applied_and_remembered(qapp, pam_root, tmp_path) -> None:
    store = tmp_path / "config/use.json"

    def make() -> Setup:
        setup = Setup(
            paths=pam_root, call=_setup(pam_root)[0]._call, run=lambda j: j(), store=store
        )
        setup.refresh()
        return setup

    def apply(setup: Setup) -> dict:
        setup.apply()
        qapp.processEvents()
        assert not setup.error
        return next(p for p in setup.places if p["id"] == "sudo")

    setup = make()
    assert setup.preview("enable", "sudo") and not setup.previewIsSettings
    apply(setup)
    assert setup.previewSettings("sudo", 5, pam.FOREVER, True) and setup.previewIsSettings
    place = apply(setup)
    assert (place["tries"], place["wait"], place["messages"]) == (5, pam.FOREVER, True)
    assert not setup.previewSettings("sudo", 9, 10, True) and setup.previewError
    assert setup.preview("disable", "sudo")
    assert apply(setup)["state"] == "off"
    setup = make()  # after a restart, switching it on brings the settings back
    assert setup.preview("enable", "sudo")
    place = apply(setup)
    assert place["state"] == "on" and place["tries"] == 5
    store.write_text('{"polkit": "tries=2,wait=86400,messages=on", "x": 1}')
    assert make().preview("disable", "sudo")  # nonsense in the file is ignored


def test_setup_reports_worker_failures(qapp, pam_root) -> None:
    def broken(_args, **_kwargs):
        raise RuntimeError("boom")

    setup = Setup(paths=pam_root, call=broken, run=lambda job: job())
    assert setup.preview("enable", "sudo")
    setup.apply()
    qapp.processEvents()
    assert not setup.busy and "boom" in setup.error


@pytest.mark.parametrize("language", ["", *i18n.available()])
@pytest.mark.parametrize("available", [True, False])
def test_qml_loads_without_warnings(qapp, pam_root, available: bool, language: str) -> None:
    i18n.install(qapp, language)
    messages: list[str] = []

    def handler(kind, _context, text) -> None:
        if kind != QtMsgType.QtDebugMsg:
            messages.append(text)

    client = FakeClient(open_error=None if available else NO_SERVICE_TEXT)
    backend = Backend(client=client, readers_provider=_readers if available else list)
    setup, _calls = _setup(pam_root)
    previous = qInstallMessageHandler(handler)
    try:
        engine = gui_app.create_engine(backend, setup)
        engine.warnings.connect(lambda warnings: messages.extend(w.toString() for w in warnings))
        assert engine.rootObjects(), messages
        window = engine.rootObjects()[0]
        title = window.findChild(QObject, "changeDialog").property("title")
        assert title == i18n.message("Restore this backup?")
        backend.refresh()
        for page in (1, 2, 0):
            window.setProperty("currentPage", page)
            qapp.processEvents()
        if available:
            assert setup.preview("enable", "sudo")
            setup.apply()
            qapp.processEvents()
            for name in (
                "changeDialog",
                "settingsDialog",
                "deleteDialog",
                "driverDialog",
                "reportDialog",
            ):
                assert QMetaObject.invokeMethod(window.findChild(QObject, name), "open")
                qapp.processEvents()
            backend.enroll("left-thumb")
            client.enrollStatus.emit("enroll-stage-passed", False)
            qapp.processEvents()
            backend.cancel()
        qapp.processEvents()
        del window
        del engine
    finally:
        qInstallMessageHandler(previous)
        i18n.uninstall(qapp)
    assert messages == []
