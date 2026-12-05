"""Guarded rule registry (contract 13.1). A rule PR adds only its own table line."""
import importlib
import logging

# (module, class), contract 13.1 order. Later rules: add your line in place.
_RULE_TABLE = [
    ("tamper", "TamperRule"),             # A
    ("badge_vs_body", "BadgeVsBodyRule"),   # D
    ("usb_vs_body", "UsbVsBodyRule"),       # D
    ("radio", "RadioRule"),                 # D
    ("login_vs_body", "LoginVsBodyRule"),   # C
    ("exfil", "ExfilRule"),                 # C
    ("bruteforce", "BruteforceRule"),       # C
]

RULES = []
LOAD_ERRORS: dict[str, str] = {}   # rule name -> error text (logged; exposed as rules_loaded by B6.5)

for _mod, _cls in _RULE_TABLE:
    try:
        RULES.append(getattr(importlib.import_module("bvl.rules." + _mod), _cls)())
    except Exception as e:  # a broken rule must never stop the backend
        LOAD_ERRORS[_mod] = f"{type(e).__name__}: {e}"
        logging.getLogger("bvl").warning("rule %s not loaded: %s", _mod, e)
