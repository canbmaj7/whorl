"""Find fingerprint readers (USB and SPI, via sysfs) and classify them.

Classification combines three sources: the libfprint udev hwdb installed on this machine
(what the *installed* libfprint handles), the Whorl catalog (what the community knows), and
the list of known fingerprint vendors (to flag likely readers nobody has catalogued).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from whorl.catalog import Entry

SYSFS_USB = Path("/sys/bus/usb/devices")
SYSFS_SPI = Path("/sys/bus/spi/devices")
HWDB_PATHS = (
    Path("/usr/lib/udev/hwdb.d/60-autosuspend-libfprint-2.hwdb"),
    Path("/lib/udev/hwdb.d/60-autosuspend-libfprint-2.hwdb"),
)

# SPI readers are not in the hwdb; libfprint lists them in its udev rules.
UDEV_RULES_PATHS = (
    Path("/usr/lib/udev/rules.d/70-libfprint-2.rules"),
    Path("/lib/udev/rules.d/70-libfprint-2.rules"),
)

# Vendors that make (almost) only fingerprint readers or are very common in laptops. A device
# from one of these that is neither supported nor catalogued is reported as "unknown reader".
LIKELY_VENDORS = {
    "27c6": "Goodix",
    "06cb": "Synaptics",
    "138a": "Validity",
    "04f3": "Elan",
    "1c7a": "LighTuning",
    "08ff": "AuthenTec",
    "147e": "Upek",
    "10a5": "FPC",
    "1491": "Futronic",
}

# ACPI ids of SPI fingerprint readers, by prefix.
LIKELY_SPI = {"gxfp": "Goodix", "fpc": "FPC", "elan70": "Elan"}

_SPI_RULE_RE = re.compile(r'^[^#]*ENV\{MODALIAS\}=="acpi:([A-Z0-9]+):"')
_ACPI_RE = re.compile(r"^acpi:([A-Za-z0-9]+):")
_DRIVER_RE = re.compile(r"^#\s*Supported by libfprint driver (\S+)")
_ID_RE = re.compile(r"^usb:v([0-9A-Fa-f]{4})p([0-9A-Fa-f]{4})")


@dataclass(frozen=True)
class Device:
    id: str  # "vvvv:pppp" for USB, "acpi:elan7001" for SPI, lowercase
    vendor_name: str
    product_name: str
    sysfs: str = ""
    bus: str = "USB"  # USB | SPI


@dataclass(frozen=True)
class Reader:
    device: Device
    state: str  # supported | community | unsupported | unknown
    libfprint_driver: str | None = None
    entry: Entry | None = None
    hint: str = ""

    @property
    def title(self) -> str:
        return self.entry.name if self.entry else (self.device.product_name or self.device.id)


@dataclass
class Hwdb:
    drivers: dict[str, str] = field(default_factory=dict)  # id -> driver
    unsupported: set[str] = field(default_factory=set)
    path: Path | None = None


def parse_hwdb(text: str) -> Hwdb:
    db = Hwdb()
    section: str | None = None  # driver name, or "" for the unsupported block
    for line in text.splitlines():
        m = _DRIVER_RE.match(line)
        if m:
            section = m.group(1)
            continue
        if line.startswith("# Known unsupported"):
            section = ""
            continue
        m = _ID_RE.match(line)
        if m and section is not None:
            sid = f"{m.group(1).lower()}:{m.group(2).lower()}"
            if section:
                db.drivers[sid] = section
            else:
                db.unsupported.add(sid)
    return db


def parse_spi_rules(text: str) -> dict[str, str]:
    """SPI readers libfprint handles: id -> driver. The rules do not name the driver."""
    found = {}
    for line in text.splitlines():
        if m := _SPI_RULE_RE.match(line):
            acpi = m.group(1).lower()
            found[f"acpi:{acpi}"] = "elanspi" if acpi.startswith("elan") else "spi"
    return found


def load_hwdb(
    paths: tuple[Path, ...] = HWDB_PATHS, rules: tuple[Path, ...] = UDEV_RULES_PATHS
) -> Hwdb:
    """Everything the installed libfprint says it handles, USB and SPI."""
    db = Hwdb()
    for p in paths:
        if p.is_file():
            db = parse_hwdb(p.read_text(encoding="utf-8", errors="replace"))
            db.path = p
            break
    for p in rules:
        if p.is_file():
            db.drivers |= parse_spi_rules(p.read_text(encoding="utf-8", errors="replace"))
            break
    return db


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def list_usb(root: Path = SYSFS_USB) -> list[Device]:
    devices: list[Device] = []
    if not root.is_dir():
        return devices
    for d in sorted(root.iterdir()):
        vid, pid = _read(d / "idVendor"), _read(d / "idProduct")
        if not vid or not pid:
            continue
        devices.append(
            Device(
                id=f"{vid}:{pid}".lower(),
                vendor_name=_read(d / "manufacturer"),
                product_name=_read(d / "product"),
                sysfs=str(d),
            )
        )
    return devices


def list_spi(root: Path = SYSFS_SPI) -> list[Device]:
    """SPI devices described by ACPI, which is how laptops expose SPI readers."""
    devices: list[Device] = []
    if not root.is_dir():
        return devices
    for d in sorted(root.iterdir()):
        if m := _ACPI_RE.match(_read(d / "modalias")):
            name = m.group(1)
            devices.append(Device(f"acpi:{name.lower()}", "", name.upper(), str(d), "SPI"))
    return devices


def classify(device: Device, catalog: dict[str, Entry], hwdb: Hwdb) -> Reader | None:
    """Return a Reader if the device is (or may be) a fingerprint reader, else None."""
    entry = catalog.get(device.id)
    driver = hwdb.drivers.get(device.id)
    if entry and entry.status == "community":
        # A community driver may also show up in the hwdb once installed; the catalog wins
        # because its risk flags matter more than "libfprint knows this id".
        hint = "Installed driver detected." if driver else "A community driver exists."
        return Reader(device, "community", driver, entry, hint)
    if driver:
        return Reader(device, "supported", driver, entry, "Handled by the installed libfprint.")
    if entry:
        return Reader(device, entry.status, None, entry, entry.notes)
    if device.id in hwdb.unsupported:
        return Reader(device, "unsupported", None, None, "Known to libfprint as unsupported.")
    if device.bus == "SPI":
        acpi = device.id.removeprefix("acpi:")
        for prefix, maker in LIKELY_SPI.items():
            if acpi.startswith(prefix):
                return Reader(
                    device, "unknown", None, None, f"{maker} SPI reader, not in the catalog yet."
                )
        return None
    vendor = LIKELY_VENDORS.get(device.id.split(":")[0])
    if vendor and re.search(r"finger|fp|biometric|touch", device.product_name, re.I):
        return Reader(device, "unknown", None, None, f"{vendor} device, not in the catalog yet.")
    return None


def find_readers(
    catalog: dict[str, Entry],
    hwdb: Hwdb | None = None,
    devices: list[Device] | None = None,
) -> list[Reader]:
    hwdb = hwdb if hwdb is not None else load_hwdb()
    devices = devices if devices is not None else [*list_usb(), *list_spi()]
    out = [r for d in devices if (r := classify(d, catalog, hwdb))]
    return out
