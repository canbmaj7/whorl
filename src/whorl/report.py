"""Prepare a sensor report for the public issue tracker.

Whorl never sends anything. It builds the text and a link that opens the prefilled form in the
user's browser; the user reads it, completes it and decides whether to submit. Only what is
listed in ``Report`` is included: no serial numbers, user names or fingerprint data.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

from whorl import __version__
from whorl.detect import Reader
from whorl.driver import read_os_release

FORM = "https://github.com/canbmaj7/whorl/issues/new"
DMI = Path("/sys/class/dmi/id")


@dataclass(frozen=True)
class Report:
    sensor: str
    device: str
    machine: str
    system: str
    details: str

    def text(self) -> str:
        return (
            f"Sensor id: {self.sensor}\n"
            f"Device: {self.device}\n"
            f"Computer: {self.machine}\n"
            f"System: {self.system}\n"
            f"Details: {self.details}"
        )

    def url(self) -> str:
        """The issue form, filled in through its field ids (see sensor-report.yml)."""
        fields = {
            "template": "sensor-report.yml",
            "title": f"[sensor] {self.sensor} on {self.machine}",
            "usb-id": self.sensor,
            "lsusb": self.device,
            "machine": self.machine,
            "distro": self.system,
            "details": f"{self.details}\n\nWhat I tried: ",
        }
        return f"{FORM}?{urlencode(fields)}"


def _dmi(name: str, folder: Path) -> str:
    try:
        return (folder / name).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def create(
    reader: Reader, dmi: Path = DMI, os_release: Path = Path("/etc/os-release")
) -> Report:
    device = reader.device
    names = " ".join(n for n in (device.vendor_name, device.product_name) if n)
    machine = " ".join(n for n in (_dmi("sys_vendor", dmi), _dmi("product_name", dmi)) if n)
    release = read_os_release(os_release)
    distro = release.get("PRETTY_NAME") or release.get("NAME") or "unknown distribution"
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "")
    driver = reader.libfprint_driver or "none"
    return Report(
        sensor=device.id,
        device=f"ID {device.id} {names}".strip(),
        machine=machine or "unknown computer",
        system=f"{distro}, {desktop}" if desktop else distro,
        details=f"Whorl {__version__}: {reader.state}, installed libfprint driver: {driver}.",
    )
