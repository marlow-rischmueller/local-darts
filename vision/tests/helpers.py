"""Gemeinsame Konstanten und Hilfsfunktionen der Tests."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

FIXED_UTC = datetime(2026, 10, 18, 16, 3, 12, 123456, tzinfo=timezone.utc)
THREE_CAMS = ("cam_a", "cam_b", "cam_c")


def fixed_wall_clock() -> datetime:
    return FIXED_UTC


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, obj: dict) -> None:
    path.write_bytes((json.dumps(obj, indent=2) + "\n").encode("utf-8"))


# Bytegenau lesen/schreiben: read_text()/write_text() übersetzen Zeilenenden je nach
# Betriebssystem (Windows: CRLF) und würden das LF-Format v1 verfälschen bzw. CR verbergen.
def read_lines(path: Path) -> list[str]:
    return path.read_bytes().decode("utf-8").split("\n")[:-1]


def write_lines(path: Path, lines: list[str], *, trailing_newline: bool = True) -> None:
    text = "\n".join(lines) + ("\n" if trailing_newline else "")
    path.write_bytes(text.encode("utf-8"))
