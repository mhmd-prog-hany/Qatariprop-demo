"""
infrastructure/notifications/ws_manager.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Real-time push for the Notification Center over WebSocket, with an
SSE fallback for clients/proxies that block WebSocket upgrades.

Replaces polling-only delivery. NotificationService.send() calls
`ws_manager.push(recipient_user_id, payload)` after persisting a
message; if the user has a live connection (web tab, desktop app, or
mobile app) they get it instantly. If not, the message still sits in
notification_messages and is picked up on next poll/login — so this
is purely additive, no existing behaviour changes.

Multi-process note: this in-memory manager only reaches sockets held
by the *current* process. For multi-worker deployments, back this
with Redis pub/sub (infrastructure/cache already wraps Redis) — the
public push()/broadcast() API below is process-agnostic so swapping
the implementation later doesn't touch call sites.
"""
from __future__ import annotations

import asyncio
import json
import logging
from collections import defaultdict
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WebSocketManager:
    def __init__(self) -> None:
        # user_id -> set of live sockets (a user may have multiple tabs/devices)
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)
        # user_id -> asyncio.Queue, used by the SSE fallback endpoint
        self._sse_queues: dict[int, list[asyncio.Queue]] = defaultdict(list)
        self._lock = asyncio.Lock()

    #  WebSocket lifecycle 

    async def connect(self, user_id: int, ws: WebSocket) -> None:
        await ws.accept()
        async with self._lock:
            self._connections[user_id].add(ws)
        logger.info("WS connected: user=%s total_sockets=%s", user_id, len(self._connections[user_id]))

    async def disconnect(self, user_id: int, ws: WebSocket) -> None:
        async with self._lock:
            self._connections[user_id].discard(ws)
            if not self._connections[user_id]:
                self._connections.pop(user_id, None)
        logger.info("WS disconnected: user=%s", user_id)

    #  SSE lifecycle 

    async def sse_subscribe(self, user_id: int) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        async with self._lock:
            self._sse_queues[user_id].append(q)
        return q

    async def sse_unsubscribe(self, user_id: int, q: asyncio.Queue) -> None:
        async with self._lock:
            queues = self._sse_queues.get(user_id, [])
            if q in queues:
                queues.remove(q)
            if not queues:
                self._sse_queues.pop(user_id, None)

    #  Push API (called from NotificationService) 

    def push(self, user_id: int, payload: dict[str, Any]) -> None:
        """
        Fire-and-forget push to a single user across all their live
        connections (WS + SSE). Safe to call from sync code: schedules
        the actual send on the running event loop.
        """
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(self._push_async(user_id, payload))
            else:
                loop.run_until_complete(self._push_async(user_id, payload))
        except RuntimeError:
            # No event loop in this thread (e.g. called from a sync
            # background worker) — drop silently, polling will catch it.
            logger.debug("No event loop available for WS push to user=%s", user_id)

    async def _push_async(self, user_id: int, payload: dict[str, Any]) -> None:
        message = json.dumps(payload, default=str, ensure_ascii=False)

        sockets = list(self._connections.get(user_id, ()))
        for ws in sockets:
            try:
                await ws.send_text(message)
            except Exception:
                logger.debug("Stale WS for user=%s, dropping", user_id)
                await self.disconnect(user_id, ws)

        queues = list(self._sse_queues.get(user_id, ()))
        for q in queues:
            try:
                q.put_nowait(message)
            except asyncio.QueueFull:
                logger.warning("SSE queue full for user=%s, dropping oldest", user_id)

    def broadcast(self, payload: dict[str, Any]) -> None:
        """Push to every connected user (e.g. system-wide announcements)."""
        for user_id in list(self._connections.keys()) + list(self._sse_queues.keys()):
            self.push(user_id, payload)

    def online_user_ids(self) -> list[int]:
        return list({*self._connections.keys(), *self._sse_queues.keys()})


# Module-level singleton — one manager per worker process.
ws_manager = WebSocketManager()
