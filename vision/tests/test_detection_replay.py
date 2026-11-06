"""PK-05 Teil a: Replay mit echten Vorher-/Nachher-Bildern.

LOCALDARTS_TEST_DATA zeigt auf das `.local`-Verzeichnis des Hauptprojekts. Erwartet wird
`oss_sandbox/dartscore_home/data/recordings/<Datum>/<Zeit>/` mit `<Kamera>_before.jpg`,
`<Kamera>_after.jpg` und `meta.json`. Ohne die Variable werden die Tests übersprungen.

`meta.json`: `calibrations.<Kamera>.homography` bildet Board-Millimeter auf Pixel ab.
`detection.label` ist die Bewertung eines Fremdprogramms und KEINE Wahrheit. Sie dient nur der Vergleichstabelle;
es gibt bewusst keine Mindest-Trefferquote. Geprüft werden Strukturgarantien (keine Ausnahme, Konsistenz).
"""
from __future__ import annotations

import csv
import json
import math
import os
import re
from pathlib import Path

import cv2
import numpy as np
import pytest

from localdarts_vision.calibration import CameraCalibration, segment_at
from localdarts_vision.detection import DartQuality, observe_camera, fuse

pytestmark = pytest.mark.replay

SEGMENT_RE = re.compile(r"^(MISS|S25|D25|[SDT](?:[1-9]|1\d|20))$")
RELATIVE = Path("oss_sandbox") / "dartscore_home" / "data" / "recordings"


def _recordings_root() -> Path:
    value = os.environ.get("LOCALDARTS_TEST_DATA")
    if not value:
        pytest.skip("LOCALDARTS_TEST_DATA nicht gesetzt (.local des Hauptprojekts mit den dartscore-Aufnahmen)")
    root = Path(value) / RELATIVE
    if not root.is_dir():
        pytest.skip(f"Aufnahmeverzeichnis fehlt: {root}")
    return root


def _recording_dirs(root: Path) -> list[Path]:
    dirs = sorted(p.parent for p in root.glob("*/*/meta.json"))
    if not dirs:
        pytest.skip(f"keine Aufnahmen unter {root}")
    return dirs


def _load(rec: Path):
    """Liefert (meta, {Kamera: (before, after, CameraCalibration)}) für alle vollständigen Kameras."""
    meta = json.loads((rec / "meta.json").read_text(encoding="utf-8"))
    cams = {}
    for cid, entry in (meta.get("calibrations") or {}).items():
        before = cv2.imread(str(rec / f"{cid}_before.jpg"))
        after = cv2.imread(str(rec / f"{cid}_after.jpg"))
        if before is None or after is None:
            continue
        h, w = after.shape[:2]
        cal = CameraCalibration(cid, np.array(entry["homography"], dtype=float), (w, h),
                                str(entry.get("created_at") or ""), None, "dartscore-meta")
        cams[cid] = (before, after, cal)
    return meta, cams


def _run(cams):
    obs = tuple(observe_camera(b, a, cal) for cid, (b, a, cal) in sorted(cams.items()))
    return obs, fuse(obs)


def _foreign(meta):
    det = meta.get("detection") or {}
    label = det.get("label")
    x, y = det.get("x_mm"), det.get("y_mm")
    xy = (float(x), float(y)) if x is not None and y is not None else None
    return label, xy


def _check_structure(name, cams, obs, res):
    assert len(obs) == len(cams), name
    assert {o.camera_id for o in obs} == set(cams), name
    assert isinstance(res.quality, DartQuality), name
    found = {o.camera_id for o in obs if o.found}
    assert set(res.used_cameras) <= found, name
    for o in obs:
        assert isinstance(o.reason, str) and o.reason, (name, o.camera_id)
        if o.found:
            assert o.tip_px is not None and o.tip_mm is not None and o.axis_px is not None and o.axis_mm is not None
            assert np.all(np.isfinite(o.tip_mm)) and np.all(np.isfinite(o.axis_mm)), (name, o.camera_id)
            assert o.area_px > 0
        else:
            assert o.tip_px is None and o.tip_mm is None and o.axis_px is None and o.axis_mm is None, (name, o.camera_id)
    if res.quality is DartQuality.KEIN_TREFFER:
        assert not res.used_cameras and res.segment is None and res.x_mm is None and res.y_mm is None, name
        assert not found, (name, "Kamera hat etwas gefunden, trotzdem KEIN_TREFFER")
    else:
        assert found, (name, "Treffer ohne gefundene Kamera")
        assert res.x_mm is not None and res.y_mm is not None and math.isfinite(res.x_mm) and math.isfinite(res.y_mm)
        assert res.segment is not None and SEGMENT_RE.match(res.segment), (name, res.segment)
        assert res.segment == segment_at(res.x_mm, res.y_mm), name  # Segment passt zur eigenen Position
    if res.quality is DartQuality.SICHER:
        assert len(res.used_cameras) >= 2, name
        assert res.spread_mm is not None and res.wire_distance_mm is not None
        assert res.wire_distance_mm >= res.spread_mm, name
    assert res.observations == obs, name


def test_replay_all_recordings(tmp_path, request):
    root = _recordings_root()
    rows = []
    for rec in _recording_dirs(root):
        name = f"{rec.parent.name}/{rec.name}"
        meta, cams = _load(rec)
        assert cams, f"{name}: keine vollständige Kamera"
        obs, res = _run(cams)  # darf keine Ausnahme werfen
        _check_structure(name, cams, obs, res)
        label, xy = _foreign(meta)
        dist = None
        if xy is not None and res.x_mm is not None:
            dist = math.hypot(res.x_mm - xy[0], res.y_mm - xy[1])
        rows.append({
            "aufnahme": name,
            "eigenes_segment": res.segment or "",
            "fremdes_label": label or "",
            "abstand_mm": "" if dist is None else f"{dist:.1f}",
            "qualitaet": res.quality.name,
            "kameras": "+".join(res.used_cameras),
            "gefunden": "+".join(f"{o.camera_id}:{'ok' if o.found else o.reason}" for o in obs),
        })

    table = tmp_path / "vergleich_replay.csv"
    with table.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]), delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    assert table.stat().st_size > 0

    n = len(rows)
    by_quality = {q.name: sum(r["qualitaet"] == q.name for r in rows) for q in DartQuality}
    comparable = [r for r in rows if r["eigenes_segment"] and r["fremdes_label"]]
    same = sum(r["eigenes_segment"] == r["fremdes_label"] for r in comparable)
    dists = sorted(float(r["abstand_mm"]) for r in rows if r["abstand_mm"])
    median = f"{dists[len(dists) // 2]:.1f} mm" if dists else "-"
    lines = [
        "",
        f"PK-05 Replay: {n} Aufnahmen, Tabelle: {table}",
        "  Qualität: " + ", ".join(f"{k}={v}" for k, v in by_quality.items()),
        f"  Segment gleich dem Fremdlabel (KEINE Wahrheit): {same} von {len(comparable)} vergleichbaren; "
        f"Median Abstand zur Fremdposition: {median}",
    ]
    reporter = request.config.pluginmanager.get_plugin("terminalreporter")
    for line in lines:
        if reporter is not None:
            reporter.write_line(line)
        print(line)


def test_replay_is_deterministic(request):
    root = _recordings_root()
    rec = _recording_dirs(root)[0]
    _, cams = _load(rec)
    obs1, res1 = _run(cams)
    obs2, res2 = _run(cams)
    assert obs1 == obs2 or all(
        (a.found, a.reason, a.area_px) == (b.found, b.reason, b.area_px) and a.tip_px == b.tip_px
        for a, b in zip(obs1, obs2)
    )
    assert (res1.quality, res1.segment, res1.x_mm, res1.y_mm, res1.used_cameras) == \
           (res2.quality, res2.segment, res2.x_mm, res2.y_mm, res2.used_cameras)
