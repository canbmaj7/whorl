"""fprintd client over D-Bus (system bus, ``net.reactivated.Fprint``).

Every call is asynchronous so a polkit prompt or a slow service start never freezes the
window. Callbacks receive ``(error, value)`` where ``error`` is ``None`` on success or a
sentence fit for showing to the user. Nothing here shells out to the ``fprintd-*`` tools and
nothing reads stored fingerprint data: fprintd only ever tells us finger *names*.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import SLOT, QObject, Signal, Slot
from PySide6.QtDBus import (
    QDBus,
    QDBusConnection,
    QDBusMessage,
    QDBusPendingCallWatcher,
    QDBusServiceWatcher,
)

from whorl.gui.texts import INTERNAL_ERROR

SERVICE = "net.reactivated.Fprint"
MANAGER_PATH = "/net/reactivated/Fprint/Manager"
MANAGER_IFACE = "net.reactivated.Fprint.Manager"
DEVICE_IFACE = "net.reactivated.Fprint.Device"
PROPS_IFACE = "org.freedesktop.DBus.Properties"

QUICK_MS = 10_000
# Claim, enroll and delete may wait for the user to answer a polkit prompt.
PROMPT_MS = 120_000
SHUTDOWN_MS = 2_000

Callback = Callable[[str | None, Any], None]

_ERRORS = {
    "net.reactivated.Fprint.Error.NoSuchDevice": (
        "No fingerprint reader is available to fprintd. If a reader is listed on the Sensor "
        "page, its driver is probably not installed yet."
    ),
    "net.reactivated.Fprint.Error.AlreadyInUse": (
        "The fingerprint reader is in use by another program. Close it and try again."
    ),
    "net.reactivated.Fprint.Error.PermissionDenied": (
        "Permission denied. The authorization prompt was dismissed or you are not allowed "
        "to do this."
    ),
    "net.reactivated.Fprint.Error.ClaimDevice": "The fingerprint reader must be claimed first.",
    "net.reactivated.Fprint.Error.NoEnrolledPrints": "No fingerprints are enrolled yet.",
    "net.reactivated.Fprint.Error.NoActionInProgress": "Nothing was in progress.",
    "net.reactivated.Fprint.Error.InvalidFingername": "That finger name is not valid.",
    "net.reactivated.Fprint.Error.PrintsNotDeleted": (
        "fprintd could not delete the enrolled fingerprints."
    ),
    "net.reactivated.Fprint.Error.Internal": INTERNAL_ERROR,
    "org.freedesktop.DBus.Error.AccessDenied": "Permission denied by the system bus.",
    "org.freedesktop.DBus.Error.NoReply": "fprintd did not answer in time.",
    "org.freedesktop.DBus.Error.Timeout": "fprintd did not answer in time.",
    "org.freedesktop.DBus.Error.TimedOut": "fprintd did not answer in time.",
}
_NO_SERVICE = (
    "org.freedesktop.DBus.Error.ServiceUnknown",
    "org.freedesktop.DBus.Error.NameHasNoOwner",
    "org.freedesktop.DBus.Error.Spawn.",
    "org.freedesktop.DBus.Error.Disconnected",
)
NO_SERVICE_TEXT = "fprintd is not installed or could not be started. Install the fprintd package."
NO_BUS_TEXT = "Could not connect to the system bus (D-Bus)."


def describe_error(name: str, message: str = "") -> str:
    """Turn a D-Bus error name into a sentence for the user."""
    if name.startswith(_NO_SERVICE):
        return NO_SERVICE_TEXT
    text = _ERRORS.get(name)
    if text:
        # fprintd's own detail is useful for internal errors (e.g. driver messages).
        return f"{text} ({message})" if message and name.endswith(".Internal") else text
    return message or name or "Unknown D-Bus error."


def _plain(value: Any) -> Any:
    """Unwrap QDBusVariant / QDBusObjectPath into plain Python values."""
    if hasattr(value, "variant"):
        return value.variant()
    if hasattr(value, "path"):
        return value.path()
    return value


class FprintdClient(QObject):
    """Talks to the default fprintd device. One claim at a time."""

    enrollStatus = Signal(str, bool)  # result code, done
    verifyStatus = Signal(str, bool)  # result code, done
    serviceLost = Signal()  # fprintd went away (crashed or was stopped)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._bus = QDBusConnection.systemBus()
        self._path = ""
        self._hooked = ""  # device path whose signals are connected
        self._claimed = False
        self._claiming = False
        self._action = ""  # "", "EnrollStop" or "VerifyStop": what would stop the current scan

        self._watcher = QDBusServiceWatcher(
            SERVICE, self._bus, QDBusServiceWatcher.WatchModeFlag.WatchForUnregistration, self
        )
        self._watcher.serviceUnregistered.connect(self._on_service_lost)

    def _on_service_lost(self, _name: str) -> None:
        self._claimed = False  # a claim dies with the service
        self._action = ""
        self.serviceLost.emit()

    # -- plumbing -------------------------------------------------------------------------

    def _message(self, path: str, iface: str, method: str, args: list[Any]) -> QDBusMessage:
        msg = QDBusMessage.createMethodCall(SERVICE, path, iface, method)
        msg.setArguments(args)
        return msg

    def _call(
        self, path: str, iface: str, method: str, args: list[Any], cb: Callback, timeout: int
    ) -> None:
        if not self._bus.isConnected():
            cb(NO_BUS_TEXT, None)
            return
        pending = self._bus.asyncCall(self._message(path, iface, method, args), timeout)
        watcher = QDBusPendingCallWatcher(pending, self)

        def finished(*_: Any) -> None:
            reply = watcher.reply()
            watcher.deleteLater()
            if reply.type() == QDBusMessage.MessageType.ErrorMessage:
                cb(describe_error(reply.errorName(), reply.errorMessage()), None)
                return
            values = [_plain(v) for v in reply.arguments()]
            cb(None, values[0] if values else None)

        watcher.finished.connect(finished)

    def _device(self, method: str, args: list[Any], cb: Callback, timeout: int = QUICK_MS) -> None:
        if not self._path:
            cb(_ERRORS["net.reactivated.Fprint.Error.NoSuchDevice"], None)
            return
        self._call(self._path, DEVICE_IFACE, method, args, cb, timeout)

    def _hook_signals(self) -> None:
        if self._hooked == self._path:
            return
        for name, slot in (("EnrollStatus", "_on_enroll"), ("VerifyStatus", "_on_verify")):
            if self._hooked:
                self._bus.disconnect(
                    SERVICE, self._hooked, DEVICE_IFACE, name, self, SLOT(f"{slot}(QString,bool)")
                )
            self._bus.connect(
                SERVICE, self._path, DEVICE_IFACE, name, self, SLOT(f"{slot}(QString,bool)")
            )
        self._hooked = self._path

    @Slot(str, bool)
    def _on_enroll(self, result: str, done: bool) -> None:
        self.enrollStatus.emit(result, done)

    @Slot(str, bool)
    def _on_verify(self, result: str, done: bool) -> None:
        self.verifyStatus.emit(result, done)

    # -- queries --------------------------------------------------------------------------

    def open(self, cb: Callback) -> None:
        """Find the default device; value is ``{name, stages, scan_type}``."""

        def got_device(err: str | None, path: Any) -> None:
            if err:
                self._path = ""
                cb(err, None)
                return
            self._path = str(path)
            self._hook_signals()
            self._read_info(cb)

        self._call(MANAGER_PATH, MANAGER_IFACE, "GetDefaultDevice", [], got_device, QUICK_MS)

    def _read_info(self, cb: Callback) -> None:
        names = {"name": "name", "num-enroll-stages": "stages", "scan-type": "scan_type"}
        info: dict[str, Any] = {"name": "Fingerprint reader", "stages": 0, "scan_type": "press"}
        todo = list(names)

        def step(err: str | None = None, value: Any = None, prop: str = "") -> None:
            if prop and not err and value is not None:
                info[names[prop]] = value
            if not todo:
                cb(None, info)
                return
            nxt = todo.pop(0)
            self._call(
                self._path,
                PROPS_IFACE,
                "Get",
                [DEVICE_IFACE, nxt],
                lambda e, v: step(e, v, nxt),
                QUICK_MS,
            )

        step()

    def read_stages(self, cb: Callback) -> None:
        """Number of enroll stages; some drivers only know it once the device is claimed."""
        args = [DEVICE_IFACE, "num-enroll-stages"]
        self._call(self._path, PROPS_IFACE, "Get", args, cb, QUICK_MS)

    def list_fingers(self, cb: Callback) -> None:
        """Value is the list of enrolled finger names for the current user."""

        def done(err: str | None, value: Any) -> None:
            if err == _ERRORS["net.reactivated.Fprint.Error.NoEnrolledPrints"]:
                cb(None, [])
            else:
                cb(err, list(value or []) if not err else None)

        self._device("ListEnrolledFingers", [""], done)

    # -- claim / release ------------------------------------------------------------------

    def claim(self, cb: Callback) -> None:
        self._claiming = True

        def done(err: str | None, _value: Any) -> None:
            self._claiming = False
            self._claimed = err is None
            cb(err, None)

        self._device("Claim", [""], done, PROMPT_MS)

    def release(self, cb: Callback | None = None) -> None:
        def done(err: str | None, _value: Any) -> None:
            self._claimed = False
            self._action = ""
            if cb:
                cb(err, None)

        if not self._claimed:
            done(None, None)
            return
        self._device("Release", [], done)

    # -- actions (device must be claimed) -------------------------------------------------

    def _start(self, method: str, arg: str, stop: str, cb: Callback) -> None:
        def done(err: str | None, _value: Any) -> None:
            if not err:
                self._action = stop
            cb(err, None)

        self._device(method, [arg], done, PROMPT_MS)

    def _stop(self, method: str, cb: Callback | None) -> None:
        def done(err: str | None, _value: Any) -> None:
            self._action = ""
            if cb:
                cb(err, None)

        self._device(method, [], done)

    def enroll_start(self, finger: str, cb: Callback) -> None:
        self._start("EnrollStart", finger, "EnrollStop", cb)

    def enroll_stop(self, cb: Callback | None = None) -> None:
        self._stop("EnrollStop", cb)

    def verify_start(self, cb: Callback) -> None:
        self._start("VerifyStart", "any", "VerifyStop", cb)

    def verify_stop(self, cb: Callback | None = None) -> None:
        self._stop("VerifyStop", cb)

    def delete_all(self, cb: Callback) -> None:
        """Delete every enrolled fingerprint of the current user (irreversible)."""
        self._device("DeleteEnrolledFingers2", [], cb, PROMPT_MS)

    def delete_finger(self, finger: str, cb: Callback) -> None:
        """Delete one enrolled fingerprint of the current user (irreversible)."""
        self._device("DeleteEnrolledFinger", [finger], cb, PROMPT_MS)

    # -- shutdown -------------------------------------------------------------------------

    def release_blocking(self) -> None:
        """Stop any scan and release the device, synchronously. Safe to call at any time."""
        if not self._path or not self._bus.isConnected():
            return
        if not (self._claimed or self._claiming):
            return
        methods = [self._action, "Release"] if self._action else ["Release"]
        for method in methods:
            # Errors are irrelevant here: the goal is only to never leave the reader claimed.
            msg = self._message(self._path, DEVICE_IFACE, method, [])
            self._bus.call(msg, QDBus.CallMode.Block, SHUTDOWN_MS)
        self._claimed = False
        self._claiming = False
        self._action = ""
