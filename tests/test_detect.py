from pathlib import Path

import pytest

from whorl import catalog, detect

FIX = Path(__file__).parent / "fixtures"
CAT = catalog.load()
HWDB = detect.parse_hwdb((FIX / "hwdb.txt").read_text())


def dev(id_: str, product: str = "") -> detect.Device:
    return detect.Device(id=id_, vendor_name="", product_name=product)


def test_hwdb_parse():
    assert HWDB.drivers == {"08ff:1600": "aes1610", "27c6:5125": "goodix5125"}
    assert HWDB.unsupported == {"047d:00f2", "006b:00da"}


def test_community_wins_over_hwdb_and_keeps_risk():
    r = detect.classify(dev("27c6:5125"), CAT, HWDB)
    assert r and r.state == "community"
    assert r.entry and r.entry.risk["writes_key"]
    assert r.libfprint_driver == "goodix5125"


def test_supported_only_in_hwdb():
    r = detect.classify(dev("08ff:1600"), CAT, HWDB)
    assert r and r.state == "supported" and r.libfprint_driver == "aes1610"


def test_unsupported_and_unknown_and_ignored():
    assert detect.classify(dev("047d:00f2"), CAT, HWDB).state == "unsupported"
    assert detect.classify(dev("27c6:9999", "Fingerprint Sensor"), CAT, HWDB).state == "unknown"
    assert detect.classify(dev("8087:0029", "Bluetooth"), CAT, HWDB) is None
    assert detect.classify(dev("27c6:9999", "Touch Display"), CAT, HWDB).state == "unknown"


def test_list_usb_reads_sysfs(tmp_path: Path):
    d = tmp_path / "3-3"
    d.mkdir()
    (d / "idVendor").write_text("27C6\n")
    (d / "idProduct").write_text("5125\n")
    (d / "product").write_text("Goodix Fingerprint Device\n")
    (tmp_path / "usb3").mkdir()  # no ids: skipped
    (only,) = detect.list_usb(tmp_path)
    assert only.id == "27c6:5125"


def test_spi_readers(tmp_path: Path):
    for name, alias in (("a", "acpi:ELAN7001:"), ("b", "acpi:GXFP5187:"), ("c", "acpi:CSC3551:")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "modalias").write_text(alias + "\n")
    (tmp_path / "d").mkdir()  # no modalias: skipped
    devices = detect.list_spi(tmp_path)
    assert [d.id for d in devices] == ["acpi:elan7001", "acpi:gxfp5187", "acpi:csc3551"]
    rule = 'ACTION=="add|change", SUBSYSTEM=="spi", ENV{MODALIAS}=="acpi:ELAN7001:", RUN+="x"\n'
    db = detect.Hwdb(drivers=detect.parse_spi_rules("# ENV{MODALIAS}==\"acpi:NOPE:\"\n" + rule))
    assert db.drivers == {"acpi:elan7001": "elanspi"}
    states = [r.state for r in detect.find_readers({}, db, devices)]
    assert states == ["supported", "unknown"]  # the audio amplifier is not a reader


def test_shipped_catalog_is_valid():
    assert "27c6:5125" in CAT


@pytest.mark.parametrize(
    "bad",
    [
        "- {id: 'zz', name: x, status: supported}",
        "- {id: 'aaaa:bbbb', name: x, status: nope}",
        "- {id: 'aaaa:bbbb', name: x, status: community}",
        "- {id: 'aaaa:bbbb', name: x, status: community, risk: {firmware_flash: true}}",
        "- {id: 'aaaa:bbbb', name: x, status: supported, risk: {bogus: true}}",
        "- {id: 'aaaa:bbbb', name: x, status: supported}\n"
        "- {id: 'AAAA:BBBB', name: y, status: supported}",
    ],
)
def test_catalog_rejects_bad_entries(bad: str):
    with pytest.raises(catalog.CatalogError):
        catalog.parse(bad)
