"""Verteilt Zustände threadsicher an die WebSocket-Verbindungen eines Matches."""

import asyncio
import threading

_QUEUE_SIZE = 32


class Subscription:
    def __init__(self, match_id: str, loop: asyncio.AbstractEventLoop) -> None:
        self.match_id = match_id
        self.loop = loop
        self.queue: asyncio.Queue[dict] = asyncio.Queue(_QUEUE_SIZE)
        self.closed = False

    def offer(self, message: dict) -> None:
        """Läuft im Event-Loop. Jede Nachricht ist ein Vollzustand, also darf der älteste weichen."""
        if self.queue.full():
            self.queue.get_nowait()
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

    def publish(self, match_id: str, message: dict) -> None:
        with self._lock:
            group = tuple(self._subscribers.get(match_id, ()))
        for subscription in group:
            try:
                subscription.loop.call_soon_threadsafe(subscription.offer, message)
            except RuntimeError:  # Loop bereits geschlossen
                pass
