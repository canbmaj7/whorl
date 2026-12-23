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


class EdgeRound:
    """Which part comes next. Parts that do not work are put off instead of blocking the round."""

    MISSES = 3  # failed touches in a row before another part is shown
    KNOWN = 2  # recognized touches: right after the first round people often touch the middle again

    def __init__(self) -> None:
        self._queue = list(EDGES)
        self._counts = dict.fromkeys(EDGES, 0)
        self._misses = 0
        self._known = 0

    @property
    def area(self) -> str:
        return self._queue[0]

    def progress(self, stages: int) -> dict[str, float]:
        """How far each part is, 0 to 1."""
        return {a: min(1.0, n / self._target(stages)) for a, n in self._counts.items()}

    def _target(self, stages: int) -> float:
        return max(1.0, stages / len(EDGES))

    def passed(self, stages: int) -> None:
        self._misses = 0
        self._counts[self.area] += 1
        if self._counts[self.area] >= self._target(stages) and len(self._queue) > 1:
            self._queue.pop(0)

    def missed(self) -> bool:
        """True if another part is shown now."""
        self._misses += 1
        if self._misses < self.MISSES:
            return False
        self._next()
        return True

    def known(self) -> bool:
        """The reader recognized this touch. True if it knows every part."""
        self._known += 1
        if self._known % self.KNOWN == 0:
            self._next()
        return self._known >= self.KNOWN * len(EDGES)

    def _next(self) -> None:
        self._misses = 0
        if len(self._queue) == 1:  # the last part does not work: more of another one is fine too
            others = [a for a in EDGES if a != self.area]
            self._queue.insert(0, min(others, key=lambda a: self._counts[a]))
        else:
            self._queue.append(self._queue.pop(0))


def area(stage: int, stages: int, nudges: int = 0) -> str:
    """``nudges``: how often the reader asked for another spot."""
    natural = max(1, round(stages / 3))
    if stage < natural and nudges == 0:
        return "natural"
    each = max(1, (stages - natural) // len(SHIFTS))
    return SHIFTS[(max(0, stage - natural) // each + nudges) % len(SHIFTS)]
