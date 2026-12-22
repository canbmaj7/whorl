# Fingerprint in the browser

Chrome and Firefox on Linux do not ask fprintd for a fingerprint, neither for saved passwords nor for passkeys. No tool can switch that on, and Whorl does not pretend to.

What works is a password manager that unlocks through **system authentication** (polkit). With polkit accepting your fingerprint, unlocking the vault becomes a touch.

## Bitwarden

1. In Whorl, open **Use it** and switch on **System prompts (polkit)**, or run `whorl pam enable polkit`.
2. Install the Bitwarden **desktop app** from your distribution's packages. Sandboxed builds (Flatpak, Snap) may not be able to register the polkit action or talk to the browser.
3. In the desktop app's settings, turn on **Unlock with system authentication**. It may ask to install a polkit policy; that is expected.
4. Also turn on **Allow browser integration**.
5. In the browser extension's settings, under account security, turn on **Unlock with biometrics** and approve the request in the desktop app.

The desktop app must be running for the extension to unlock this way. Menu names change between versions; Bitwarden's own help pages are authoritative.

## What this does not do

- It does not fill in a website's login without the password manager.
- It does not replace the master password. You still need it after logging out of Bitwarden, and sometimes after a restart.
