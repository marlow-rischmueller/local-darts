"""Aufnahme- und Replay-Grundlage (M1a), Format: docs/formats/recording-v1.md."""

from .format import (
    FORMAT_VERSION,
    IncompleteRecordingError,
    RecordingError,
    RecordingFormatError,
    SequenceDigest,
)
from .live import CameraSpec, LiveSource, LiveSourceError
from .model import (
    STATUS_MISSING,
    STATUS_OK,
    CameraInfo,
    Clock,
    Frame,
    FrameSource,
    PerfCounterClock,
)
from .recorder import Recorder, record
from .replay import IndexEntry, ReplaySource, SessionInfo
from .synthetic import SyntheticSource
from .sync import FrameSet, frame_sets, group_by_time
from .verify import VerifyReport, verify_session

__all__ = [
    "FORMAT_VERSION",
    "STATUS_MISSING",
    "STATUS_OK",
    "CameraInfo",
    "CameraSpec",
    "Clock",
    "Frame",
    "FrameSet",
    "FrameSource",
    "IncompleteRecordingError",
    "IndexEntry",
    "LiveSource",
    "LiveSourceError",
    "PerfCounterClock",
    "Recorder",
    "RecordingError",
    "RecordingFormatError",
    "ReplaySource",
    "SequenceDigest",
    "SessionInfo",
    "SyntheticSource",
    "VerifyReport",
    "frame_sets",
    "group_by_time",
    "record",
    "verify_session",
]
