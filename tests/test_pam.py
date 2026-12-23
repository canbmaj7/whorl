"""PAM manager tests. Everything happens in a temporary root, never in /etc/pam.d."""

import ctypes
import ctypes.util
import getpass
import itertools
from pathlib import Path

import pytest

from whorl import helper, pam

RULE = pam.block(pam.PLACES["sudo"], pam.Options())[0]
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
    assert "+" + RULE in change.diff()
    pam.apply(change, paths)
    lines = (paths.etc / "sudo").read_text().splitlines()
    assert lines[1:5] == [pam.BEGIN, RULE, pam.END, "auth\t\tinclude\t\tsystem-auth"]
    assert "sufficient" in RULE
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
    assert result.index(RULE) < result.index("@include common-auth")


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
        helper.do_pam("enable", "sudo", change.digest, paths, str(pam.Options()))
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


# -- settings -----------------------------------------------------------------------------

OLD_WAY = pam.Options(tries=5, wait=pam.FOREVER, messages=True)
ALL_BLOCKS = [
    (place, pam.Options(tries, wait, messages))
    for place in ("sudo", "polkit")
    for tries in range(1, 6)
    for wait in pam.PLACES[place].waits
    for messages in (False, True)
]


def test_settings_change_in_place_and_disable_restores_the_file(paths):
    pam.apply(pam.plan_enable("sudo", paths), paths)
    assert pam.status("sudo", paths).options == pam.Options()
    with pytest.raises(pam.PamError, match="already"):
        pam.plan_enable("sudo", paths)
    pam.apply(pam.plan_enable("sudo", paths, OLD_WAY), paths)
    text = (paths.etc / "sudo").read_text()
    assert text.count(pam.BEGIN) == text.count(pam.END) == 1 and text.count("pam_fprintd") == 5
    assert pam.status("sudo", paths).options == OLD_WAY
    pam.apply(pam.plan_disable("sudo", paths), paths)
    assert (paths.etc / "sudo").read_text() == SUDO


def test_changed_settings_keep_the_created_mark(paths):
    pam.apply(pam.plan_enable("polkit", paths), paths)
    pam.apply(pam.plan_enable("polkit", paths, pam.Options(5, 5, True)), paths)
    pam.apply(pam.plan_disable("polkit", paths), paths)
    assert not (paths.etc / "polkit-1").exists()


@pytest.mark.parametrize("rule", ["auth required pam_u2f.so\n", "auth required pam_unix.so\n"])
def test_settings_are_not_changed_after_rules_were_added_above(paths, rule):
    pam.apply(pam.plan_enable("sudo", paths), paths)
    file = paths.etc / "sudo"
    file.write_text(rule + file.read_text())
    with pytest.raises(pam.PamError):
        pam.plan_enable("sudo", paths, OLD_WAY)


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "tries=2,wait=10",
        "tries=2,wait=10,messages=on\n",
        "tries=2,wait=10,messages=on\nauth sufficient pam_permit.so",
        "tries=\u0662,wait=10,messages=on",
        "tries=22,wait=10,messages=on",
    ],
)
def test_malformed_settings(bad):
    with pytest.raises(pam.PamError):
        pam.Options.parse(bad)


@pytest.mark.parametrize(
    ("place", "options"),
    [
        ("sudo", pam.Options(0, 10)),
        ("sudo", pam.Options(6, 10)),
        ("sudo", pam.Options(2, 11)),
        ("polkit", pam.Options(2, pam.FOREVER)),  # a dialog has no way out of an endless wait
    ],
)
def test_impossible_settings(paths, place, options):
    assert pam.Options.parse(str(OLD_WAY)) == OLD_WAY
    with pytest.raises(pam.PamError):
        pam.plan_enable(place, paths, options)


def test_edited_block_is_refused(paths):
    pam.apply(pam.plan_enable("sudo", paths, OLD_WAY), paths)
    file = paths.etc / "sudo"
    file.write_text(file.read_text().replace("default=2]", "default=1]"))
    assert state("sudo", paths) == "unavailable"


class _Message(ctypes.Structure):
    _fields_ = [("style", ctypes.c_int), ("text", ctypes.c_char_p)]


_CONV = ctypes.CFUNCTYPE(
    ctypes.c_int,
    ctypes.c_int,
    ctypes.POINTER(ctypes.POINTER(_Message)),
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.c_void_p,
)


class _Conv(ctypes.Structure):
    _fields_ = [("conv", _CONV), ("data", ctypes.c_void_p)]


def _run_stack(folder: Path, text: str) -> tuple[bool, bool, list[str]]:
    """Run a stack with the real libpam, as sudo does (silent). Nothing outside ``folder``."""
    libpam, libc = ctypes.CDLL(ctypes.util.find_library("pam")), ctypes.CDLL(None)
    libc.calloc.restype = ctypes.c_void_p
    shown: list[str] = []

    def talk(count, messages, answers, _data):
        answers[0] = libc.calloc(count, 16)
        shown.extend(messages[i].contents.text.decode() for i in range(count))
        return 0

    conv, handle = _Conv(_CONV(talk), None), ctypes.c_void_p()
    (folder / "stack").write_text(text)
    user = getpass.getuser().encode()
    assert not libpam.pam_start_confdir(
        b"stack", user, ctypes.byref(conv), str(folder).encode(), ctypes.byref(handle)
    )
    result = libpam.pam_authenticate(handle, 0x8000)
    cred = libpam.pam_setcred(handle, 0x2)
    libpam.pam_end(handle, result)
    return result == 0, cred == 0, shown


needs_libpam = pytest.mark.skipif(
    not [*Path("/").glob("usr/lib*/**/security/pam_debug.so")]
    or not hasattr(ctypes.CDLL(ctypes.util.find_library("pam")), "pam_start_confdir"),
    reason="needs libpam with pam_debug",
)


@needs_libpam
@pytest.mark.parametrize("messages", [False, True])
@pytest.mark.parametrize("place", ["sudo", "polkit"])
def test_every_outcome_with_the_real_libpam(tmp_path, place, messages):
    """A finger must be enough, and without one only the password may decide."""
    for tries in range(1, 6):
        rules = pam.block(pam.PLACES[place], pam.Options(tries, 10, messages))
        fingers = [i for i, r in enumerate(rules) if "pam_fprintd" in r]
        # Each scan: wrong finger, no reader or time is up, module failure. Then maybe a match.
        for misses in range(len(fingers) + 1):
            for bad in itertools.product(
                ("maxtries", "authinfo_unavail", "module_unknown"), repeat=min(misses, 2)
            ):
                for password in ("success", "auth_err"):
                    results = [*(["maxtries"] * (misses - len(bad))), *bad]
                    match = misses < len(fingers) and "authinfo_unavail" not in bad
                    results += ["success"] * (len(fingers) - misses)
                    lines = list(rules)
                    for index, result in zip(fingers, results, strict=True):
                        head = lines[index].split("pam_fprintd.so")[0]
                        lines[index] = f"{head}pam_debug.so auth={result} cred=success"
                    lines.append(f"auth required pam_debug.so auth={password} cred=success")
                    ok, cred, shown = _run_stack(tmp_path, "\n".join(lines) + "\n")
                    case = (tries, results, password)
                    assert ok == (match or password == "success"), case
                    assert cred or not ok, case
                    assert ("Fingerprint matched" in shown) == (
                        match and messages and place == "sudo"
                    ), case
                    if messages and "authinfo_unavail" not in bad:
                        left = [f"{n} attempt{'s' * (n > 1)} left" for n in range(tries - 1, 0, -1)]
                        assert [x for x in shown if "left" in x] == left[:misses], case


# Password rules that do not record a failure themselves. Nothing in Whorl's block may count as
# a success then, or a wrong finger followed by a wrong password would be let in.
LAX_ENDINGS = [
    "auth sufficient pam_debug.so auth=auth_err\n",
    "auth [success=1 default=ignore] pam_debug.so auth=auth_err\n",
    "auth include password\n",
]


@needs_libpam
@pytest.mark.parametrize("ending", LAX_ENDINGS)
@pytest.mark.parametrize("place", ["sudo", "polkit"])
@pytest.mark.parametrize("finger", ["maxtries", "authinfo_unavail", "auth_err", None])
def test_nothing_but_a_finger_or_the_password_counts(tmp_path, place, ending, finger):
    (tmp_path / "password").write_text("auth sufficient pam_debug.so auth=auth_err\n")
    for tries, messages in itertools.product(range(1, 6), (False, True)):
        lines = []
        for rule in pam.block(pam.PLACES[place], pam.Options(tries, 10, messages)):
            head, found, _ = rule.partition("pam_fprintd.so")
            stand_in = f"pam_debug.so auth={finger}" if finger else "pam_does_not_exist.so"
            lines.append(head + stand_in if found else rule)
        ok, _cred, _shown = _run_stack(tmp_path, "\n".join(lines) + "\n" + ending)
        assert not ok, (tries, messages)
