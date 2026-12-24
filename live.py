from __future__ import annotations

import asyncio

from fastapi import WebSocket


class Hub:
    """Open WebSocket connections of this process, by user id. Pushes only say «something new»: the data is fetched over HTTP."""

    def __init__(self) -> None:
        self.conns: dict[int, set[WebSocket]] = {}
        self.loop: asyncio.AbstractEventLoop | None = None

    def add(self, user_id: int, ws: WebSocket) -> None:
        self.loop = asyncio.get_running_loop()
        self.conns.setdefault(user_id, set()).add(ws)

    def remove(self, user_id: int, ws: WebSocket) -> None:
        group = self.conns.get(user_id)
        if group is not None:
            group.discard(ws)
            if not group:
                del self.conns[user_id]

    def online(self, user_id: int) -> bool:
        return bool(self.conns.get(user_id))

    def push(self, user_id: int, data: dict) -> None:
        if self.loop is None or not self.conns.get(user_id):
            return
        asyncio.run_coroutine_threadsafe(self._send(user_id, data), self.loop)

    async def _send(self, user_id: int, data: dict) -> None:
        for ws in list(self.conns.get(user_id, ())):
            try:
                await ws.send_json(data)
            except Exception:
                self.remove(user_id, ws)


hub = Hub()
