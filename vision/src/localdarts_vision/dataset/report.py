"""Lokaler HTML-Bericht: Tabelle je Schritt und Kontaktbogen mit verkleinerten Bildern.

Holdout-Szenen erscheinen nur auf ausdrücklichen Wunsch (die Öffnung wird protokolliert).
"""
from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from ..recording.format import decode_png
from .store import open_dataset
from .verify import verify_dataset

REPORT_DIR = "report"
REPORT_FILE = "report.html"
THUMB_WIDTH = 320
_STYLE = ("body{font-family:sans-serif;margin:1em}table{border-collapse:collapse;font-size:13px}"
          "td,th{border:1px solid #bbb;padding:3px 6px;vertical-align:top}"
          ".f{color:#a30}.e{color:#a00;font-weight:bold}img{width:240px;display:block}")


def _thumb(folder: Path, frame: str, target: Path) -> None:
    image = decode_png((folder / frame).read_bytes())
    if image is None:
        return
    height, width = image.shape[:2]
    small = cv2.resize(image, (THUMB_WIDTH, round(height * THUMB_WIDTH / width)),
                       interpolation=cv2.INTER_AREA)
    ok, data = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if ok:
        target.write_bytes(np.asarray(data).tobytes())


def _planned(state: dict) -> str:
    planned = state.get("planned") or {}
    target = planned.get("target")
    if target:
        return f"Dart {planned['dart']}: {target['field']} ({target['x_mm']:.1f}, {target['y_mm']:.1f})"
    return f"entfernen {planned['darts']}" if "darts" in planned else ""


def _confirmed(state: dict) -> str:
    confirmed = state.get("confirmed")
    if not confirmed:
        return "" if state.get("kind") in ("empty", "before") else "<b>unbestätigt</b>"
    position: dict[str, Any] = confirmed.get("position") or {}
    text = f"{confirmed.get('outcome')} {confirmed.get('field') or ''}"
    if position.get("method") not in (None, "keine"):
        text += (f" ({position['x_mm']:.1f}, {position['y_mm']:.1f}) ±{position['uncertainty_mm']:g} mm"
                 f" {position['method']}")
    return escape(text)


def build_report(path: str | Path, include_holdout: bool = False) -> Path:
    ds = Path(path)
    view = open_dataset(ds)
    states = view.states("probe") + view.states("dev")
    if include_holdout:
        states += view.states("holdout", allow_holdout=True)
    states.sort(key=lambda s: s["state_id"])
    thumbs = ds / REPORT_DIR
    thumbs.mkdir(exist_ok=True)
    cameras = sorted({camera for state in states for camera in state["cameras"]})
    verified = verify_dataset(ds, include_holdout_corrections=include_holdout)
    rows, sheet = [], []
    for state in states:
        state_id = state["state_id"]
        change = state.get("change") or {}
        cells = [state_id, state["kind"], _planned(state)]
        row = "".join(f"<td>{escape(str(cell))}</td>" for cell in cells)
        row += f"<td>{_confirmed(state)}</td>"
        row += f"<td class=f>{escape(', '.join(state.get('flags', [])))}</td>"
        occupancy = str(state.get('darts_on_board'))
        if state.get('korrigiert'):
            correction = state['korrektur']
            occupancy += (f" → {state['effective_darts_on_board']} (Korrektur: "
                          f"{correction['by']}: {correction['reason']})")
        row += f"<td>{escape(occupancy)}</td>"
        row += "".join(f"<td>{change.get(c, {}).get('changed_px', '')}</td>" for c in cameras)
        rows.append(f"<tr>{row}</tr>")
        images = []
        for camera in cameras:
            frames = state["cameras"].get(camera, {}).get("frames") or []
            if not frames:
                continue
            name = f"{state_id}_{camera}.jpg"
            if not (thumbs / name).exists():
                _thumb(Path(state["dir"]), frames[-1]["file"], thumbs / name)
            images.append(f"<td><img loading=lazy src='{REPORT_DIR}/{escape(name, quote=True)}' "
                          f"alt='{escape(camera, quote=True)}'></td>")
        sheet.append(f"<tr><td>{escape(state_id)}<br>{escape(state['kind'])}</td>"
                     f"{''.join(images)}</tr>")
    head = "".join(f"<th>{escape(c)} px</th>" for c in cameras)
    errors = "".join(f"<li class=e>{escape(text)}</li>" for text in verified.errors)
    warnings = "".join(f"<li>{escape(text)}</li>" for text in verified.warnings)
    meta = view.meta
    page = (
        f"<!DOCTYPE html><html lang=de><meta charset=utf-8><title>{escape(meta['dataset_id'])}</title>"
        f"<style>{_STYLE}</style><h1>Datensatz {escape(meta['dataset_id'])}</h1>"
        f"<p>Plan {escape(str(meta.get('plan_id')))}, Licht {escape(str(meta.get('light')))}, "
        f"Art {escape(str(meta.get('art')))}. {escape(str(meta.get('warnung')))}</p>"
        f"<h2>Prüfung: {'OK' if verified.ok else 'FEHLER'}</h2><ul>{errors}{warnings}</ul>"
        f"<h2>Schritte</h2><table><tr><th>Zustand</th><th>Art</th><th>Soll</th><th>Bestätigt</th>"
        f"<th>Flags</th><th>Darts</th>{head}</tr>{''.join(rows)}</table>"
        f"<h2>Kontaktbogen</h2><table>{''.join(sheet)}</table></html>")
    target = ds / REPORT_FILE
    target.write_text(page, encoding="utf-8")
    return target
