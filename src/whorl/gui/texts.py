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
EDGE_CHECK_TEXT = "First touch: checking what the reader does not recognize yet."
EDGE_SHIFT_TEXT = (
    "The reader already has this spot, or your finger covered too little of it. Stay on this "
    "part, but move slightly and press flat."
)
EDGE_KNOWN = "The reader already recognizes this part. Lift your finger and try the next one."
EDGE_ALL_KNOWN = "The reader already recognizes the sides of this finger. Nothing to add."
EDGE_NO_SLOT = "All ten finger names are in use. Delete a finger first."
EDGE_TEST = "Now test it. Touch the sensor with the sides and the lower part too."
PRACTICE_HIT = "Recognized. Lift your finger and touch again."
PRACTICE_MISS = "Not recognized. Lift your finger and touch the way you enrolled it."
PRACTICE_END = "Practice ended."


def practice_text(hits: int, total: int) -> str:
    if hits * 5 >= total * 4:
        return f"Recognized {hits} of {total} touches."
    return (
        f"Recognized {hits} of {total} touches. Practice again. If it stays low, delete this "
        "finger and enroll it again."
    )


def edge_practice_text(hits: int, total: int) -> str:
    return (
        f"Recognized {hits} of {total} touches. The sides are harder to recognize. "
        "Your natural touch is stored separately and stays as it was."
    )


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
