"""Debug WebSocket ``/ws/sensing?link=0-1``: 52 normalised subcarrier amplitudes at 10 Hz (card A5.3).

B mounts it in ``app.py``::

    from bvl.sensing.debug_ws import make_sensing_ws
    app.add_api_websocket_route("/ws/sensing", make_sensing_ws(sensing_engine))

Message (contract §12.2): ``{"link": "0-1", "t": <now()>, "amps": [52 floats, 3 decimals]}``.
Nothing is sent while the engine has no amplitudes for the link. No token (read-only, same trust as ``/ws/ui``).
"""

from __future__ import annotations

import asyncio
import time

from fastapi import WebSocket, WebSocketDisconnect

LINKS = ("0-1", "1-2", "2-3", "0-3", "0-2", "1-3")
PERIOD_S = 0.1
BAD_LINK_CODE = 4400


def make_sensing_ws(engine, now=time.time, period_s: float = PERIOD_S):
    async def sensing_ws(websocket: WebSocket) -> None:
        await websocket.accept()
        link = websocket.query_params.get("link")
        if link not in LINKS:
            await websocket.close(code=BAD_LINK_CODE)
            return
        try:
            while True:
                amps = engine.debug_amplitudes(link)
                if amps is not None:
                    await websocket.send_json({"link": link, "t": now(),
                                               "amps": [round(float(a), 3) for a in amps]})
                await asyncio.sleep(period_s)
        except (WebSocketDisconnect, RuntimeError, asyncio.CancelledError):
            return

    return sensing_ws
