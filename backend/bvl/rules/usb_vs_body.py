"""USB vs body rule skeleton (D2.1). Logic is added by a later D card."""
from bvl.core.engine import Rule


class UsbVsBodyRule(Rule):
    name = "usb_vs_body"
    subscribes = ("usb.inserted",)

    def on_event(self, ev, st, ctx) -> None:
        pass

    def on_tick(self, now, st, ctx) -> None:
        pass
