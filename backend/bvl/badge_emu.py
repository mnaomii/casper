"""Software badge reader (card D1.6): stands in for the RC522 we do not have.

A tap builds the exact ``BADGE,<node>,<ts_us>,<UID>`` line the reader would print,
parses it with the real parser and hands the record to the real badge hook
(``handle_badge_record``): same UID hashing, same ``config/badges.yaml`` lookup,
same rules. The only difference is a label: ``data.emulated = true`` and
"(emulated)" in the title, so the timeline never passes it off as a real reader.

Raw UIDs stay on the backend: the tap page only sees card ids (holder slugs).
"""
from __future__ import annotations

import re
import time

from bvl.ingest.parser import BadgeRecord, parse_line
from bvl.privacy import normalise_uid
from bvl.rules.badge_vs_body import handle_badge_record, load_badges

EMU_NODE = 0  # the door node, where the RC522 would sit
UNKNOWN_CARD = "unknown"
UNKNOWN_CARD_UID = "0BADCA4D"  # made-up, not in config/badges.yaml -> alert.badge_denied


def badge_line(uid: str, ts_us: int, node: int = EMU_NODE) -> str:
    """The serial line the RC522 component would print for this UID."""
    return f"BADGE,{node},{ts_us},{normalise_uid(uid)}"


def _slug(holder: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", holder.lower()).strip("-") or "card"


def demo_cards() -> list[dict]:
    """[{id, holder, authorized, known, uid}] for every holder in badges.yaml, plus one unknown card."""
    cards, seen = [], {UNKNOWN_CARD}
    for uid, entry in load_badges().items():
        cid = _slug(entry["holder"])
        if cid in seen:
            continue
        seen.add(cid)
        cards.append({"id": cid, "holder": entry["holder"], "authorized": entry["authorized"],
                      "known": True, "uid": uid})
    cards.append({"id": UNKNOWN_CARD, "holder": "Unknown card", "authorized": False, "known": False,
                  "uid": UNKNOWN_CARD_UID})
    return cards


def public_cards() -> list[dict]:
    """demo_cards() without the raw UID: what the tap page gets."""
    return [{k: v for k, v in c.items() if k != "uid"} for c in demo_cards()]


def _mark(ev: dict) -> dict:
    ev = dict(ev)
    ev["data"] = {**(ev.get("data") or {}), "emulated": True}
    ev["title"] = ev["title"].replace("Badge swipe:", "Badge swipe (emulated):", 1)
    return ev


def tap_uid(uid: str, emit, *, ts_us: int | None = None) -> dict | None:
    """Emulate one swipe of ``uid``. Returns the emitted event (or None if the hook dropped it)."""
    ts_us = int(time.monotonic() * 1e6) if ts_us is None else ts_us
    rec = parse_line(badge_line(uid, ts_us))
    if not isinstance(rec, BadgeRecord):
        raise ValueError("not a valid badge UID")
    out: list[dict] = []
    handle_badge_record(rec, lambda ev: out.append(emit(_mark(ev))))
    return out[0] if out else None


def tap(card_id: str, emit) -> dict | None:
    """Emulate a swipe of a demo card by id. KeyError if the id is not a demo card."""
    for c in demo_cards():
        if c["id"] == card_id:
            return tap_uid(c["uid"], emit)
    raise KeyError(card_id)
