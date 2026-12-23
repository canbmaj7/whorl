# Recovery

Whorl adds one marked block to a PAM file and leaves every other line alone:

```
# BEGIN whorl
auth       sufficient   pam_fprintd.so max-tries=2 timeout=10
# END whorl
```

`sufficient` means a matching finger is enough, and anything else continues to your password.

Under **Use it**, **Settings…** (or `whorl pam enable sudo --tries 5 --wait forever --messages`) changes the number of attempts, the time to wait, and whether the remaining attempts are shown. With messages the block has one rule per attempt and is longer, but the meaning is the same. Whorl only accepts the blocks it can write itself; one edited by hand is refused.

`--wait forever` exists for `sudo` only. Ctrl+C stops the wait. A dialog has no such way out, so system prompts always have a time limit.

A matching finger ends the check, so rules after the block are skipped. Two consequences:

- If the service also requires something besides the password (a security key, a one-time code, an access rule), Whorl refuses to edit it.
- An account locked by too many wrong passwords (`pam_faillock`) can still use `sudo` or polkit with an enrolled finger.

## Undo a change

- App: **Use it**, then switch it off, or **Restore…** under Backups.
- Terminal: `whorl pam disable sudo`, or `whorl pam backups` and `whorl pam rollback <backup>`.

`sudo` and `pkexec` have separate PAM files. If one is broken, the other still works, and Whorl itself uses `pkexec`.

## If `sudo` is broken

```
pkexec cp /var/lib/whorl/backups/pam/<newest sudo file>.pam /etc/pam.d/sudo
```

## If `pkexec` is broken

```
sudo whorl pam disable polkit
```

## If both are broken

Log in as root on a text console (Ctrl+Alt+F3), or boot a live USB and mount your system. Remove the block above from `/etc/pam.d/sudo` and `/etc/pam.d/polkit-1`. If the first line of the block says `(file created by whorl)`, you can delete that file: the packaged one in `/usr/lib/pam.d` takes over.

## Go back to the distribution's libfprint

```
whorl driver restore
```

or, without Whorl, `sudo pacman -S libfprint` and answer yes to replacing the community package.

## Logs

Every privileged action is recorded in `/var/lib/whorl/actions.log` and in the journal: `journalctl -t whorl-helper`.
