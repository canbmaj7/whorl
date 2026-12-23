"""Which part of the finger to show next while enrolling.

fprintd only reports that a scan was accepted, not which part of the finger it saw. The guide is
therefore advice: following it covers more of the finger, but it cannot be checked.
"""

from __future__ import annotations

AREAS = {
    "center": "Place the middle of your fingertip on the sensor.",
    "tip": "Now the tip: stand your finger up a little.",
    "left": "Now the left side: roll your finger a little to the left.",
    "right": "Now the right side: roll your finger a little to the right.",
    "lower": "Now the lower part: move your finger forward a little.",
}


def plan(stages: int) -> list[str]:
    """One area per scan. Scans of one area follow each other, so instructions change rarely."""
    each, extra = divmod(max(stages, 0), len(AREAS))
    return [area for i, area in enumerate(AREAS) for _ in range(each + (1 if i < extra else 0))]
