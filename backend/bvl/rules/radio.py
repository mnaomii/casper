"""Radio rule skeleton and ingest hooks (D2.1). Hooks are filled by D4.2a."""
from bvl.core.engine import Rule


def handle_mgmt_record(rec, emit) -> None:
    """R1 hook for management-frame records. Filled by D4.2a."""
    pass


def handle_mgmtsum_record(rec, emit) -> None:
    """R1 hook for management-summary records. Filled by D4.2a."""
    pass


class RadioRule(Rule):
    name = "radio"
    subscribes = ("radio.deauth_burst", "radio.rogue_ap")

    def on_event(self, ev, st, ctx) -> None:
        pass

    def on_tick(self, now, st, ctx) -> None:
        pass
