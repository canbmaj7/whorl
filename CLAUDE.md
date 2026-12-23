# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Status

M0 to M4 are implemented (2026-12-22): detection, catalog with pinned recipes, fprintd GUI, PAM manager, root helper, driver build/install. M5: Arch package recipe and docs exist; not released, not on the AUR. See `CHANGELOG.md`.

Layout of `src/whorl`: `detect.py`, `catalog.py`, `pam.py` (plan/apply, root-independent through `Paths`), `helper.py` (the only code that runs as root), `privileged.py` (pkexec client), `driver.py` (build as user), `report.py` (prefilled sensor report, sends nothing), `cli.py`, `gui/` (`fprintd.py` D-Bus client, `backend.py` enrollment, `guide.py` which part to scan next, `edges.py` where the sides are stored, `setup.py` PAM and driver jobs, `qml/`). System files live in `packaging/common`.

Whorl reports PAM files that were wired up by hand as `custom` and must keep refusing to edit them. The maintainer's own `sudo` and `polkit-1` have been managed by Whorl since 2026-12-23 (5 attempts; `sudo` waits for the finger, prompts wait 5 seconds; messages on).

## Commands

Python >= 3.11, managed with `uv` (build backend hatchling; the distribution is `whorl-cli`, the import name is `whorl`). CI (`.github/workflows/ci.yml`) runs the same lint/format/test steps.

- Setup: `uv sync --extra gui` (plain `uv sync` removes PySide6 and the GUI tests are skipped)
- Lint: `uv run ruff check .` · Format: `uv run ruff format .` (CI uses `--check`)
- All tests: `QT_QPA_PLATFORM=offscreen uv run --extra gui pytest` · Single test: `uv run pytest tests/test_cli.py::test_version_flag`
- Run: `uv run --extra gui whorl gui`, `uv run whorl detect`; validate the catalog: `uv run whorl catalog`
- Privileged actions only work from the installed package (`/usr/lib/whorl/whorl-helper`), never from the checkout.

## What Whorl is

A GUI + CLI wizard that takes a Linux user from "I have a fingerprint reader" to "my finger works for `sudo`, polkit prompts, the lock screen (and the password manager unlock in the browser)". It detects the sensor, checks whether libfprint supports it, installs a community driver from a curated catalog when it does not, enrolls fingers through fprintd, and toggles PAM integration with backups and one-click rollback. Name = "whorl", a fingerprint pattern.

The maintainer, Can, writes Turkish: reply in Turkish in chat, but keep all repo content (docs, code, issues, commits) in English because outside contributors are expected.

## Decisions already made (see docs/PLAN.md for reasoning)

- Whorl is an installer/manager, **not** a driver project. New drivers belong upstream (libfprint) or in community forks; Whorl only catalogs them. Exception by the maintainer's decision (2026-12-23): the `27c6:5125` driver is maintained in the separate repository `canbmaj7/libfprint-goodix5125` (local: `~/Projects/libfprint-goodix5125`, see its `MAINTAINING.md`); the recipe pins commits there, so never rewrite its history.
- Stack: Python + PySide6/QML for the GUI, one shared core library, a thin `whorl` CLI on top. fprintd is driven over its D-Bus API (`net.reactivated.Fprint`), never by shelling out to `fprintd-*` tools in library code.
- Privileged work (PAM files, package install, sensor key writes) goes through a small separate helper run via polkit/`pkexec`; the GUI process itself never runs as root.
- First target: Arch/CachyOS + KDE Plasma + Goodix `27c6:5125`. Other sensors/distros come through the catalog later. Packaging: AUR first (Flatpak is a poor fit because it must edit `/etc/pam.d`).
- Names (checked 2026-11-10): AUR package `whorl` is free; GitHub repo is `canbmaj7/whorl`; on PyPI the name `whorl` is taken by an empty placeholder (`0.0.0.dev20230915`), so publish the distribution as `whorl-cli` (free) or `whorl-fingerprint` and keep the import name `whorl`; npm `whorl` is an unrelated package (not needed). No Linux fingerprint tool or trademark called Whorl was found; official trademark registries (TÜRKPATENT, EUIPO, USPTO) were not searched, do that before any commercial use.
- Browser story is honest and limited: Chrome/Firefox on Linux do not use fprintd for password fields. Supported route = Bitwarden desktop "unlock with system authentication" (polkit) + browser extension. Never promise per-site fingerprint prompts.

## Safety invariants (never relax without the maintainer's explicit say-so)

- Never write a key or anything else to a sensor implicitly. Sensor writes (e.g. Goodix PSK) are irreversible, need an explicit, specific confirmation naming what is overwritten, and a log entry.
- No firmware flashing, ever. No telemetry. Never read, copy or upload enrolled fingerprint data or key files.
- Every edit of `/etc/pam.d/*` is preceded by a timestamped backup, uses `sufficient`, or one of the fixed blocks of `pam.block()` that behave the same (tested against the real libpam; password must keep working), and has a tested rollback. Verify the result with the user's existing session open: a broken PAM stack can lock out `sudo`; `pkexec` has its own stack and is the recovery path.
- Catalog entries must state `risk` flags honestly (`writes_key`, `replaces_system_package`).

## Working method

- Claude orchestrates; long or multi-file code is delegated to Antigravity (agy, `mcp__antigravity__*`, skill `agy-is-verme`); verify its output yourself (diff, lint, tests). Small fixes, git, SQL-like checks and verification stay with Claude.
- Independent reviews (security review of the PAM manager and the helper, review of the plan) go to a separate **Opus** subagent, not Fable (maintainer's decision, 2026-12-23): Agent tool, `model: "opus"`. Tell the maintainer before starting one. Ask for a read-only report with ranked findings and verify its claims.
- The test machine is the maintainer's laptop (HONOR MagicBook 14, CachyOS, 7 GB RAM): use `-j2` for compiles, do not run heavy builds in parallel.

## Next steps (handoff)

1. Measure false accepts: a finger that is not enrolled, 10 to 15 touches, with the driver's debug log on. No such run is in the log yet.
2. Release 0.1.0 and the AUR package (ask the maintainer first).
3. Repeat the independent security review after changes to `helper.py` or `pam.py`. Last ones: 2026-12-22, and 2026-12-23 for the settings; findings fixed.
4. M6: more sensors and distribution recipes, driven by issues.
