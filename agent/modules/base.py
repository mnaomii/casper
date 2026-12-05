"""Agent module interface (card C1.11, role C section C-1.3).

A module is a file ``agent/modules/<name>.py`` that defines ``MODULE = <ClassName>`` and is
listed in ``agent.yaml`` ``modules:``. The agent instantiates ``MODULE(host, cfg, emit)``.
Inheriting from :class:`AgentModule` is optional (duck typing is enough)::

    from modules.base import AgentModule

    class UsbMonitor(AgentModule):
        name = "usb_monitor"
        ...

    MODULE = UsbMonitor
"""

from __future__ import annotations

from typing import Callable


class AgentModule:
    name: str = "base"

    def __init__(self, host: str, cfg: dict, emit: Callable[[dict], None]) -> None:
        self.host = host
        self.cfg = cfg
        self.emit = emit  # emit(event): event dict without id/ts; host/source/layer are filled in

    def tick(self) -> None:
        """Called every 1.0 s. Must return within 100 ms. Exceptions are caught and logged."""

    def commands(self) -> dict[str, Callable[[dict], tuple[bool, str]]]:
        """Optional extra agent commands, e.g. {"usb_block": fn}; each returns (ok, detail)."""
        return {}
