"""Where to put the finger next while enrolling.

Small readers see only a part of the fingertip, and matching works best when the touches of every
day resemble the enrolled ones. The driver author's data for the Goodix 27c6:5125 shows it: with
12 enrolled touches, 12 of 17 natural touches matched, but only 4 of 25 with other angles and
parts of the finger. So the guide stays around the natural spot and asks for small shifts.

fprintd does not report which part of the finger it saw: this is advice, not a check.
"""

from __future__ import annotations

AREAS = {
    "natural": "Touch the sensor the way you will every day.",
    "left": "Move your finger slightly to the left, just a few millimeters.",
    "lower": "Move your finger slightly down, just a few millimeters.",
    "right": "Move your finger slightly to the right, just a few millimeters.",
    "upper": "Move your finger slightly up, just a few millimeters.",
}
SHIFTS = ("left", "lower", "right", "upper")  # the order the Goodix driver asks for


def area(stage: int, stages: int, nudges: int = 0) -> str:
    """``nudges``: how often the reader asked for another spot."""
    natural = max(1, round(stages / 3))
    if stage < natural and nudges == 0:
        return "natural"
    each = max(1, (stages - natural) // len(SHIFTS))
    return SHIFTS[(max(0, stage - natural) // each + nudges) % len(SHIFTS)]
