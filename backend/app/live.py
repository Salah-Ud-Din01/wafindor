"""In-process pub/sub for the /ws/live endpoint.

Upload endpoints publish events here and every connected dashboard gets them.
This only works with a single backend process. If we ever run several
workers/replicas this needs to go through redis pub/sub or postgres NOTIFY.
"""

import asyncio
import json
import logging
from typing import Any

from fastapi import WebSocket

from app.metrics import WS_CLIENTS

log = logging.getLogger(__name__)


class LiveHub:
    def __init__(self) -> None:
        self._clients: dict[WebSocket, int | None] = {}  # ws -> session filter
        self._lock = asyncio.Lock()

    @property
    def client_count(self) -> int:
        return len(self._clients)

    async def connect(self, ws: WebSocket, session_id: int | None = None) -> None:
        await ws.accept()
        async with self._lock:
            self._clients[ws] = session_id
            WS_CLIENTS.set(len(self._clients))

    async def disconnect(self, ws: WebSocket) -> None:
        async with self._lock:
            self._clients.pop(ws, None)
            WS_CLIENTS.set(len(self._clients))

    async def publish(self, event: dict[str, Any]) -> None:
        if not self._clients:
            return
        text = json.dumps(event, default=str)
        sid = event.get("session_id")
        async with self._lock:
            targets = [ws for ws, f in self._clients.items() if f is None or f == sid]
        dead = []
        for ws in targets:
            try:
                await asyncio.wait_for(ws.send_text(text), timeout=2)
            except Exception:  # slow or gone client, drop it
                dead.append(ws)
        for ws in dead:
            log.info("dropping websocket client")
            await self.disconnect(ws)


hub = LiveHub()
