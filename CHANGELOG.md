# Changelog

## Unreleased (0.1.0)

First usable version.

- `whorl detect`: find USB and SPI readers and check them against the installed libfprint and the catalog.
- GUI: enroll, test and delete fingers through fprintd. A driver failure on a sensor that needs a pairing key points to the guide.
- Enrolling guides the finger: first the natural touch, then small shifts around it. When the Goodix driver asks for another spot, Whorl says so instead of "not centered".
- A second round follows by itself and scans the sides, the tip and the lower part of the finger, with its own animation. They are stored as a second fingerprint, so that the natural touch keeps its own. Only for drivers that compare a touch with all enrolled fingerprints.
- The Goodix `27c6:5125` recipe builds from [libfprint-goodix5125](https://github.com/canbmaj7/libfprint-goodix5125): no calibration under a resting finger, results without waiting for the lift, up to three frames per touch. **Build again…** rebuilds an installed driver.
- One calm page for enrolling: a large fingerprint that fills up. Parts that fail three times are put off, and repeated failures bring better advice.
- The interface follows the system language: English, German, French, Spanish, Turkish.
- `whorl pam` and the **Use it** page: accept the fingerprint for `sudo` and polkit prompts. Exact diff before each change, backup, rollback. Attempts, waiting time and messages can be set for each. PAM files that were set up by hand are detected and left alone.
- `whorl driver`: build and install a community driver from a recipe pinned to commits, and go back to the distribution's package. First recipe: Goodix `27c6:5125` on Arch.
- `whorl report` and **Report this reader…**: prepare a public sensor report. Nothing is sent until you submit it yourself.
- Privileged helper started through polkit, with a fixed list of actions and a log.
- Arch package (`packaging/arch`).
