"""Servereinstellungen. Der Server bindet ausschließlich an Loopback."""

from dataclasses import dataclass, field
import os
from pathlib import Path

_LOOPBACK = ("127.0.0.1", "::1")


def worker_path(command: list[str] | None, option: str) -> Path | None:
    if command is None:
        return None
    for index in range(len(command) - 1, -1, -1):
        name, separator, value = command[index].partition("=")
        if name == option:
            if separator:
                return Path(value)
            if index + 1 < len(command):
                return Path(command[index + 1])
    return None


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    host: str = "127.0.0.1"
    port: int = 8765
    max_body_bytes: int = 16384
    live_worker: list[str] | None = None  # None: rein manueller Betrieb
    data_root: Path | None = None
    calibration_dir: Path | None = None
    config_file: Path | None = None
    bot_interval: float = 0.8
    network_backup_dir: Path = field(default_factory=lambda: Path(
        os.environ.get("LOCALDARTS_NETWORK_BACKUP_DIR") or r"Z:\LocalDartsSicherung"))

    @property
    def backup_root(self) -> Path:
        return Path(os.path.abspath(self.data_root or self.data_dir))

    @property
    def active_calibration(self) -> Path:
        return self.calibration_dir or self.backup_root / "calibration" / "2026-11-06_abend"

    def __post_init__(self) -> None:
        if self.host not in _LOOPBACK:
            raise ValueError(f"host muss in {_LOOPBACK} liegen")
        if not 1 <= self.port <= 65535:
            raise ValueError("port muss zwischen 1 und 65535 liegen")
        if self.max_body_bytes < 1:
            raise ValueError("max_body_bytes muss positiv sein")
        if self.live_worker is not None and not self.live_worker:
            raise ValueError("live_worker darf nicht leer sein")
        if not self.bot_interval >= 0:
            raise ValueError("bot_interval darf nicht negativ sein")
