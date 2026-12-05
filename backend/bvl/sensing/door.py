"""Door state machine over the six link active flags (card A3.4, role A §A-3.4).

The door is on side link ``0-3``; people approach from outside the square on
the left. Per tick:

- ``outside`` = a door link active, every other link quiet ("at the door, from outside"),
- ``others``  = any non-door link active ("inside"),

``door_link`` is one link (the square layout: ``0-3``) or several (A1.15, the diamond layout: the two
links from the phone in front of the door, ``0-2`` and ``2-3``, which a person entering crosses
together). With several, "door active" means any of them is active and none of them counts as inside.
- ``quiet``   = nothing active.

IN  = outside signature, then inside activity within ``outside_to_inside_s``;
      confirmed when the door link goes quiet (or after ``pending_max_s``) so
      ``long_crossing`` is known.
OUT = door link rises while inside activity is recent, then everything goes
      quiet within ``inside_to_quiet_s``.
A second IN within ``tailgate_window_s`` after an IN (door quiet, then active
again) is a tailgate. Known limit: someone standing in the door and then
everything going quiet can look like an OUT.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

_TOL = 1e-9


@dataclass(frozen=True)
class DoorCross:
    direction: str          # "in" | "out"
    confidence: float
    long_crossing: bool
    t: float


def _clip01(x: float) -> float:
    return max(0.0, min(1.0, x))


class DoorStateMachine:
    def __init__(self, links: list[str], *, door_link: str | list[str] = "0-3", outside_to_inside_s: float = 3.0,
                 inside_to_quiet_s: float = 4.0, inside_memory_s: float = 4.0, refractory_s: float = 2.0,
                 tailgate_window_s: float = 8.0, long_crossing_s: float = 2.5, off_s: float = 1.5,
                 pending_max_s: float = 4.0):
        self.links = list(links)
        self.door_links: list[str] = [door_link] if isinstance(door_link, str) else [str(x) for x in door_link]
        if not self.door_links:
            raise ValueError("door_link needs at least one link")
        self.door_link = self.door_links[0]    # first door link, for callers that read one
        self.outside_to_inside_s = float(outside_to_inside_s)
        self.inside_to_quiet_s = float(inside_to_quiet_s)
        self.inside_memory_s = float(inside_memory_s)
        self.refractory_s = float(refractory_s)
        self.tailgate_window_s = float(tailgate_window_s)
        self.long_crossing_s = float(long_crossing_s)
        self.off_s = float(off_s)
        self.pending_max_s = float(pending_max_s)

        self._prev_door = False
        self._prev_others = False
        self._door_on_t: float | None = None
        self._last_door_dur = 0.0
        self._outside_start: float | None = None
        self._last_outside: float | None = None
        self._last_outside_dur = 0.0
        self._last_inside: float | None = None
        self._refractory_until = -math.inf
        self._pending_in: dict | None = None
        self._tail_until: float | None = None
        self._tail_quiet = False
        self._out_candidate: float | None = None
        self._out_age = 0.0

    def update(self, active: dict[str, bool], now: float) -> list[DoorCross]:
        door = any(bool(active.get(link, False)) for link in self.door_links)
        others = any(bool(active.get(link, False)) for link in self.links if link not in self.door_links)
        outside = door and not others
        quiet = not door and not others
        door_rise = door and not self._prev_door
        door_fall = not door and self._prev_door
        others_rise = others and not self._prev_others
        out: list[DoorCross] = []
        in_emitted = False

        # 1. door activity timing
        if door_rise:
            self._door_on_t = now
        if door_fall and self._door_on_t is not None:
            self._last_door_dur = max(0.0, (now - self.off_s) - self._door_on_t)

        # 2. outside tracking
        if outside:
            if self._outside_start is None:
                self._outside_start = now
            self._last_outside = now
        elif self._outside_start is not None:
            self._last_outside_dur = self._last_outside - self._outside_start
            self._outside_start = None

        # 4. first IN: inside activity starts shortly after an outside signature
        if (others_rise and now >= self._refractory_until - _TOL and self._pending_in is None
                and self._last_outside is not None
                and now - self._last_outside <= self.outside_to_inside_s + _TOL):
            self._pending_in = {"t": now, "outside_dur": self._last_outside_dur, "gap": now - self._last_outside}
            self._last_outside = None

        # 5. confirm the pending IN
        if self._pending_in is not None:
            long_crossing = None
            if not door:
                long_crossing = self._last_door_dur > self.long_crossing_s
            elif now - self._pending_in["t"] >= self.pending_max_s - _TOL:
                long_crossing = True
            if long_crossing is not None:
                p = self._pending_in
                conf = _clip01(0.4 + 0.3 * min(1.0, p["outside_dur"] / 1.0)
                               + 0.3 * (1.0 - p["gap"] / self.outside_to_inside_s))
                out.append(DoorCross("in", conf, long_crossing, now))
                in_emitted = True
                # The tailgate window runs from the moment the person crossed
                # (pending start), not from the deliberately late confirmation.
                self._after_in(p["t"])

        # 6. tailgate: door quiet, then active again within the window
        if self._tail_until is not None:
            if not door:
                self._tail_quiet = True
            elif (door_rise and self._tail_quiet and not in_emitted and self._pending_in is None
                  and now <= self._tail_until + _TOL):
                out.append(DoorCross("in", 0.5, False, now))
                in_emitted = True
                self._after_in(now)

        # 7. OUT
        if (door_rise and not in_emitted and self._last_inside is not None
                and now - self._last_inside <= self.inside_memory_s + _TOL
                and now >= self._refractory_until - _TOL):
            self._out_candidate = now
            self._out_age = now - self._last_inside
        if self._out_candidate is not None:
            dt = now - self._out_candidate
            if quiet and dt <= self.inside_to_quiet_s + _TOL:
                conf = _clip01(0.4 + 0.3 * (1.0 - dt / self.inside_to_quiet_s)
                               + 0.3 * (1.0 - self._out_age / self.inside_memory_s))
                out.append(DoorCross("out", conf, False, now))
                self._refractory_until = now + self.refractory_s
                self._out_candidate = None
                self._tail_until = None
                self._tail_quiet = False
                self._pending_in = None
            elif dt > self.inside_to_quiet_s + _TOL:
                self._out_candidate = None

        # 3. inside memory (updated last, so an OUT never counts this tick's own rise)
        if others:
            self._last_inside = now

        self._prev_door = door
        self._prev_others = others
        return out

    def _after_in(self, crossed_at: float) -> None:
        self._pending_in = None
        self._out_candidate = None
        self._tail_until = crossed_at + self.tailgate_window_s
        self._tail_quiet = False
