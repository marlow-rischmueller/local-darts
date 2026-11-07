"""Live-Strecke im Server (PK-08): bindet den Vision-Worker an laufende Matches."""

from .bridge import LiveBridge, default_worker_command

__all__ = ["LiveBridge", "default_worker_command"]
