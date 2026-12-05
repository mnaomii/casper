"""Load optional agent modules from agent/modules/<name>.py (card C1.11)."""

from __future__ import annotations

import importlib
import logging
import re
import time

log = logging.getLogger("module_loader")

TICK_PERIOD_S = 1.0
TICK_LIMIT_MS = 100
_VALID_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")  # no '.', '/', '\': a yaml typo cannot import arbitrary paths


def _module_name(m) -> str:
    return getattr(m, "_bvl_module_name", None) or getattr(m, "name", None) or type(m).__name__


def load_modules(names: list[str], host: str, module_cfg: dict, emit, package: str = "modules") -> list:
    loaded = []
    for name in names or []:
        if not isinstance(name, str) or not _VALID_NAME.match(name):
            log.error("module %r skipped: invalid module name", name)
            continue
        try:
            mod = importlib.import_module(f"{package}.{name}")
        except Exception as exc:  # noqa: BLE001 (a broken module must not stop the agent)
            log.error("module %s skipped: %s: %s", name, type(exc).__name__, exc)
            continue
        cls = getattr(mod, "MODULE", None)
        if cls is None:
            log.error("module %s skipped: no MODULE attribute in %s.%s", name, package, name)
            continue
        try:
            inst = cls(host, dict((module_cfg or {}).get(name) or {}), emit)
        except Exception as exc:  # noqa: BLE001
            log.error("module %s skipped: %s in __init__: %s", name, type(exc).__name__, exc)
            continue
        try:
            inst._bvl_module_name = name
        except AttributeError:
            pass
        log.info("module %s loaded", name)
        loaded.append(inst)
    return loaded


def _make_safe_tick(m, name: str):
    def safe_tick() -> None:
        started = time.perf_counter()
        try:
            m.tick()
        except Exception:  # noqa: BLE001
            log.exception("module %s tick failed", name)
        took_ms = (time.perf_counter() - started) * 1000
        if took_ms > TICK_LIMIT_MS:
            log.warning("module %s tick took %d ms (limit %d)", name, took_ms, TICK_LIMIT_MS)

    return safe_tick


def register_modules(agent, modules: list) -> None:
    for m in modules:
        name = _module_name(m)
        agent.add_ticker(f"module:{name}", _make_safe_tick(m, name), TICK_PERIOD_S)
        try:
            cmds = m.commands() or {}
        except Exception as exc:  # noqa: BLE001
            log.error("module %s commands() failed: %s: %s", name, type(exc).__name__, exc)
            cmds = {}
        for cmd, fn in cmds.items():
            if cmd in agent.capabilities():
                log.warning("command %s from %s ignored (duplicate)", cmd, name)
                continue
            agent.register_command(cmd, fn)
