# Fingerprint in the browser

Chrome and Firefox on Linux do not ask fprintd for a fingerprint, neither for saved passwords nor for passkeys. There is no setting for it, so Whorl cannot switch it on.

What works is a password manager that unlocks through **system authentication** (polkit). With polkit accepting your fingerprint, unlocking the vault becomes a touch.

## Bitwarden

1. In Whorl, open **Use it** and switch on **System prompts (polkit)**, or run `whorl pam enable polkit`.
2. Install the Bitwarden **desktop app** from your distribution's packages. Sandboxed builds (Flatpak, Snap) may not be able to register the polkit action or talk to the browser.
3. In the desktop app's settings, turn on **Unlock with system authentication**. It may ask to install a polkit policy; that is expected.
4. Also turn on **Allow browser integration**.
5. In the browser extension's settings, under account security, turn on **Unlock with biometrics** and approve the request in the desktop app.

The desktop app must be running for the extension to unlock this way. Menu names change between versions; Bitwarden's own help pages are authoritative.

## Google and other accounts with passkeys

Signing in to Google with the fingerprint reader does not work in Chrome on Linux by itself: the browser has no built-in passkey store that uses the reader (checked in December 2026).

There are young third-party projects that add one. They pretend to be a USB security key, keep the passkeys in the computer's TPM chip, and ask fprintd for a finger. Examples are [passkey-shim](https://github.com/asp24/passkey-shim) and [linux-tpm-fido-passkeys](https://github.com/idruvau5/linux-tpm-fido-passkeys). Whorl's maintainer has **not** tested or reviewed them. If you try one, keep another way to sign in to every account: a lost TPM key cannot be recovered.

A password manager that stores passkeys, unlocked as described above, is the calmer choice.

## What this does not do

- It does not fill in a website's login without the password manager.
- It does not replace the master password. You still need it after logging out of Bitwarden, and sometimes after a restart.
