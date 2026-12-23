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
# The second fingerprint, see edges.py.
EDGES = {
    "edge-left": "Lay the left side of your finger on the sensor.",
    "edge-right": "Lay the right side of your finger on the sensor.",
    "edge-tip": "Stand your finger up a little, so that its tip lies on the sensor.",
    "edge-lower": "Move your finger forward a little, so that its lower part lies on the sensor.",
}
SHIFTS = ("left", "lower", "right", "upper")  # the order the Goodix driver asks for


def _edge_order(skipped: int) -> list[str]:
    names = list(EDGES)
    return [names[(i + skipped) % len(names)] for i in range(len(names))]


def edge(stage: int, stages: int, skipped: int = 0) -> str:
    """``skipped``: how many areas turned out to be recognized already."""
    order = _edge_order(skipped)
    return order[min(stage * len(order) // max(1, stages), len(order) - 1)]


def edge_progress(stage: int, stages: int, skipped: int = 0) -> dict[str, float]:
    """How far each area is, 0 to 1."""
    order = _edge_order(skipped)
    done = stage * len(order) / max(1, stages)
    return {name: min(1.0, max(0.0, done - i)) for i, name in enumerate(order)}


def area(stage: int, stages: int, nudges: int = 0) -> str:
    """``nudges``: how often the reader asked for another spot."""
    natural = max(1, round(stages / 3))
    if stage < natural and nudges == 0:
        return "natural"
    each = max(1, (stages - natural) // len(SHIFTS))
    return SHIFTS[(max(0, stage - natural) // each + nudges) % len(SHIFTS)]
