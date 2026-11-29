from __future__ import annotations

import platform
from pathlib import Path

import cv2
import numpy as np
import pytest

from helpers import fixed_wall_clock
from localdarts_vision.recording import SyntheticSource, record


def pytest_report_header(config: pytest.Config) -> list[str]:
    # Plattform und Versionen gehören in jedes Testprotokoll (macOS ist kein Windows-Nachweis).
    return [
        f"platform: {platform.system()} {platform.release()} ({platform.machine()})",
        f"python: {platform.python_version()}, numpy: {np.__version__}, opencv: {cv2.__version__}",
    ]


@pytest.fixture
def data_root(tmp_path: Path) -> Path:
    return tmp_path / "recordings"


@pytest.fixture
def make_recording(data_root: Path):
    """Nimmt eine synthetische Sitzung auf; liefert (Sitzungsverzeichnis, Quelle)."""

    def _make(session_id: str = "test-session", **source_kwargs) -> tuple[Path, SyntheticSource]:
        source = SyntheticSource(**source_kwargs)
        session_dir = record(source, data_root, session_id=session_id,
                             wall_clock=fixed_wall_clock)
        return session_dir, source

    return _make


@pytest.fixture(autouse=True)
def _restore_opencv_threads():
    """Werkzeuge wie ``autofreigabe_replay.run`` setzen ``cv2.setNumThreads(1)`` prozessweit.

    Ohne Rücksetzen laufen alle späteren Tests der Sitzung einthreadig; zeitgebundene Live-Tests
    (Maskenaufbau der Leerbildaufnahme) überschreiten dann ihre Frist nur in der Gesamtsuite.
    """
    previous = cv2.getNumThreads()
    yield
    if cv2.getNumThreads() != previous:
        cv2.setNumThreads(previous)
