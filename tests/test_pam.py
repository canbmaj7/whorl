"""PAM manager tests. Everything happens in a temporary root, never in /etc/pam.d."""

from pathlib import Path

import pytest

from whorl import helper, pam

SUDO = "#%PAM-1.0\nauth\t\tinclude\t\tsystem-auth\naccount\t\tinclude\t\tsystem-auth\n"
POLKIT = "#%PAM-1.0\n\nauth       include      system-auth\naccount    include      system-auth\n"
SYSTEM_AUTH = "auth required pam_unix.so try_first_pass nullok\n"


@pytest.fixture
def paths(tmp_path: Path) -> pam.Paths:
    p = pam.Paths(tmp_path)
    p.etc.mkdir(parents=True)
    p.vendor.mkdir(parents=True)
    module = tmp_path / "usr/lib/security/pam_fprintd.so"
    module.parent.mkdir(parents=True)
    module.touch()
    (p.etc / "sudo").write_text(SUDO)
    (p.etc / "system-auth").write_text(SYSTEM_AUTH)
    (p.vendor / "polkit-1").write_text(POLKIT)
    return p


def state(place: str, paths: pam.Paths) -> str:
    return pam.status(place, paths).state


def test_enable_then_disable_restores_the_exact_file(paths):
    change = pam.plan_enable("sudo", paths)
    assert (paths.etc / "sudo").read_text() == SUDO  # planning never writes
    assert "+" + pam.RULE in change.diff()
    pam.apply(change, paths)
    lines = (paths.etc / "sudo").read_text().splitlines()
    assert lines[1:5] == [pam.BEGIN, pam.RULE, pam.END, "auth\t\tinclude\t\tsystem-auth"]
    assert "sufficient" in pam.RULE
    assert state("sudo", paths) == "on"
    pam.apply(pam.plan_disable("sudo", paths), paths)
    assert (paths.etc / "sudo").read_text() == SUDO


def test_vendor_file_is_copied_and_removed_again(paths):
    pam.apply(pam.plan_enable("polkit", paths), paths)
    assert (paths.vendor / "polkit-1").read_text() == POLKIT
    assert state("polkit", paths) == "on"
    pam.apply(pam.plan_disable("polkit", paths), paths)
    assert not (paths.etc / "polkit-1").exists()
    assert state("polkit", paths) == "off"


def test_created_file_edited_by_user_is_kept_on_disable(paths):
    pam.apply(pam.plan_enable("polkit", paths), paths)
    file = paths.etc / "polkit-1"
    file.write_text(file.read_text() + "# my note\n")
    pam.apply(pam.plan_disable("polkit", paths), paths)
    assert file.read_text() == POLKIT + "# my note\n"


def test_file_mode_is_preserved(paths):
    (paths.etc / "sudo").chmod(0o600)
    pam.apply(pam.plan_enable("sudo", paths), paths)
    assert (paths.etc / "sudo").stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize(
    "text",
    [
        # Counted jumps: inserting or removing a line here could break authentication.
        "auth [success=1 default=ignore] pam_fprintd.so max-tries=1\n" + SUDO,
        "-auth required pam_fprintd.so\n" + SUDO,
    ],
)
def test_hand_made_setup_is_never_edited(paths, text):
    (paths.etc / "sudo").write_text(text)
    assert state("sudo", paths) == "custom"
    for planner in (pam.plan_enable, pam.plan_disable):
        with pytest.raises(pam.PamError):
            planner("sudo", paths)


def test_fprintd_in_an_included_file_counts(paths):
    (paths.etc / "system-auth").write_text("auth sufficient pam_fprintd.so\n" + SYSTEM_AUTH)
    assert state("sudo", paths) == "custom"
    (paths.etc / "system-auth").write_text("# auth sufficient pam_fprintd.so\n" + SYSTEM_AUTH)
    assert state("sudo", paths) == "off"


def test_include_loop_terminates(paths):
    (paths.etc / "system-auth").write_text("auth include sudo\nauth include system-auth\n")
    assert state("sudo", paths) == "off"


def test_debian_style_include(paths):
    text = "#%PAM-1.0\n@include common-auth\n@include common-account\n"
    (paths.etc / "sudo").write_text(text)
    (paths.etc / "common-auth").write_text("auth [success=1 default=ignore] pam_unix.so\n")
    (paths.etc / "common-account").write_text("account required pam_unix.so\n")
    result = pam.plan_enable("sudo", paths).result
    assert result.index(pam.RULE) < result.index("@include common-auth")


def test_damaged_or_edited_block_and_symlink_are_refused(paths):
    file = paths.etc / "sudo"
    file.write_text(f"{pam.BEGIN}\n{SUDO}")
    assert state("sudo", paths) == "unavailable"
    file.write_text(f"{pam.BEGIN}\nauth sufficient pam_permit.so\n{pam.END}\n{SUDO}")
    assert state("sudo", paths) == "unavailable"
    file.unlink()
    file.symlink_to("system-auth")
    assert state("sudo", paths) == "unavailable"
    with pytest.raises(pam.PamError):
        pam.plan_enable("sudo", paths)


def test_no_auth_rule_or_module_missing(paths, tmp_path):
    (paths.etc / "sudo").write_text("account include system-auth\n")
    with pytest.raises(pam.PamError):
        pam.plan_enable("sudo", paths)
    (tmp_path / "usr/lib/security/pam_fprintd.so").unlink()
    assert {s.state for s in pam.all_status(paths)} == {"unavailable"}


def test_lock_screen_is_report_only(paths):
    assert state("lockscreen", paths) == "unavailable"
    (paths.vendor / "kde-fingerprint").write_text("-auth required pam_fprintd.so\n")
    assert state("lockscreen", paths) == "builtin"
    with pytest.raises(pam.PamError):
        pam.plan_enable("lockscreen", paths)


def test_rollback_and_rollback_of_the_rollback(paths):
    first = pam.apply(pam.plan_enable("sudo", paths), paths)
    second = pam.apply(pam.plan_rollback(first, paths), paths)
    assert (paths.etc / "sudo").read_text() == SUDO
    pam.apply(pam.plan_rollback(second, paths), paths)
    assert state("sudo", paths) == "on"
    assert [b.id for b in pam.list_backups(paths)][-1] == first


def test_rollback_of_created_file_removes_it(paths):
    backup = pam.apply(pam.plan_enable("polkit", paths), paths)
    pam.apply(pam.plan_rollback(backup, paths), paths)
    assert not (paths.etc / "polkit-1").exists()


@pytest.mark.parametrize("bad", ["../../etc/shadow", "sudo", "sshd.20260101T000000000000Z", ""])
def test_bad_backup_ids(paths, bad):
    with pytest.raises(pam.PamError):
        pam.plan_rollback(bad, paths)


def test_change_between_plan_and_apply_is_refused(paths):
    change = pam.plan_enable("sudo", paths)
    (paths.etc / "sudo").write_text(SUDO + "# edited\n")
    with pytest.raises(pam.PamError):
        pam.apply(change, paths)
    with pytest.raises(helper.HelperError):
        helper.do_pam("enable", "sudo", change.digest, paths)
    assert (paths.etc / "sudo").read_text() == SUDO + "# edited\n"


def test_failed_write_restores_the_old_file(paths, monkeypatch):
    change = pam.plan_enable("sudo", paths)
    real, calls = pam._put, []

    def broken(path, text):
        calls.append(text)
        real(path, "garbage\n" if len(calls) == 1 else text)

    monkeypatch.setattr(pam, "_put", broken)
    with pytest.raises(pam.PamError, match="restored"):
        pam.apply(change, paths)
    assert (paths.etc / "sudo").read_text() == SUDO
    assert not [p for p in paths.etc.iterdir() if p.name.startswith(".")]


def test_old_backups_are_pruned(paths, monkeypatch):
    monkeypatch.setattr(pam, "KEEP_BACKUPS", 3)
    for _ in range(3):
        pam.apply(pam.plan_enable("sudo", paths), paths)
        pam.apply(pam.plan_disable("sudo", paths), paths)
    assert len(pam.list_backups(paths)) == 3


def test_indented_first_rule_keeps_jumps_intact(paths):
    text = (
        "  auth [success=1 default=ignore] pam_unix.so\n"
        "auth requisite pam_deny.so\nauth required pam_permit.so\n"
    )
    (paths.etc / "sudo").write_text(text)
    # The block must come before the jump, never between it and its target.
    assert pam.plan_enable("sudo", paths).result.endswith(f"{pam.END}\n{text}")


@pytest.mark.parametrize("where", ["sudo", "system-auth"])
@pytest.mark.parametrize(
    "rule",
    [
        "auth required pam_u2f.so cue\n",
        "  auth [success=ok default=die] /usr/lib/security/pam_google_authenticator.so\n",
        "auth required \\\n pam_wheel.so\n",
        "auth include /etc/other\n",
        "auth include missing-file\n",
    ],
)
def test_stack_with_more_than_a_password_is_refused(paths, where, rule):
    file = paths.etc / where
    file.write_text(rule + file.read_text())
    assert state("sudo", paths) == "unavailable"
    with pytest.raises(pam.PamError):
        pam.plan_enable("sudo", paths)


def test_rule_split_over_lines(paths):
    (paths.etc / "sudo").write_text("auth sufficient \\\n pam_fprintd.so\n" + SUDO)
    assert state("sudo", paths) == "custom"
    (paths.etc / "sudo").write_text("auth required \\\n pam_unix.so\n")
    assert state("sudo", paths) == "unavailable"


def test_backup_keeps_the_file_mode(paths):
    (paths.etc / "sudo").chmod(0o600)
    backup = pam.apply(pam.plan_enable("sudo", paths), paths)
    assert (paths.backups / f"{backup}.pam").stat().st_mode & 0o777 == 0o600
