# Goodix 27c6:5125: unknown pairing key

This sensor talks to the computer over a channel protected by a pairing key stored in the sensor. If another system paired it first (usually Windows), the driver may not know that key. The reader is then detected but enrolling fails, and the fprintd journal says `hash differs`:

```
journalctl -u fprintd -b
```

The only known way out is to **overwrite the key in the sensor**.

- It is irreversible. The old key cannot be read out or restored.
- Windows Hello, or any other system paired with the old key, may stop working with the reader until it is set up again.
- It was done on one HONOR MagicBook 14. There is no guarantee for other machines.

**Whorl never writes this key, and there is no button for it.** If you decide to do it, read the driver's own documentation and the record of the one successful write in [the field notes](field-notes-27c6-5125.md#pairing-key) first.
