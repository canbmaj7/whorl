# Whorl

**Fingerprint setup for Linux, from sensor to `sudo`.**

Whorl is a wizard (GUI and CLI) that gets a fingerprint reader working on Linux and wires it into the places you actually use it: terminal (`sudo`), polkit prompts, the lock screen, and, through a password manager, the browser.

> **Status: early, 0.1.0 not released yet.** It runs from source and has an Arch package recipe. It has been developed on one laptop; sensor reports and testers are very welcome.

## Why

Many fingerprint readers are not supported by upstream libfprint. Working drivers exist as scattered community forks, and nothing tells you which one fits your sensor, what it replaces on your system, or what it writes to the device. Then you still need to edit PAM by hand without locking yourself out. Whorl makes that a guided, reversible process.

## What it does

1. **Detects** your reader and tells you whether it is supported, has a community driver, or is unsupported.
2. **Installs a community driver** from a curated catalog. Sources are pinned to exact commits, every step is shown first, and you can go back to your distribution's package.
3. **Enrolls** your fingers and tests that they work.
4. **Switches fingerprint login on or off** for `sudo` and polkit prompts. You see the exact change, a backup is made, and rollback is one click. The lock screen is reported, since KDE and GNOME bring their own support.
5. **Guides** you to [biometric unlock of a password manager](docs/browser.md) for the browser.

## Install

Arch and derivatives:

```
git clone https://github.com/canbmaj7/whorl
cd whorl/packaging/arch
makepkg -si
```

Then open **Whorl** from the menu, or use the terminal:

```
whorl detect
whorl driver info
whorl pam status
whorl pam enable sudo --dry-run
```

From source, for development: `uv sync --extra gui`, then `uv run --extra gui whorl gui`. Changing system settings needs the installed package, because the part that runs as root must not come from a folder your user can write to.

If something goes wrong: [recovery](docs/recovery.md).

## What it does not do

- Write sensor drivers (new drivers belong upstream in libfprint or in community forks; Whorl catalogs them).
- Flash firmware. Ever.
- Write a pairing key to your sensor. If yours needs one, [this page](docs/pairing-key.md) explains why it is your decision.
- Change the login screen, where a finger would leave your password wallet locked.
- Promise per-website fingerprint prompts in Chrome or Firefox; Linux browsers do not support that today.

## First target

Arch/CachyOS + KDE Plasma + Goodix `27c6:5125`. Field notes from the first working install: [`docs/field-notes-27c6-5125.md`](docs/field-notes-27c6-5125.md).

## Contributing

- Have a fingerprint reader? Run `whorl report`, which prepares the text and a link and sends nothing, or open a **Sensor report** issue yourself (works / does not work, `lsusb` line, distro). That is how the catalog grows.
- Read [`CONTRIBUTING.md`](CONTRIBUTING.md) and the [plan](docs/PLAN.md).
- Security issues: see [`SECURITY.md`](SECURITY.md).

## License

GPL-3.0-or-later. See [`LICENSE`](LICENSE).
