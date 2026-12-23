# Changelog

## Unreleased (0.1.0)

First usable version.

- `whorl detect`: find USB and SPI readers and check them against the installed libfprint and the catalog.
- GUI: enroll, test and delete fingers through fprintd. A driver failure on a sensor that needs a pairing key points to the guide.
- Enrolling shows which part of the finger to place next, so that more of it is covered.
- The interface follows the system language: English, German, French, Spanish, Turkish.
- `whorl pam` and the **Use it** page: accept the fingerprint for `sudo` and polkit prompts. Exact diff before each change, backup, rollback. PAM files that were set up by hand are detected and left alone.
- `whorl driver`: build and install a community driver from a recipe pinned to commits, and go back to the distribution's package. First recipe: Goodix `27c6:5125` on Arch.
- `whorl report` and **Report this reader…**: prepare a public sensor report. Nothing is sent until you submit it yourself.
- Privileged helper started through polkit, with a fixed list of actions and a log.
- Arch package (`packaging/arch`).
