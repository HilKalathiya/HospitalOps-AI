"""
In-process live event hub for the WebSocket feed.

The monitoring agent and the approval endpoints publish small events
("recommendation.created", "alert.acknowledged", ...). Every connected
browser gets them at once instead of waiting for its next poll.

Scope: one process. With several API instances an event only reaches the
browsers connected to the instance that published it; the 60-second poll in
the UI covers the rest. A Redis pub/sub fan-out is the next step if that
ever matters.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

QUEUE_SIZE = 100


class LiveHub:
    def __init__(self) -> None:
        # queue -> the event loop that owns it, so a publish from another thread is handed over safely
        self._subscribers: dict[asyncio.Queue[dict[str, Any]], asyncio.AbstractEventLoop] = {}

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=QUEUE_SIZE)
        self._subscribers[queue] = asyncio.get_running_loop()
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.pop(queue, None)

    def publish(self, event_type: str, **data: Any) -> int:
        """Send an event to every subscriber. Never blocks; a full queue drops its oldest event."""
        event = {"type": event_type, "at": datetime.now(tz=UTC).isoformat(), **data}
        try:
            current: asyncio.AbstractEventLoop | None = asyncio.get_running_loop()
        except RuntimeError:
            current = None
        for queue, loop in list(self._subscribers.items()):
            if loop is current:
                _put_latest(queue, event)
            elif not loop.is_closed():
                loop.call_soon_threadsafe(_put_latest, queue, event)
        return len(self._subscribers)


def _put_latest(queue: asyncio.Queue[dict[str, Any]], event: dict[str, Any]) -> None:
    if queue.full():
        try:
            queue.get_nowait()
        except asyncio.QueueEmpty:
            pass
    queue.put_nowait(event)


hub = LiveHub()


def publish(event_type: str, **data: Any) -> None:
    """Best-effort publish: a live-feed problem must never break the caller."""
    try:
        hub.publish(event_type, **data)
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Live event %s not published: %s", event_type, exc)
