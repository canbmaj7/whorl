"""Driver recipe, helper and CLI tests. No network, no pacman changes, no root."""

import hashlib
import io
import subprocess
from pathlib import Path
from threading import Event

import pytest

from whorl import catalog, driver, helper, pam, privileged
from whorl.cli import main

ENTRY = catalog.load()["27c6:5125"]
RECIPE = ENTRY.recipes["arch"]


def test_distro_family(tmp_path: Path):
    f = tmp_path / "os-release"
    f.write_text('NAME="CachyOS"\nID=cachyos\nID_LIKE="arch"\n')
    assert driver.distro_family(f) == "arch"
    f.write_text("ID=fedora\n")
    assert driver.distro_family(f) == "fedora"
    assert driver.recipe_for(ENTRY, "arch") is RECIPE
    assert driver.recipe_for(ENTRY, "fedora") is None


def test_describe_names_what_is_replaced_and_the_key_risk():
    text = " ".join(driver.describe(ENTRY, RECIPE))
    assert "REPLACES the system package libfprint" in text
    assert "irreversible" in text and RECIPE.source_commit[:12] in text


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (RECIPE.source_commit, "main"),
        ("https://gitlab", "ext::sh -c id https://gitlab"),
        ("package: libfprint-goodix5125-git", "package: --config"),
        ("path: packaging/arch", "path: ../../etc"),
        ("env_repo: LIBFPRINT", "env_repo: ld=LIBFPRINT"),
        ("replaces_system_package: true", "replaces_system_package: false"),
        ("[base-devel,", "[--asexplicit,"),
        ("goodix5125/0001-no", "../0001-no"),
    ],
)
def test_catalog_rejects_unsafe_recipes(old, new):
    text = catalog.default_path().read_text()
    assert old in text
    with pytest.raises(catalog.CatalogError):
        catalog.parse(text.replace(old, new))


def _repo(path: Path, name: str, content: str) -> str:
    def git(*args):
        cmd = ["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@t", *args]
        return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip()

    path.mkdir()
    git("init", "-q")
    (path / name).write_text(content)
    git("add", ".")
    git("commit", "-qm", "one")
    commit = git("rev-parse", "HEAD")
    (path / name).write_text("moved on\n")
    git("commit", "-qam", "two")
    return commit


def test_checkout_steps_select_the_pinned_commit(tmp_path: Path):
    commit = _repo(tmp_path / "remote", "file", "pinned\n")
    url = (tmp_path / "remote").as_uri()
    recipe = catalog.Recipe("p", "q", url, commit, url, commit, ".", "REPO", "BRANCH")
    work = tmp_path / "work"
    work.mkdir()
    *checkouts, make = driver.build_steps(recipe, work)
    for step in checkouts:
        driver._run_step(step, lambda _line: None, Event())
    assert (work / "source/file").read_text() == "pinned\n"
    assert "makepkg" in make.argv and make.env["BRANCH"] == driver.BRANCH


def test_shipped_fixes_are_applied_and_committed(tmp_path: Path, monkeypatch):
    commit = _repo(tmp_path / "remote", "file", "pinned\n")
    url = (tmp_path / "remote").as_uri()
    fix = tmp_path / "fix.patch"
    fix.write_text("Why.\n\n--- a/file\n+++ b/file\n@@ -1 +1 @@\n-pinned\n+fixed\n")
    monkeypatch.setattr(catalog, "patch_path", lambda _name: fix)
    recipe = catalog.Recipe(
        "p", "q", url, commit, url, commit, ".", "REPO", "BRANCH", patches=("d/fix.patch",)
    )
    work = tmp_path / "work"
    work.mkdir()
    for step in driver.build_steps(recipe, work)[:-1]:
        driver._run_step(step, lambda _line: None, Event())
    git = ("git", "-C", str(work / "source"), "show", f"{driver.BRANCH}:file")
    assert subprocess.run(git, capture_output=True, text=True).stdout == "fixed\n"


def test_every_patch_in_the_catalog_ships_and_explains_itself():
    names = [p for e in catalog.load().values() for r in e.recipes.values() for p in r.patches]
    assert names
    for name in names:
        text = catalog.patch_path(name).read_text()
        assert "License:" in text.split("diff --git")[0]
    assert any("fixes that Whorl ships" in line for line in driver.describe(ENTRY, RECIPE))


def test_step_failure_and_cancel(tmp_path: Path):
    out: list[str] = []
    fail = driver.Step("Boom", ("sh", "-c", "echo why; exit 3"), tmp_path, {})
    with pytest.raises(driver.DriverError, match="exit code 3"):
        driver._run_step(fail, out.append, Event())
    assert "why" in out
    cancel = Event()
    cancel.set()
    with pytest.raises(driver.DriverError, match="Cancelled"):
        driver._run_step(driver.Step("Slow", ("sleep", "30"), tmp_path, {}), out.append, cancel)


def test_receive_package_checks_content(tmp_path: Path):
    data, dest = b"package", tmp_path / "in"
    good = hashlib.sha256(data).hexdigest()
    helper.receive_package(io.BytesIO(data), good, dest)
    assert dest.read_bytes() == data
    with pytest.raises(helper.HelperError):
        helper.receive_package(io.BytesIO(b"other"), good, dest)
    assert not dest.exists()
    (tmp_path / "victim").write_text("keep")
    dest.symlink_to(tmp_path / "victim")
    with pytest.raises(OSError):
        helper.receive_package(io.BytesIO(data), good, dest)
    assert (tmp_path / "victim").read_text() == "keep"


@pytest.mark.parametrize(
    "args",
    [[], ["pam"], ["pam", "enable", "sudo"], ["sh", "-c", "id"], ["build-tools", "a", "b"]],
)
def test_helper_rejects_unknown_requests(args, capsys):
    assert helper.main(args) == 2
    assert "invalid request" in capsys.readouterr().err


@pytest.fixture
def fake_pkexec(tmp_path, monkeypatch):
    monkeypatch.setattr(privileged.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(privileged, "HELPER", tmp_path / "helper")
    seen = []

    def install(code=0, out=b"", err=b""):
        (tmp_path / "helper").touch()

        def run(argv, **_kwargs):
            seen.append(argv)
            return subprocess.CompletedProcess(argv, code, out, err)

        monkeypatch.setattr(privileged.subprocess, "run", run)
        return seen

    return install


def test_privileged_call(fake_pkexec):
    with pytest.raises(privileged.PrivilegedError, match="not installed"):
        privileged.call(["pam"])
    seen = fake_pkexec(out=b"fine\n")
    assert privileged.call(["pam", "x"]) == "fine"
    assert seen[0][0] == "pkexec" and seen[0][2:] == ["pam", "x"]
    fake_pkexec(code=126)
    with pytest.raises(privileged.PrivilegedError, match="cancelled"):
        privileged.call(["pam"])
    fake_pkexec(code=1, err=b"reason\n")
    with pytest.raises(privileged.PrivilegedError, match="reason"):
        privileged.call(["pam"])


@pytest.fixture
def planned(monkeypatch):
    change = pam.Change("sudo", "enable", "a\n", "b\n", "a\n", "b\n")
    monkeypatch.setattr(pam, "plan", lambda *_: change)
    calls = []
    monkeypatch.setattr(privileged, "call", lambda args, **_: calls.append(args) or "ok")
    return change, calls


def test_cli_pam_needs_confirmation(planned, monkeypatch, capsys):
    change, calls = planned
    assert main(["pam", "enable", "sudo", "--dry-run"]) == 0
    monkeypatch.setattr("builtins.input", lambda _q: "")
    assert main(["pam", "enable", "sudo"]) == 1
    assert calls == [] and "+b" in capsys.readouterr().out
    assert main(["pam", "enable", "sudo", "--yes"]) == 0
    assert calls == [["enable", "sudo", change.digest]]


def test_cli_status_catalog_and_errors(capsys, tmp_path):
    assert main(["pam", "status"]) == 0
    assert "sudo" in capsys.readouterr().out
    assert main(["catalog"]) == 0
    bad = tmp_path / "bad.yaml"
    bad.write_text("- {id: x}")
    assert main(["catalog", str(bad)]) == 1
    assert main(["driver", "info", "--sensor", "ffff:ffff"]) == 1
