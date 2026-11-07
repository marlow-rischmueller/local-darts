"""Servereinstellungen. Der Server bindet ausschließlich an Loopback."""

from dataclasses import dataclass
from pathlib import Path

_LOOPBACK = ("127.0.0.1", "::1")


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    host: str = "127.0.0.1"
    port: int = 8765
    max_body_bytes: int = 16384
    live_worker: list[str] | None = None  # None: rein manueller Betrieb

    def __post_init__(self) -> None:
        if self.host not in _LOOPBACK:
            raise ValueError(f"host muss in {_LOOPBACK} liegen")
        if not 1 <= self.port <= 65535:
            raise ValueError("port muss zwischen 1 und 65535 liegen")
        if self.max_body_bytes < 1:
            raise ValueError("max_body_bytes muss positiv sein")
        if self.live_worker is not None and not self.live_worker:
            raise ValueError("live_worker darf nicht leer sein")
