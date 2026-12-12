"""Reine Anzeigeinformationen aus vorhandenen Fit-Metadaten."""

import numpy as np

from localdarts_vision.calibration.active import calibration_status
from localdarts_vision.calibration.model import CameraCalibration


def test_status_publishes_worst_image_in_mm_separately_from_pixels(tmp_path):
    def camera(name, fit):
        return CameraCalibration(name, np.eye(3), (640, 480), "2026-11-30", 5.2, "",
                                 metadata={"fit": fit})

    cameras = {"S15": camera("S15", {"image_rms_mm": {"first": 1.0, "last": 1.7}}),
               "S16": camera("S16", {}),
               "S20": camera("S20", {"image_rms_mm": {"bad": -1}})}
    status = calibration_status(tmp_path, "digest", cameras)["cameras"]
    assert status["S15"] == {"rms_px": 5.2, "image_rms_mm": 1.7}
    assert status["S16"] == status["S20"] == {"rms_px": 5.2}


def test_status_advertises_existing_overlay_with_camera_folder(tmp_path):
    folder = tmp_path / "kamera-links"
    folder.mkdir()
    overlay = folder / "overlay.png"
    cal = CameraCalibration("S15", np.eye(3), (640, 480), "2026-11-30", None, str(folder / "board.json"))
    assert calibration_status(tmp_path, "digest", {"S15": cal})["cameras"]["S15"] == {}
    overlay.touch()
    assert calibration_status(tmp_path, "digest", {"S15": cal})["cameras"]["S15"] == {"overlay_dir": folder.name}
