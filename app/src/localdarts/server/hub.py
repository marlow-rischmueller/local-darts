"""Verteilt Zustände threadsicher an die WebSocket-Verbindungen eines Matches."""

import asyncio
import threading
from collections import deque

_QUEUE_SIZE = 32


class _MessageQueue(asyncio.Queue):
    """Bis zu 32 Spielzustände und ein eigener Platz für den neuesten Live-Status."""

    def _init(self, maxsize: int) -> None:
        self._queue = deque()

    def _put(self, message: dict) -> None:
        live = message.get("type") == "live"
        if live:
            previous = next((m for m in self._queue if m.get("type") == "live"), None)
        else:
            states = [m for m in self._queue if m.get("type") != "live"]
            previous = states[0] if len(states) >= _QUEUE_SIZE else None
        if previous is not None:
            self._queue.remove(previous)
            self.task_done()
        self._queue.append(message)


class Subscription:
    def __init__(self, match_id: str, loop: asyncio.AbstractEventLoop) -> None:
        self.match_id = match_id
        self.loop = loop
        self.queue: asyncio.Queue[dict] = _MessageQueue()
        self.closed = False

    def offer(self, message: dict) -> None:
        """Läuft im Event-Loop; Statusmeldungen verdrängen keinen Spielzustand."""
        if not self.closed:
            self.queue.put_nowait(message)


class Hub:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: dict[str, set[Subscription]] = {}

    def subscribe(self, subscription: Subscription) -> None:
        """Eine bereits geschlossene Anmeldung bleibt draußen, auch wenn der Worker später läuft."""
        with self._lock:
            if not subscription.closed:
                self._subscribers.setdefault(subscription.match_id, set()).add(subscription)

    def unsubscribe(self, subscription: Subscription) -> None:
        with self._lock:
            subscription.closed = True
            group = self._subscribers.get(subscription.match_id, set())
            group.discard(subscription)
            if not group:
                self._subscribers.pop(subscription.match_id, None)

    def publish(self, match_id: str | None, message: dict, *, exclude_match_id: str | None = None) -> None:
        with self._lock:
            if match_id is None:
                group = tuple(sub for mid, subscribers in self._subscribers.items()
                              if mid != exclude_match_id for sub in subscribers)
            else:
                group = tuple(self._subscribers.get(match_id, ()))
        for subscription in group:
            try:
                subscription.loop.call_soon_threadsafe(subscription.offer, message)
            except RuntimeError:  # Loop bereits geschlossen
                pass
