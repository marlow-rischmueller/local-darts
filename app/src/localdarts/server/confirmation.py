"""PK-19a: Bestätigungsmodus (Testmodus). Zusätzliche Metainformation zu Darts, nie Teil des Spielkerns.

Alles hier liest nur Events und Annotationen; Spielregeln, Korrekturen und Spielstand bleiben unberührt.
Eine Bestätigung blockiert nie das Spiel: Schreibfehler hier werden gemeldet, ändern aber den Spielstand nicht.

Wahrheit je Dart (abgeleitet, nicht doppelt gespeichert):
  richtig   ausdrückliche Bestätigung des Feldes (Annotation), nur wenn danach keine Korrektur folgte
  korrigiert  Nutzerkorrektur laut Spielevents (Feld und/oder Position), neuer als jede Annotation
  unklar    ausdrückliche Angabe „unklar“ (Annotation, neuer als jede Korrektur)
  offen     nichts davon; entfernt: Dart wurde aus dem Spiel genommen
Die Spitzenposition (`tip_position`) ist davon getrennt: eine Lagemessung bestätigt kein Feld.
"""

from __future__ import annotations

import re
import threading
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from localdarts.game import EventType, MatchConfig
from localdarts.game.state import GameState
from localdarts.storage import Annotation, EventStore, StorageError

from .report import save_report

SCHEMA = "localdarts.pk19a-confirmation/1"
EXPORT_DIR = "confirmations"
THROW_MODES = ("wurf", "handplatziert")
FURTHER_DART = ("ja", "nein", "unklar")
AMBIGUITY_MARKERS = ("kamera_zuordnung_unklar", "mehrdeutig")
TIP_RADIUS_MM = 250.0

REPLAY_CONFIRMED = "bestaetigt"
REPLAY_FIELD = "bestaetigt_feld_korrigiert"
REPLAY_POSITION = "bestaetigt_lage_korrigiert"
REPLAY_NC = "nicht_vergleichbar"

_EDITS = (EventType.DART_CORRECTED, EventType.DART_CORRECTION_RESET, EventType.DART_REMOVED, EventType.DART_RESTORED)
_CAPTURE_ID = re.compile(r"^[A-Za-z0-9._:\-]{1,200}$")
_DEFAULT_META = {"confirmation_mode": False, "throw_mode": None, "dart_model": None}


class ConfirmationError(Exception):
    """Fachlich abgelehnt. `reason` ist ein stabiler Kurztext, `not_found` meint ein unbekanntes Match."""

    def __init__(self, reason: str, not_found: bool = False) -> None:
        super().__init__(reason)
        self.reason = reason
        self.not_found = not_found


def _iso(at: float) -> str:
    return datetime.fromtimestamp(at, tz=timezone.utc).isoformat().replace("+00:00", "Z")


def _visit_no(visit_id: str) -> int | None:
    found = re.fullmatch(r"v(\d+)", visit_id or "")
    return int(found.group(1)) if found else None


def valid_capture_ref(ref) -> dict | None:
    """Nur bekannte Felder, strenge Typen; sonst None. Pfade werden bewusst nicht übernommen."""
    if not isinstance(ref, dict):
        return None
    run_id, capture_id = ref.get("run_id"), ref.get("capture_id")
    if not (isinstance(run_id, str) and isinstance(capture_id, str)
            and _CAPTURE_ID.match(run_id) and _CAPTURE_ID.match(capture_id)):
        return None
    result = {"run_id": run_id, "capture_id": capture_id, "row_id": f"{run_id}/{capture_id}"}
    for name in ("seq", "binding"):
        value = ref.get(name)
        if type(value) is int:
            result[name] = value
    return result


def _latest(annotations, kind: str, key: str | None = None):
    found = None
    for item in annotations:
        if item.kind == kind and (key is None or item.key == key):
            found = item
    return found


def current_meta(annotations) -> dict:
    meta = _latest(annotations, "session_meta")
    return {**_DEFAULT_META, **(meta.data if meta else {})}


def _meta_for(metas: list[Annotation], record_seq: int) -> dict:
    """Beschreibung gilt ab dem nächsten Dart; vor der ersten Angabe gilt die erste (Rückwirkung)."""
    if not metas:
        return dict(_DEFAULT_META)
    chosen = metas[0]
    for item in metas:
        if item.event_seq < record_seq:
            chosen = item
    return {**_DEFAULT_META, **chosen.data}


def build_confirmation(events, annotations, *, generated_at: float) -> dict:
    """Reine Ableitung aus Events und Annotationen (deterministisch, ohne I/O)."""
    config = MatchConfig.from_data(events[0].data)
    game = GameState(config)
    records: dict[str, dict] = {}
    edits: dict[str, int] = {}
    removed: set[str] = set()
    observed: list[dict] = []
    booked_at: list[tuple[int, str, str]] = []  # (seq, visit_id, dart_id) für „Darts vor Seq“
    removal_log: list[tuple[int, str, bool]] = []  # (seq, dart_id, removed)
    for event in events:
        game.apply(event)
        data = event.data
        if event.type == EventType.DART_RECORDED:
            records[data["dart_id"]] = {"seq": event.seq, "command_id": event.command_id, "at": event.at}
            booked_at.append((event.seq, data["visit_id"], data["dart_id"]))
        elif event.type in _EDITS:
            edits[data["dart_id"]] = event.seq
            if event.type in (EventType.DART_REMOVED, EventType.DART_RESTORED):
                removal_log.append((event.seq, data["dart_id"], event.type == EventType.DART_REMOVED))
        elif event.type == EventType.BOARD_OBSERVED:
            evidence = str(data.get("evidence", ""))
            if any(marker in evidence.lower() for marker in AMBIGUITY_MARKERS):
                observed.append({"seq": event.seq, "at": event.at, "command_id": event.command_id,
                                 "visit_id": data.get("visit_id"), "evidence": evidence})
    view = game.view()
    players = {visit.visit_id: visit.player for visit in game.visits}

    def booked_before(visit_id: str, seq: int) -> int:
        """Gebuchte, nicht entfernte Darts des Durchgangs unmittelbar vor/zum Zeitpunkt `seq`."""
        gone: set[str] = set()
        for s, dart_id, was_removed in removal_log:
            if s > seq:
                break
            (gone.add if was_removed else gone.discard)(dart_id)
        return sum(1 for s, v, d in booked_at if v == visit_id and s <= seq and d not in gone)

    links: dict[str, dict] = {}
    for item in annotations:
        if item.kind == "capture_link":
            ref = valid_capture_ref(item.data.get("capture_ref"))
            if ref:
                links[item.key] = ref
    metas = [a for a in annotations if a.kind == "session_meta"]
    verdicts: dict[str, Annotation] = {}
    tips: dict[str, Annotation] = {}
    answers: dict[str, Annotation] = {}
    for item in annotations:
        if item.kind == "dart_verdict":
            verdicts[item.key] = item
        elif item.kind == "tip_position":
            tips[item.key] = item
        elif item.kind == "ambiguity_answer":
            answers[item.key] = item

    darts = []
    counts = {"richtig": 0, "korrigiert": 0, "unklar": 0, "offen": 0, "entfernt": 0}
    for dart in view.darts:
        record = records.get(dart.dart_id, {"seq": 0, "command_id": None, "at": None})
        meta = _meta_for(metas, record["seq"])
        edit_seq = edits.get(dart.dart_id)
        explicit = verdicts.get(dart.dart_id)
        if explicit is not None and edit_seq is not None and edit_seq > explicit.event_seq:
            explicit = None  # später korrigiert/entfernt/wiederhergestellt: die frühere Angabe gilt nicht mehr
        final_field = dart.segment.code
        replay_class = None
        reason = None
        confirmed_field = None
        if dart.removed:
            verdict = "entfernt"
        elif explicit is not None and explicit.data.get("verdict") == "richtig" \
                and explicit.data.get("field") == final_field:
            verdict, confirmed_field = "richtig", final_field
            if dart.corrected:
                replay_class = REPLAY_FIELD if dart.raw_segment != dart.segment else REPLAY_POSITION
            else:
                replay_class = REPLAY_CONFIRMED
        elif explicit is not None and explicit.data.get("verdict") == "unklar":
            verdict, replay_class, reason = "unklar", REPLAY_NC, "nutzer_unklar"
        elif dart.corrected:
            verdict, confirmed_field = "korrigiert", final_field
            replay_class = REPLAY_FIELD if dart.raw_segment != dart.segment else REPLAY_POSITION
        else:
            verdict = "offen"
        counts[verdict] += 1
        tip = tips.get(dart.dart_id)
        darts.append({
            "dart_id": dart.dart_id,
            "visit_id": dart.visit_id,
            "visit_no": _visit_no(dart.visit_id),
            "slot": dart.slot,
            "player": dart.player,
            "source": dart.source.name,
            "command_id": record["command_id"],
            "recorded_at": record["at"],
            "capture": links.get(record["command_id"]),
            "detected_field": dart.raw_segment.code,
            "detected_position_mm": list(dart.position) if dart.position is not None else None,
            "final_field": final_field,
            "corrected_position_mm": list(dart.corrected_position) if dart.corrected_position is not None else None,
            "corrected": dart.corrected,
            "verdict": verdict,
            "confirmed_field": confirmed_field,
            "replay_truth_class": replay_class,
            "replay_truth_reason": reason,
            "tip_position_mm": (tip.data.get("position_mm") if tip else None),
            "throw_mode": meta["throw_mode"],
            "dart_model": meta["dart_model"],
        })

    ambiguities = []
    entries = [dict(source="worker", key=f"obs:{o['seq']}", seq=o["seq"], at=o["at"], visit_id=o["visit_id"],
                    evidence=o["evidence"], command_id=o["command_id"], note=None) for o in observed]
    for item in annotations:
        if item.kind == "ambiguity_report":
            entries.append(dict(source="manuell", key=item.key, seq=item.event_seq, at=item.at,
                                visit_id=item.data.get("visit_id"), evidence="", command_id=None,
                                note=item.data.get("note")))
    for entry in entries:
        answer = answers.get(entry["key"])
        visit_id = entry["visit_id"]
        before = booked_before(visit_id, entry["seq"]) if visit_id else 0
        ambiguities.append({
            "key": entry["key"], "source": entry["source"], "event_seq": entry["seq"],
            "at": entry["at"], "at_iso": _iso(entry["at"]),
            "match_id": view.match_id, "visit_id": visit_id, "visit_no": _visit_no(visit_id),
            "player": players.get(visit_id), "darts_booked_before": before, "dart_no": before + 1,
            "evidence": entry["evidence"], "note": entry["note"] or (answer.data.get("note") if answer else None),
            "further_dart": answer.data.get("further_dart") if answer else "offen",
            "capture": links.get(entry["command_id"]) if entry["command_id"] else None,
        })
    ambiguities.sort(key=lambda a: (a["at"], a["key"]))
    total_darts = sum(counts.values()) - counts["entfernt"]
    answer_counts = {name: sum(1 for a in ambiguities if a["further_dart"] == name)
                     for name in (*FURTHER_DART, "offen")}
    meta_now = current_meta(annotations)
    return {
        "schema": SCHEMA,
        "generated_at": generated_at,
        "match_id": view.match_id,
        "match": {"players": list(config.players), "status": view.status.name, "start_score": config.start_score,
                  "rules_version": config.rules_version, "started_at": events[0].at,
                  "last_event_at": events[-1].at, "revision": view.revision},
        "meta": meta_now,
        "darts": darts,
        "ambiguities": ambiguities,
        "counts": {"darts": total_darts, **counts, "ambiguities": len(ambiguities), "further_dart": answer_counts,
                   "ambiguities_per_100_darts": round(len(ambiguities) / total_darts * 100, 2) if total_darts else None},
        "notes": ["richtig = ausdrücklich bestätigtes Feld; korrigiert = Nutzerkorrektur laut Spielverlauf; "
                  "unklar = ausdrücklich unklar; offen = keine Angabe (keine Wahrheit).",
                  "tip_position_mm ist eine Lagemessung des Nutzers und bestätigt kein Feld."],
    }


class Confirmations:
    """Schreibt Annotationen unter dem Store-Lock (gleiche Sperre wie Spielkommandos) und pflegt die Exportdatei."""

    def __init__(self, store: EventStore, clock: Callable[[], float], directory: Path) -> None:
        self.store = store
        self.clock = clock
        self.directory = Path(directory)
        self._mode: dict[str, bool] = {}
        self._mode_lock = threading.Lock()

    # --- Lesen ---------------------------------------------------------------------
    def document(self, match_id: str) -> dict:
        with self.store.lock:
            try:
                events = self.store.load_events(match_id)
            except StorageError as exc:
                if "Unbekanntes Match" in str(exc):
                    raise ConfirmationError("match_not_found", not_found=True) from exc
                raise
            annotations = self.store.load_annotations(match_id)
        return build_confirmation(events, annotations, generated_at=self.clock())

    def mode_on(self, match_id: str) -> bool:
        with self._mode_lock:
            cached = self._mode.get(match_id)
        if cached is not None:
            return cached
        try:
            on = bool(current_meta(self.store.load_annotations(match_id))["confirmation_mode"])
        except StorageError:
            return False
        with self._mode_lock:
            self._mode[match_id] = on
        return on

    # --- Schreiben -----------------------------------------------------------------
    def apply(self, match_id: str, body) -> tuple[str, dict, bool]:
        """Prüft und speichert eine Angabe. Rückgabe: (ACCEPTED|DUPLICATE, Dokument, Exportdatei gespeichert)."""
        with self.store.lock:
            try:
                events = self.store.load_events(match_id)
            except StorageError as exc:
                if "Unbekanntes Match" in str(exc):
                    raise ConfirmationError("match_not_found", not_found=True) from exc
                raise
            annotations = self.store.load_annotations(match_id)
            kind, key, data = self._plan(match_id, body, events, annotations)
            record = self.store.add_annotation(match_id, annotation_id=body.annotation_id, kind=kind, key=key,
                                               at=self.clock(), data=data)
            if kind == "session_meta":
                with self._mode_lock:
                    self._mode[match_id] = bool(data["confirmation_mode"])
            annotations = self.store.load_annotations(match_id)
            document = build_confirmation(events, annotations, generated_at=self.clock())
        saved = self._save(document)
        return ("DUPLICATE" if record is None else "ACCEPTED"), document, saved

    def _plan(self, match_id, body, events, annotations) -> tuple[str, str, dict]:
        meta = current_meta(annotations)
        if body.type == "meta":
            given = body.model_fields_set
            merged = dict(meta)
            for name in ("confirmation_mode", "throw_mode", "dart_model"):
                if name in given:
                    value = getattr(body, name)
                    if name == "dart_model":
                        value = (value or "").strip() or None
                    merged[name] = value
            return "session_meta", "", merged
        if not meta["confirmation_mode"]:
            raise ConfirmationError("bestaetigung_aus")
        game = GameState(MatchConfig.from_data(events[0].data))
        for event in events:
            game.apply(event)
        if body.type in ("dart_verdict", "tip_position"):
            dart = game.find_dart(body.dart_id)
            if dart is None:
                raise ConfirmationError("dart_unbekannt")
            if dart.removed:
                raise ConfirmationError("dart_entfernt")
            if body.type == "dart_verdict":
                return "dart_verdict", dart.dart_id, {"verdict": body.verdict, "field": dart.segment.code,
                                                      "source": dart.source.name}
            if body.position is not None and (abs(body.position[0]) > TIP_RADIUS_MM
                                              or abs(body.position[1]) > TIP_RADIUS_MM):
                raise ConfirmationError("position_ausserhalb")
            return "tip_position", dart.dart_id, {"position_mm": list(body.position) if body.position else None}
        if body.type == "ambiguity_report":
            visit_id = body.visit_id or game.current.visit_id
            if not any(v.visit_id == visit_id for v in game.visits):
                raise ConfirmationError("durchgang_unbekannt")
            return "ambiguity_report", f"man:{body.annotation_id}", {"visit_id": visit_id, "note": body.note}
        if body.type == "ambiguity_answer":
            known = {a["key"] for a in build_confirmation(events, annotations, generated_at=0.0)["ambiguities"]}
            if body.key not in known:
                raise ConfirmationError("mehrdeutigkeit_unbekannt")
            return "ambiguity_answer", body.key, {"further_dart": body.further_dart, "note": body.note}
        raise ConfirmationError("unbekannter_typ")  # pragma: no cover - Schema lässt nichts anderes zu

    def link_capture(self, match_id: str, command_id: str, ref) -> bool:
        """Für die Live-Bridge: Aufnahme-Referenz eines gebuchten Darts bzw. einer Boardmeldung speichern.

        Nur bei eingeschaltetem Modus; jeder Fehler bleibt wirkungslos für das Spiel (False)."""
        clean = valid_capture_ref(ref)
        if clean is None or not isinstance(command_id, str) or not command_id or not self.mode_on(match_id):
            return False
        try:
            with self.store.lock:
                self.store.add_annotation(match_id, annotation_id=f"cap:{command_id}"[:200], kind="capture_link",
                                          key=command_id[:200], at=self.clock(),
                                          data={"capture_ref": {k: v for k, v in clean.items() if k != "row_id"}})
        except Exception:  # noqa: BLE001 - die Bestätigung darf das Spiel nie stören
            return False
        return True

    # --- Exportdatei -----------------------------------------------------------------
    def _save(self, document: dict) -> bool:
        try:
            save_report(self.directory, document)
            return True
        except (OSError, ValueError):
            return False

    def save(self, match_id: str) -> bool:
        """Exportdatei neu schreiben (z. B. nach Korrekturen im Spiel). Nur wenn Angaben existieren."""
        try:
            with self.store.lock:
                if not any(a.kind != "capture_link" for a in self.store.load_annotations(match_id)):
                    return False
            return self._save(self.document(match_id))
        except (StorageError, ConfirmationError, OSError, ValueError):
            return False

    def rebuild_all(self) -> int:
        """Beim Start: Exportdateien aller Spiele mit Angaben aus der Datenbank neu schreiben (Absturzfolge)."""
        count = 0
        try:
            matches = self.store.annotated_matches()
        except StorageError:
            return 0
        for match_id in matches:
            count += bool(self.save(match_id))
        return count
