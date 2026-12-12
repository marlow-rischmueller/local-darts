"""Lesender Systemcheck aus vorhandenen Statusmeldungen und freiem Speicher."""

from datetime import datetime, timedelta
from pathlib import Path
import shutil

EXPECTED_CAMERAS = 3
GB = 1_000_000_000
DISK_WARN_BYTES = 5 * GB
DISK_BAD_BYTES = GB
BACKUP_WARN_DAYS = 7


def _check(tone: str, text: str) -> dict:
    return {"tone": tone, "text": text}


def _cameras(live: dict) -> dict:
    cameras = live["cameras"]
    calibration = live["calibration"]
    if not live["running"] or (not cameras and isinstance(calibration, dict) and "error" in calibration):
        return _check("neutral", "Erkennung nicht gestartet.")
    if not cameras and live["reason"].startswith("Bildquelle nicht startbar"):
        return _check("bad", "Kameras konnten nicht gestartet werden.")
    if not cameras:
        return _check("neutral", "Die Erkennung meldet noch keine Kameras.")
    statuses = {cid: entry.get("status") if isinstance(entry, dict) else None
                for cid, entry in cameras.items()}
    if "AUSGEFALLEN" in statuses.values():
        return _check("bad", "Mindestens eine Kamera ist ausgefallen.")
    if len(cameras) != EXPECTED_CAMERAS:
        return _check("bad", f"{len(cameras)} von {EXPECTED_CAMERAS} erwarteten Kameras gemeldet.")
    # Der Worker meldet nicht zugeordnete Eingänge unter device_N und markiert unbestätigte Bilder separat.
    if any(cid.startswith("device_") or status == "IDENTITAET_UNBESTAETIGT" for cid, status in statuses.items()):
        return _check("warn", "Mindestens eine Kamerazuordnung ist nicht bestätigt.")
    if any(status not in ("FRISCH", "OK") for status in statuses.values()):
        return _check("warn", "Mindestens eine Kamera liefert kein aktuelles Bild oder meldet Bildfehler.")
    return _check("ok", f"{EXPECTED_CAMERAS} von {EXPECTED_CAMERAS} Kameras bereit und zugeordnet.")


def _calibration(live: dict) -> dict:
    calibration = live["calibration"]
    if isinstance(calibration, dict):
        if "error" in calibration:
            return _check("bad", "Aktive Kalibrierung fehlt oder ist ungültig.")
        if reason := calibration.get("drift_reason"):
            return _check("warn", f"Kalibrierung prüfen empfohlen · {reason}")
        if calibration.get("dir"):
            return _check("ok", "Aktive Kalibrierung geladen und geprüft.")
    return _check("neutral", "Der Live-Worker hat noch keine Kalibrierung geprüft.")


def _storage(data_root: Path) -> dict:
    try:
        free = shutil.disk_usage(data_root).free
    except OSError:
        return _check("warn", "Freier Speicherplatz im Datenstamm konnte nicht ermittelt werden.")
    if free < DISK_BAD_BYTES:
        return _check("bad", "Weniger als 1 GB im Datenstamm frei. Speicherplatz freigeben.")
    if free < DISK_WARN_BYTES:
        return _check("warn", "Weniger als 5 GB im Datenstamm frei. Speicherplatz freigeben.")
    return _check("ok", "Mindestens 5 GB im Datenstamm frei.")


def _backup(failed: bool, last_verified_at: datetime | None, now: float) -> dict:
    if last_verified_at is None:
        last = "Noch keine erfolgreiche Sicherung gemeldet."
    else:
        local = last_verified_at.astimezone() if last_verified_at.tzinfo else last_verified_at
        stamp = local.strftime("%d.%m.%Y um %H:%M Uhr")
        last = f"Letzte erfolgreiche Sicherung am {stamp}."
    if failed:
        return _check("bad", f"Die letzte Sicherung ist fehlgeschlagen. {last}")
    if last_verified_at is None:
        return _check("warn", last)
    age = datetime.fromtimestamp(now, tz=last_verified_at.tzinfo) - last_verified_at
    if age > timedelta(days=BACKUP_WARN_DAYS):
        return _check("warn", f"Die Sicherung ist älter als {BACKUP_WARN_DAYS} Tage. {last}")
    return _check("ok", last)


def system_checks(live: dict, health: dict, data_root: Path, last_verified_at: datetime | None, now: float) -> dict:
    return {
        "cameras": _cameras(live),
        "calibration": _calibration(live),
        "storage": _storage(data_root),
        "backup": _backup(health["backup_failed"], last_verified_at, now),
        "database": (_check("bad", "Datenbank konnte nicht beschrieben werden.")
                     if health["write_failed"] else _check("ok", "Kein Datenbank-Schreibfehler gemeldet.")),
    }
