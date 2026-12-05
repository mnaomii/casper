"""Thin bridge to A's ingest pipeline; degrades when A's module is missing."""
import asyncio
import logging

log = logging.getLogger("bvl")

try:
    from bvl.ingest import pipeline as _pipeline
except ImportError:
    _pipeline = None

try:
    from bvl.ingest.serial_source import SerialSource  # A2.2; A leaves pausing it to B (pipeline.set_mode doc)
except ImportError:
    SerialSource = None


class IngestGlue:
    def __init__(self, rt):
        self.rt = rt
        self.pipeline = None
        self.serial = None  # running SerialSource, only in live mode
        if _pipeline is not None:
            try:
                self.pipeline = _pipeline.IngestPipeline(rt.sensing, rt.emit)  # role A card A2.x signature
            except Exception:
                log.exception("ingest: pipeline failed to build")
        else:
            log.warning("bvl.ingest.pipeline missing: ingest disabled")

    def feed_line(self, line: str, recv_ts: float | None = None, origin: str = "live") -> bool:
        if self.pipeline is None:
            log.warning("ingest: feed_line ignored, no pipeline")
            return False
        return self.pipeline.feed_line(line, recv_ts, origin) is not None  # A returns Record | None

    async def set_mode(self, mode: str, file: str | None = None) -> None:
        """live: serial on; replay: serial off + A's replay of `file`; sim: serial off. Never two sources at once."""
        if mode != "live":
            await asyncio.to_thread(self.stop)  # joins A's reader threads: keep the loop free
        if self.pipeline is None:
            log.warning("ingest: set_mode(%s) ignored, no pipeline", mode)
            return
        await self.pipeline.set_mode(mode, file)  # A stops a running replay first, starts one for "replay"
        if mode == "live":
            self.start(asyncio.get_running_loop())

    def start(self, loop) -> None:
        """Serial sources on. No boards attached is fine: A's discovery thread just finds no port."""
        if self.serial is not None or self.pipeline is None:
            return
        if SerialSource is None:
            log.warning("bvl.ingest.serial_source missing: no live serial input")
            return
        try:
            self.serial = SerialSource(loop, self.pipeline.feed_line)  # on_line(recv_ts, port, line): A's order
            self.serial.start()
        except Exception:
            log.exception("ingest: serial source failed to start")
            self.serial = None

    def stop(self) -> None:
        serial, self.serial = self.serial, None
        if serial is not None:
            serial.stop()

    def broadcast_command(self, line: str) -> bool:
        """Send a command line to every open node port; True if at least one took it."""
        if self.serial is None:  # only live mode holds the ports (B1.7c)
            log.warning("ingest: broadcast_command ignored, serial not running")
            return False
        return self.serial.broadcast_command(line) > 0

    def record(self, action: str, scenario: str | None = None) -> str | None:
        if self.pipeline is None:
            raise NotImplementedError("raw recorder (A6.1) missing")
        return self.pipeline.record(action, scenario)
