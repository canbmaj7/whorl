"""User-facing wording: fprintd result codes, finger names, sensor states and risk flags."""

from __future__ import annotations

FINGERS = {
    "left-little-finger": "Left little finger",
    "left-ring-finger": "Left ring finger",
    "left-middle-finger": "Left middle finger",
    "left-index-finger": "Left index finger",
    "left-thumb": "Left thumb",
    "right-thumb": "Right thumb",
    "right-index-finger": "Right index finger",
    "right-middle-finger": "Right middle finger",
    "right-ring-finger": "Right ring finger",
    "right-little-finger": "Right little finger",
}

STATE_LABELS = {
    "supported": "Supported",
    "community": "Community driver",
    "unsupported": "Unsupported",
    "unknown": "Unknown reader",
}

RISK_LABELS = {
    "writes_key": "writes a key to the sensor",
    "replaces_system_package": "replaces a system package",
    "firmware_flash": "flashes firmware",
}

# Start of every message for fprintd's "Internal" error, which is how driver failures arrive.
INTERNAL_ERROR = "fprintd reported an internal error."

KEY_HINT = (
    "This sensor may already hold a pairing key from another system, usually Windows. The driver "
    "cannot use it then. Whorl does not change that key; the guide explains how to check and "
    "what the options are."
)

STATUS_TEXT = {
    "enroll-completed": "Fingerprint saved.",
    "enroll-failed": "Enrollment failed. Please try again.",
    "enroll-stage-passed": "Good. Lift your finger, then place it again.",
    "enroll-retry-scan": "That scan did not work. Try again.",
    "enroll-swipe-too-short": "The swipe was too short. Try again, a little slower.",
    "enroll-finger-not-centered": "Not centered. Place your finger on the middle of the sensor.",
    "enroll-remove-and-retry": "Lift your finger and place it again.",
    "enroll-data-full": "The reader has no room for more fingerprints. Delete some first.",
    "enroll-disconnected": "The fingerprint reader was disconnected.",
    "enroll-duplicate": "This fingerprint is already enrolled, possibly as another finger.",
    "enroll-unknown-error": "The reader reported an unknown error during enrollment.",
    "verify-match": "Match. Your fingerprint works.",
    "verify-no-match": "No match. That finger was not recognized.",
    "verify-retry-scan": "That scan did not work. Try again.",
    "verify-swipe-too-short": "The swipe was too short. Try again, a little slower.",
    "verify-finger-not-centered": "Not centered. Place your finger on the middle of the sensor.",
    "verify-remove-and-retry": "Lift your finger and place it again.",
    "verify-disconnected": "The fingerprint reader was disconnected.",
    "verify-unknown-error": "The reader reported an unknown error during the test.",
}


# Drivers with ``retry_means_shift`` in the catalog send "not centered" for these two cases.
SHIFT_TEXT = (
    "The reader already has this spot, or your finger covered too little of it. Move it slightly, "
    "as shown, and lay it flat."
)
CHECK_TEXT = "First touch: checking that this finger is not enrolled yet."
EDGE_CHECK_TEXT = "The middle is done. Now the rest of the finger, as shown."
EDGE_FLAT = "That was a part the reader knows already. Roll your finger further, as shown."
EDGE_SHIFT_TEXT = (
    "The reader already has this spot, or your finger covered too little of it. Stay on this "
    "part, but move slightly and press flat."
)
EDGE_ALL_KNOWN = "The reader already recognizes the sides of this finger. Nothing to add."
EDGE_MOVE = "That part is difficult to read. Try this one first."
FIRM_TEXT = (
    "Press a little more firmly and hold still for a moment. Wipe your finger if it is damp."
)
EDGE_NO_SLOT = "All ten finger names are in use. Delete a finger first."
EDGE_SAVED = "Your finger is ready, with its sides."
SAVED_NO_SIDES = "The middle of the finger is saved and works. The sides are missing."


def status_text(code: str) -> str:
    """Human wording for an fprintd EnrollStatus / VerifyStatus result code."""
    return STATUS_TEXT.get(code, f"Unexpected status from the reader: {code}")


def finger_label(finger: str) -> str:
    return FINGERS.get(finger, finger)


def prompt(scan_type: str, finger: str, testing: bool = False) -> str:
    """First instruction shown when a scan starts."""
    swipe = scan_type == "swipe"
    if testing:
        if swipe:
            return "Now test it. Swipe an enrolled finger across the sensor."
        return "Now test it. Touch the sensor with an enrolled finger."
    if swipe:
        return f"Swipe this finger across the sensor: {finger_label(finger)}."
    return f"Touch the sensor with this finger: {finger_label(finger)}."
