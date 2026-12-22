"""Sensor report tests: right content, nothing private, nothing sent."""

from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from whorl import report
from whorl.detect import Device, Reader

TEMPLATE = Path(__file__).parents[1] / ".github/ISSUE_TEMPLATE/sensor-report.yml"


def test_report(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    (tmp_path / "sys_vendor").write_text("ACME\n")
    (tmp_path / "product_name").write_text("Book & Co 14\n")
    (tmp_path / "product_serial").write_text("SECRET123\n")
    (tmp_path / "os-release").write_text('PRETTY_NAME="Some Linux"\n')
    reader = Reader(Device("27c6:9999", "Goodix", "FP"), "unknown")
    made = report.create(reader, tmp_path, tmp_path / "os-release")
    url = urlsplit(made.url())
    fields = {k: v[0] for k, v in parse_qs(url.query).items()}
    assert (url.scheme, url.netloc) == ("https", "github.com")
    assert fields["usb-id"] == "27c6:9999" and fields["machine"] == "ACME Book & Co 14"
    assert fields["distro"] == "Some Linux, KDE"
    assert "SECRET123" not in made.text() + made.url()
    template = TEMPLATE.read_text()
    for name in set(fields) - {"template", "title"}:
        assert f"id: {name}\n" in template


def test_report_without_system_information(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("XDG_CURRENT_DESKTOP", raising=False)
    made = report.create(Reader(Device("a", "", ""), "unknown"), tmp_path, tmp_path / "none")
    assert made.machine == "unknown computer" and made.system == "unknown distribution"
