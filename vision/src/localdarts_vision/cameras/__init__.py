"""Kamerabetrieb: Identität, Bildzustand, paralleles Lesen (docs/schnittstellen/PK-03-kamera.md)."""

from .health import FrameHealth, FrameStatus
from .identity import (
    CameraMatch,
    IdentityConfig,
    IdentityResult,
    IdentityStatus,
    Reference,
    identify,
    load_references,
)
from .rig import CameraHandle, CameraRig, open_dshow

__all__ = [
    "CameraHandle",
    "CameraMatch",
    "CameraRig",
    "FrameHealth",
    "FrameStatus",
    "IdentityConfig",
    "IdentityResult",
    "IdentityStatus",
    "Reference",
    "identify",
    "load_references",
    "open_dshow",
]
