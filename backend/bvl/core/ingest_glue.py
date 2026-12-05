"""Thin bridge to A's ingest pipeline; degrades when A's module is missing."""
import logging

log = logging.getLogger("bvl")

try:
    from bvl.ingest import pipeline as _pipeline
except ImportError:
    _pipeline = None


class IngestGlue:
    def __init__(self, rt):
        self.rt = rt
        self.pipeline = None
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
        if self.pipeline is None:
            log.warning("ingest: set_mode(%s) ignored, no pipeline", mode)
            return
        await self.pipeline.set_mode(mode, file)

    def start(self, loop) -> None:
        if self.pipeline is not None:
            self.pipeline.start(loop)

    def stop(self) -> None:
        if self.pipeline is not None:
            self.pipeline.stop()

    def broadcast_command(self, line: str) -> bool:
        if self.pipeline is None:
            log.warning("ingest: broadcast_command ignored, no pipeline")
            return False
        return self.pipeline.broadcast_command(line)

    def record(self, action: str, scenario: str | None = None) -> str | None:
        if self.pipeline is None:
            raise NotImplementedError("raw recorder (A6.1) missing")
        return self.pipeline.record(action, scenario)
