"""Server-Sent Events broadcaster for near-real-time map updates (NFR-01)."""

import asyncio
import json
from datetime import datetime, timezone

_subscribers: list[asyncio.Queue] = []


def subscribe() -> asyncio.Queue:
    queue: asyncio.Queue = asyncio.Queue(maxsize=32)
    _subscribers.append(queue)
    return queue


def unsubscribe(queue: asyncio.Queue) -> None:
    if queue in _subscribers:
        _subscribers.remove(queue)


async def broadcast_map_update(event_type: str, payload: dict | None = None) -> None:
    message = {
        "type": event_type,
        "payload": payload or {},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    dead: list[asyncio.Queue] = []
    for queue in _subscribers:
        try:
            queue.put_nowait(message)
        except asyncio.QueueFull:
            dead.append(queue)
    for queue in dead:
        unsubscribe(queue)
