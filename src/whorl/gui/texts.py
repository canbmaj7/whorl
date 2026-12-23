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


def status_text(code: str) -> str:
    """Human wording for an fprintd EnrollStatus / VerifyStatus result code."""
    return STATUS_TEXT.get(code, f"Unexpected status from the reader: {code}")


def finger_label(finger: str) -> str:
    return FINGERS.get(finger, finger)


def finger_list() -> list[dict[str, str]]:
    return [{"id": fid, "label": label} for fid, label in FINGERS.items()]


def prompt(scan_type: str, finger: str, testing: bool = False) -> str:
    """First instruction shown when a scan starts."""
    who = "an enrolled finger" if testing else f"your {finger_label(finger).lower()}"
    if scan_type == "swipe":
        text = f"Swipe {who} across the sensor."
    else:
        text = f"Touch the sensor with {who}."
    return f"Now test it. {text}" if testing else text
