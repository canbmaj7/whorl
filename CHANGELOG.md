# Changelog

## Unreleased (0.1.0)

First usable version.

- `whorl detect`: find USB and SPI readers and check them against the installed libfprint and the catalog.
- GUI: enroll, test and delete fingers through fprintd. A driver failure on a sensor that needs a pairing key points to the guide.
- Enrolling guides the finger: first the natural touch, then small shifts around it. When the Goodix driver asks for another spot, Whorl says so instead of "not centered".
- **Add the sides**: enroll the sides and the lower part of a finger as a second fingerprint, so that the natural touch keeps its own. Offered for drivers that compare a touch with all enrolled fingerprints.
- After enrolling, a practice round of five touches shows how often the finger is recognized. **Practice** repeats it at any time.
- Fixes shipped with the Goodix `27c6:5125` recipe (`data/patches`): no calibration under a resting finger, results without waiting for the finger to lift, up to three frames per touch. **Build again…** rebuilds an installed driver.
- The interface follows the system language: English, German, French, Spanish, Turkish.
- `whorl pam` and the **Use it** page: accept the fingerprint for `sudo` and polkit prompts. Exact diff before each change, backup, rollback. PAM files that were set up by hand are detected and left alone.
- `whorl driver`: build and install a community driver from a recipe pinned to commits, and go back to the distribution's package. First recipe: Goodix `27c6:5125` on Arch.
- `whorl report` and **Report this reader…**: prepare a public sensor report. Nothing is sent until you submit it yourself.
- Privileged helper started through polkit, with a fixed list of actions and a log.
- Arch package (`packaging/arch`).
