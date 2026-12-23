# Whorl

**Fingerprint setup for Linux, from sensor to `sudo`.**

<p align="center"><img src="docs/media/enroll.gif" width="720" alt="Enrolling a finger in Whorl: a large fingerprint fills up with every touch, first the middle, then the edges"></p>

Whorl is a wizard (GUI and CLI) that gets a fingerprint reader working on Linux and wires it into the places you actually use it: terminal (`sudo`), polkit prompts, the lock screen, and, through a password manager, the browser.

> **Status: early.** 0.1.0 is the first release, with a package for Arch and derivatives. It has been developed and tested on one laptop; sensor reports and testers are very welcome.

## Why

Many fingerprint readers are not supported by upstream libfprint. Working drivers exist as scattered community forks, and nothing tells you which one fits your sensor, what it replaces on your system, or what it writes to the device. Then you still need to edit PAM by hand without locking yourself out. Whorl makes that a guided, reversible process.

## What it does

1. **Detects** your reader and tells you whether it is supported, has a community driver, or is unsupported.
2. **Installs a community driver** from a curated catalog. Sources are pinned to exact commits, every step is shown first, and you can go back to your distribution's package.
3. **Enrolls** your fingers the way a phone does: first the middle, then the edges, with a picture that shows where to put the finger next. Parts that are hard to read are put off instead of blocking you.
4. **Switches fingerprint login on or off** for `sudo` and polkit prompts. You see the exact change, a backup is made, and rollback is one click. The lock screen is reported, since KDE and GNOME bring their own support.
5. **Guides** you to [biometric unlock of a password manager](docs/browser.md) for the browser.

The interface follows your system language: English, German, French, Spanish and Turkish.

Attempts, waiting time and messages can be set for `sudo` and system prompts.

| Find the reader | Choose fingers | Choose where to use it |
| --- | --- | --- |
| ![The sensor page with a Goodix reader and its community driver](docs/media/sensor.png) | ![The fingers page with two hands to pick from](docs/media/fingers.png) | ![The page with switches for sudo and system prompts](docs/media/use.png) |

## Install

Arch and derivatives: download `whorl-0.1.0-1-any.pkg.tar.zst` from the [latest release](https://github.com/canbmaj7/whorl/releases/latest) and install it:

```
sudo pacman -U whorl-0.1.0-1-any.pkg.tar.zst
```

Or build the current state yourself:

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

- Contain sensor drivers. They belong upstream in libfprint; until one is there, Whorl installs a community version from its catalog.
- Flash firmware. Ever.
- Write a pairing key to your sensor. If yours needs one, [this page](docs/pairing-key.md) explains why it is your decision.
- Change the login screen, where a finger would leave your password wallet locked.
- Promise per-website fingerprint prompts in Chrome or Firefox; [Linux browsers do not support that today](docs/browser.md).

## First target

Arch/CachyOS + KDE Plasma + Goodix `27c6:5125`. The driver for it is maintained in [libfprint-goodix5125](https://github.com/canbmaj7/libfprint-goodix5125), based on RuVl's work. Field notes from the first working install: [`docs/field-notes-27c6-5125.md`](docs/field-notes-27c6-5125.md).

## Contributing

- Have a fingerprint reader? Run `whorl report`, which prepares the text and a link and sends nothing, or open a **Sensor report** issue yourself (works / does not work, `lsusb` line, distro). That is how the catalog grows.
- Read [`CONTRIBUTING.md`](CONTRIBUTING.md) and the [plan](docs/PLAN.md).
- Security issues: see [`SECURITY.md`](SECURITY.md).

## License

GPL-3.0-or-later. See [`LICENSE`](LICENSE).
