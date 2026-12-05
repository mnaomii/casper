"""Badge vs body rule skeleton and BadgeLedger (D2.1). Filled by D2.2-D2.4.

Rules reach the ledger with ``st.extras.setdefault("badge_ledger", BadgeLedger())``.
"""
from bvl.core.engine import Rule


class BadgeLedger:
    def __init__(self):
        self._holders: list[str] = []

    def add(self, holder: str) -> None:
        self._holders.append(holder)

    def remove_one(self) -> None:
        if self._holders:
            self._holders.pop(0)

    def inside(self) -> list[str]:
        return list(self._holders)

    def has_unbadged_inside(self) -> bool:
        return "unknown" in self._holders

    def reset(self) -> None:
        self._holders.clear()


def handle_badge_record(rec, emit) -> None:
    """R1 hook for badge records. Filled by D2.2."""
    pass


class BadgeVsBodyRule(Rule):
    name = "badge_vs_body"
    subscribes = ("badge.swipe", "door.cross", "zone.enter")

    def on_event(self, ev, st, ctx) -> None:
        pass

    def on_tick(self, now, st, ctx) -> None:
        pass
