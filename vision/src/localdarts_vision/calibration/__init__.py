"""PK-04 Kalibrierung."""
from .board import SEGMENT_ORDER, BoardGeometry, sector_point, segment_at, wire_distance_mm
from .model import CalibrationError, CameraCalibration, load_calibration, load_calibrations
from .session import DriftConfig, SessionCalibration, compensate
from .validate import CalibrationStatus, ValidationResult, is_mirrored, validate_orientation

__all__ = [
    "SEGMENT_ORDER", "BoardGeometry", "sector_point", "segment_at", "wire_distance_mm",
    "CalibrationError", "CameraCalibration", "load_calibration", "load_calibrations",
    "DriftConfig", "SessionCalibration", "compensate",
    "CalibrationStatus", "ValidationResult", "is_mirrored", "validate_orientation",
]
