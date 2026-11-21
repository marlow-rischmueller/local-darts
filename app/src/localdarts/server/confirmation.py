"""PK-19a: Bestätigungsmodus (Testmodus). Zusätzliche Metainformation zu Darts, nie Teil des Spielkerns.

Alles hier liest nur Events und Annotationen; Spielregeln, Korrekturen und Spielstand bleiben unberührt.
Eine Bestätigung blockiert nie das Spiel: Schreibfehler hier werden gemeldet, ändern aber den Spielstand nicht.

Wahrheit je Dart (abgeleitet, nicht doppelt gespeichert):
  richtig   ausdrückliche Bestätigung des Feldes (Annotation), nur wenn danach keine Korrektur folgte
  korrigiert  Nutzerkorrektur laut Spielevents (Feld und/oder Position), neuer als jede Annotation
  unklar    ausdrückliche Angabe „unklar“ (Annotation); bleibt auch nach einer späteren Korrektur bestehen (E-50),
            das aktuelle Feld steht zusätzlich in `current_field`; es entsteht nie eine Wahrheitsklasse `bestaetigt…`
  offen     nichts davon; entfernt: Dart wurde aus dem Spiel genommen
Die Spitzenposition (`tip_position`) ist davon getrennt: eine Lagemessung bestätigt kein Feld.
Zählungen (Invariante I-Z, Runde 3): Jede Zahl ist belegt oder ausdrücklich „unbekannt“ mit Spanne bzw. Grund;
fehlende Angaben werden nie zu 0 oder false. Bezugsgröße der Quote sind die tatsächlichen Darts (DEFINITIONS).
"""

from __future__ import annotations

import logging
import math
import re
import threading
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from localdarts.game import EventType, MatchConfig
from localdarts.game.state import GameState
from localdarts.storage import Annotation, EventStore, StorageError

from .report import save_report

_logger = logging.getLogger("localdarts.server")

SCHEMA = "localdarts.pk19a-confirmation/4"  # /4 (Runde 4): eine Basis für dichte Gruppen, Obergrenze 3 Darts
EXPORT_DIR = "confirmations"
CONFIRMATION_VERSION = "X-LocalDarts-Confirmation-Version"  # Antwortkopf: Version des gelieferten Dokuments
MAX_CONFIRMATION_READS = 2
READ_LOCK_TIMEOUT_S = 1.0
THROW_MODES = ("wurf", "handplatziert")
FURTHER_DART = ("ja", "nein", "unklar")
AMBIGUITY_MARKERS = ("kamera_zuordnung_unklar", "mehrdeutig")
TIP_RADIUS_MM = 250.0
DENSE_MM = 15.0  # E-48: dichte Gruppe = Spitzenabstand kleiner als 15 mm
MAX_DARTS_PER_VISIT = 3  # physische Obergrenze je Durchgang (drei Darts je Spieler und Aufnahme)
CAPTURE_REASON_WORKER = "worker_ohne_capture_referenz"  # PK-19c: nur Altdaten bzw. Worker ohne Capture-Ablage
CAPTURE_REASON_LIMIT = "worker_capture_limit"  # PK-19c: Worker-Grenze max_ambiguity_captures erreicht
CAPTURE_REASON_MANUAL = "manuell_ohne_aufnahme"
CAPTURE_SKIPPED_LIMIT = "ambiguity_capture_limit"  # Markierung der Bridge (Worker-Zeile `capture_skipped`)
UNKNOWN = "unbekannt"

# Invariante I-Z: Jede Zahl ist belegt oder ausdrücklich „unbekannt“ (mit Spanne). Die Definitionen stehen im Export.
DEFINITIONS = {
    "darts": "gebuchte, nicht entfernte Darts",
    "darts_actual": "tatsächliche Darts = gebuchte + bestätigte, nicht gebuchte weitere Darts. min: belegt (Antwort "
                    "„ja“ und danach im Durchgang nie ein Dart gebucht, auch kein später entfernter; mehrere solche Meldungen eines Durchgangs "
                    "zählen als ein Dart). max: jede Meldung mit „ja“, „unklar“ oder ohne Antwort kann ein eigener "
                    "ungebuchter Dart sein. Höchstens 3 Darts je Durchgang, auch für min: eine Antwort „ja“ bei bereits "
                    "3 gebuchten Darts widerspricht der Obergrenze und steht in limit_conflicts (Zahl der "
                    "Durchgänge). value nur bei min = max, sonst „unbekannt“",
    "ambiguities_per_100_darts": "Fälle / darts_actual * 100; „unbekannt“ mit Spanne, solange darts_actual offen ist",
    "ambiguities_per_100_booked_darts": "Fälle / darts * 100 (nur gebuchte Darts, zum Vergleich)",
    "further_dart_booked": "false = belegt nicht gebucht (danach wurde im Durchgang nie ein Dart gebucht, auch kein später entfernter); null = kein "
                           "weiterer Dart (Antwort nein); „unbekannt“ = später gebuchter Dart kann es gewesen sein "
                           "oder Antwort offen/unklar",
    "dense_basis": "eine Basis für alle Angaben zu dichten Gruppen: gebuchte, im Endstand nicht entfernte Darts "
                   "eines Durchgangs mit ihrer Endlage (korrigiert, sonst erkannt); Gruppe = Einfachverkettung mit "
                   "Spitzenabstand < 15 mm. Entfernte Darts gehören nie dazu (stuck_darts zeigt sie mit removed)",
    "dense_group": "je Mehrdeutigkeit, auf der Basis dense_basis unter den zu ihrem Zeitpunkt steckenden Darts; true "
                   "nur bei bekanntem dichtem Paar; false nur bei Antwort „nein“ und vollständig bekannten Lagen; "
                   "sonst „unbekannt“ mit dense_group_reason",
    "dense_groups": "Nenner: dichte Gruppen des Endstands aller Durchgänge (dense_basis) als Spanne; Darts ohne Lage "
                    "und mögliche ungebuchte Darts machen sie offen",
    "ambiguities_in_dense_groups": "Zähler: Mehrdeutigkeiten, zu deren Zeitpunkt mindestens zwei Darts einer Gruppe "
                                   "des Endstands steckten (dense_group true). max zusätzlich „unbekannt“, sofern im "
                                   "Durchgang eine Gruppe möglich ist. Jeder gezählte Fall liegt in einer gezählten "
                                   "Gruppe",
    "per_dense_group": "alle bekannten Gruppen des Endstands (auch ohne Fall) mit ihren Fällen; Summe der Fälle = "
                       "ambiguities_in_dense_groups.min",
    "ambiguities_per_dense_group": "ambiguities_in_dense_groups / dense_groups; „unbekannt“ mit Spanne, solange eins "
                                   "davon offen ist; null ohne Gruppe",
}
LIMITATIONS = [
    {"id": "PK-19c", "decision": "E-51",
     "text": "Seit PK-19c erzeugt der Worker bei unklarer Kamerazuordnung eine Aufnahme (capture.row_id). Ohne "
             "Referenz bleiben nur Altdaten bzw. ein Worker ohne Capture-Ablage (worker_ohne_capture_referenz), die "
             "Worker-Grenze je Lauf (worker_capture_limit) und manuelle Meldungen (manuell_ohne_aufnahme)."},
]

REPLAY_CONFIRMED = "bestaetigt"
REPLAY_FIELD = "bestaetigt_feld_korrigiert"
REPLAY_POSITION = "bestaetigt_lage_korrigiert"
REPLAY_NC = "nicht_vergleichbar"

_EDITS = (EventType.DART_CORRECTED, EventType.DART_CORRECTION_RESET, EventType.DART_REMOVED, EventType.DART_RESTORED)
_CAPTURE_ID = re.compile(r"^[A-Za-z0-9._:\-]{1,200}$")
_DEFAULT_META = {"confirmation_mode": False, "throw_mode": None, "dart_model": None}


class ConfirmationBusy(Exception):
    """Lesekapazität oder Store-Lock gerade nicht verfügbar; der Aufrufer kann später erneut lesen."""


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


def _meta_for(metas: list[Annotation], record_seq: int) -> tuple[dict, str | None]:
    """Beschreibung gilt ab dem nächsten Dart; vor der ersten Angabe gilt die erste (Rückwirkung).

    Zweiter Wert (I-Z): „angegeben“ (Angabe lag vor dem Dart), „rueckwirkend“ (erst später angegeben, unbelegt
    übernommen) oder None (keine Angabe)."""
    if not metas:
        return dict(_DEFAULT_META), None
    chosen, source = metas[0], "rueckwirkend"
    for item in metas:
        if item.event_seq < record_seq:
            chosen, source = item, "angegeben"
    return {**_DEFAULT_META, **chosen.data}, source


def _stuck_dart(dart) -> dict:
    """Spitzenlage eines steckenden Darts: korrigierte Lage (Nutzer), sonst erkannte Lage, sonst unbekannt."""
    if dart.corrected_position is not None:
        position, source = dart.corrected_position, "korrigiert"
    elif dart.position is not None:
        position, source = dart.position, "erkannt"
    else:
        position, source = None, None
    return {"dart_id": dart.dart_id, "position_mm": [float(position[0]), float(position[1])] if position else None,
            "position_source": source, "removed": bool(dart.removed)}


def _clusters(known: list[tuple[str, list[float]]]) -> list[list[int]]:
    """Einfachverkettung (Abstand < 15 mm) über bekannte Lagen; Rückgabe: Indexlisten aller Cluster."""
    parent = list(range(len(known)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(known)):
        for j in range(i + 1, len(known)):
            if math.dist(known[i][1], known[j][1]) < DENSE_MM:
                parent[find(i)] = find(j)
    clusters: dict[int, list[int]] = {}
    for i in range(len(known)):
        clusters.setdefault(find(i), []).append(i)
    return list(clusters.values())


def _dense_group(stuck: list[dict], unknown_reason: str | None) -> tuple[bool | str, list[str], str | None]:
    """Dichte Gruppe zum Zeitpunkt einer Mehrdeutigkeit (Invariante I-Z: belegt oder ausdrücklich unbekannt).

    True (mit dem größten Cluster) nur bei einem bekannten dichten Paar. False nur, wenn nichts unbekannt ist: alle
    Lagen der steckenden Darts bekannt und kein möglicher weiterer Dart (`unknown_reason` None, d. h. Antwort
    „nein“). Sonst „unbekannt“ mit Grund."""
    known = [(item["dart_id"], item["position_mm"]) for item in stuck if item["position_mm"] is not None]
    dense = [members for members in _clusters(known) if len(members) >= 2]
    if dense:
        largest = max(dense, key=lambda members: (len(members), -min(members)))
        return True, [known[i][0] for i in sorted(largest)], None
    if len(known) != len(stuck):
        return UNKNOWN, [], "lage_fehlt"
    if unknown_reason is not None:
        return UNKNOWN, [], unknown_reason
    return False, [], None


def _visit_groups(positions: list[list[float] | None], unknown_darts: int) -> tuple[int, int]:
    """Anzahl dichter Gruppen eines Durchgangs als belegte Spanne (min, max).

    `positions`: Lagen der gebuchten, nicht entfernten Darts (None = unbekannt); `unknown_darts`: zusätzlich
    mögliche, nicht gebuchte Darts ohne Lage. Ohne Unbekannte ist die Zahl exakt. Ein Dart ohne Lage kann zwei
    bekannte Gruppen verbinden (min höchstens 1, wenn eine bekannt ist) oder mit einem Einzeldart bzw. einem
    anderen Unbekannten eine neue Gruppe bilden (jede neue Gruppe braucht mindestens einen Unbekannten)."""
    known = [("", p) for p in positions if p is not None]
    clusters = _clusters(known)
    groups = sum(1 for members in clusters if len(members) >= 2)
    singles = sum(1 for members in clusters if len(members) == 1)
    unknown = unknown_darts + sum(1 for p in positions if p is None)
    if unknown == 0:
        return groups, groups
    return min(groups, 1), groups + min((unknown + singles) // 2, unknown)


def _rate(numerator: tuple[int, int], denominator: tuple[int, int], scale: float) -> tuple[float | str | None,
                                                                                          list[float] | None]:
    """Quote als Wert oder „unbekannt“ plus Spanne. None, wenn die Bezugsgröße 0 sein kann und sonst nichts bekannt
    ist (keine Quote ohne Bezugsgröße)."""
    (n_lo, n_hi), (d_lo, d_hi) = numerator, denominator
    if d_hi == 0:
        return None, None
    if d_lo == 0:
        return UNKNOWN, None  # Bezugsgröße kann 0 sein: keine obere Schranke der Quote
    low, high = round(n_lo / d_hi * scale, 2), round(n_hi / d_lo * scale, 2)
    value = low if (n_lo == n_hi and d_lo == d_hi) else UNKNOWN
    return value, [low, high]


def build_confirmation(events, annotations, *, generated_at: float) -> dict:
    """Reine Ableitung aus Events und Annotationen (deterministisch, ohne I/O)."""
    config = MatchConfig.from_data(events[0].data)
    game = GameState(config)
    records: dict[str, dict] = {}
    edits: dict[str, int] = {}
    touched: dict[str, int] = {}  # letzte Event-Seq je Dart (Buchung oder Bearbeitung): `dart_rev`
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
            touched[data["dart_id"]] = event.seq
        elif event.type in _EDITS:
            edits[data["dart_id"]] = event.seq
            touched[data["dart_id"]] = event.seq
            if event.type in (EventType.DART_REMOVED, EventType.DART_RESTORED):
                removal_log.append((event.seq, data["dart_id"], event.type == EventType.DART_REMOVED))
        elif event.type == EventType.BOARD_OBSERVED:
            evidence = str(data.get("evidence", ""))
            if any(marker in evidence.lower() for marker in AMBIGUITY_MARKERS):
                observed.append({"seq": event.seq, "at": event.at, "command_id": event.command_id,
                                 "visit_id": data.get("visit_id"), "evidence": evidence})
    view = game.view()
    players = {visit.visit_id: visit.player for visit in game.visits}

    def stuck_before(visit_id: str, seq: int) -> list[str]:
        """Gebuchte, nicht entfernte Darts des Durchgangs unmittelbar vor/zum Zeitpunkt `seq` (Buchungsreihenfolge)."""
        gone: set[str] = set()
        for s, dart_id, was_removed in removal_log:
            if s > seq:
                break
            (gone.add if was_removed else gone.discard)(dart_id)
        return [d for s, v, d in booked_at if v == visit_id and s <= seq and d not in gone]

    by_id = {dart.dart_id: dart for dart in view.darts}

    links: dict[str, dict] = {}
    skipped: set[str] = set()  # PK-19c: Worker-Grenze erreicht, Boardmeldung ohne Aufnahme
    for item in annotations:
        if item.kind == "capture_link":
            ref = valid_capture_ref(item.data.get("capture_ref"))
            if ref:
                links[item.key] = ref
            elif item.data.get("capture_skipped") == CAPTURE_SKIPPED_LIMIT:
                skipped.add(item.key)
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
        meta, meta_source = _meta_for(metas, record["seq"])
        edit_seq = edits.get(dart.dart_id)
        explicit = verdicts.get(dart.dart_id)
        if explicit is not None and explicit.data.get("verdict") == "richtig" \
                and edit_seq is not None and edit_seq > explicit.event_seq:
            explicit = None  # später korrigiert/entfernt/wiederhergestellt: nur „richtig“ wird ungültig, „unklar“ bleibt
        verdict_field = explicit.data.get("field") if explicit is not None else None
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
            "current_field": final_field,
            "verdict_field": verdict_field,
            "dart_rev": touched.get(dart.dart_id, record["seq"]),
            "corrected_position_mm": list(dart.corrected_position) if dart.corrected_position is not None else None,
            "corrected": dart.corrected,
            "verdict": verdict,
            "confirmed_field": confirmed_field,
            "replay_truth_class": replay_class,
            "replay_truth_reason": reason,
            "tip_position_mm": (tip.data.get("position_mm") if tip else None),
            "throw_mode": meta["throw_mode"],
            "dart_model": meta["dart_model"],
            "meta_source": meta_source,
        })

    ambiguities = []
    entries = [dict(source="worker", key=f"obs:{o['seq']}", seq=o["seq"], at=o["at"], visit_id=o["visit_id"],
                    evidence=o["evidence"], command_id=o["command_id"], note=None) for o in observed]
    for item in annotations:
        if item.kind == "ambiguity_report":
            entries.append(dict(source="manuell", key=item.key, seq=item.event_seq, at=item.at,
                                visit_id=item.data.get("visit_id"), evidence="", command_id=None,
                                note=item.data.get("note")))
    known_visits = set(players)
    # Gebuchte, nicht entfernte Darts je Durchgang (Endstand) mit Buchungs-Seq: Grundlage der tatsächlichen Darts.
    final_booked: dict[str, list[tuple[int, object]]] = {}
    for seq, visit_id, dart_id in booked_at:
        dart = by_id.get(dart_id)
        if dart is not None and not dart.removed:
            final_booked.setdefault(visit_id, []).append((seq, dart))
    possible = {"ja": "weiterer_dart_ohne_lage", "unklar": "weiterer_dart_unklar", "offen": "weiterer_dart_offen"}
    for entry in entries:
        answer = answers.get(entry["key"])
        further = answer.data.get("further_dart") if answer else "offen"
        visit_id = entry["visit_id"] if entry["visit_id"] in known_visits else None
        if visit_id is None:
            before, stuck = None, []
            dense, dense_darts, dense_reason = UNKNOWN, [], "durchgang_unbekannt"
        else:
            stuck_ids = stuck_before(visit_id, entry["seq"])
            before = len(stuck_ids)
            stuck = [_stuck_dart(by_id[d]) for d in stuck_ids if d in by_id]
            # Basis dense_basis: nur im Endstand nicht entfernte Darts (gleiche Basis wie der Nenner dense_groups).
            dense, dense_darts, dense_reason = _dense_group([x for x in stuck if not x["removed"]],
                                                            possible.get(further))
        # Wurde der weitere Dart gebucht? false nur belegt (danach im Durchgang kein Dart mehr gebucht), null ohne
        # weiteren Dart (Antwort nein), sonst „unbekannt“.
        if further == "nein":
            booked_later = None
        elif further == "ja" and visit_id is not None \
                and not any(s > entry["seq"] and v == visit_id for s, v, _ in booked_at):
            booked_later = False  # auch ein später gebuchter, dann entfernter Dart widerlegt „danach keiner“ (Runde 5)
        else:
            booked_later = UNKNOWN
        capture = links.get(entry["command_id"]) if entry["command_id"] else None
        reason = None
        if capture is None:
            if entry["source"] != "worker":
                reason = CAPTURE_REASON_MANUAL
            elif entry["command_id"] in skipped:
                reason = CAPTURE_REASON_LIMIT
            else:
                reason = CAPTURE_REASON_WORKER
        ambiguities.append({
            "key": entry["key"], "source": entry["source"], "event_seq": entry["seq"],
            "at": entry["at"], "at_iso": _iso(entry["at"]),
            "match_id": view.match_id, "visit_id": visit_id, "visit_no": _visit_no(visit_id),
            "player": players.get(visit_id), "darts_booked_before": before,
            "dart_no": before + 1 if before is not None else None,
            "evidence": entry["evidence"], "note": entry["note"] or (answer.data.get("note") if answer else None),
            "further_dart": further, "further_dart_booked": booked_later,
            "capture": capture, "capture_reason": reason,
            "stuck_darts": stuck, "dense_group": dense, "dense_group_darts": dense_darts,
            "dense_group_reason": dense_reason,
        })
    ambiguities.sort(key=lambda a: (a["at"], a["key"]))
    total_darts = sum(counts.values()) - counts["entfernt"]
    answer_counts = {name: sum(1 for a in ambiguities if a["further_dart"] == name)
                     for name in (*FURTHER_DART, "offen")}
    meta_now = current_meta(annotations)

    # Tatsächliche Darts (Bezugsgröße der Quote je 100 Darts) und dichte Gruppen je Durchgang, als belegte Spannen.
    # Zähler und Nenner „je dichter Gruppe“ auf derselben Basis (dense_basis): Gruppen des Endstands; ein Fall zählt in
    # der Gruppe, deren Darts zu seinem Zeitpunkt (mindestens zu zweit) steckten.
    unbooked_min = unbooked_max = conflicts = 0
    groups_min = groups_max = visits_unknown = 0
    in_dense_min = in_dense_max = 0
    groups: list[dict] = []
    empty_further = {name: 0 for name in (*FURTHER_DART, "offen")}
    for visit_id in players:
        booked = final_booked.get(visit_id, [])
        here = [a for a in ambiguities if a["visit_id"] == visit_id]
        maybe = sum(1 for a in here if a["further_dart"] in possible)
        room = max(0, MAX_DARTS_PER_VISIT - len(booked))
        claimed = 1 if any(a["further_dart_booked"] is False for a in here) else 0
        proven = min(claimed, room)  # nie mehr als 3 Darts je Durchgang (Widerspruch wird ausgewiesen)
        conflicts += claimed - proven
        extra_max = max(proven, min(room, maybe))
        unbooked_min += proven
        unbooked_max += extra_max
        positions = []
        known: list[tuple[str, list[float]]] = []
        for _, dart in booked:
            position = dart.corrected_position if dart.corrected_position is not None else dart.position
            point = [float(position[0]), float(position[1])] if position is not None else None
            positions.append(point)
            if point is not None:
                known.append((dart.dart_id, point))
        low, high = _visit_groups(positions, extra_max)
        groups_min, groups_max = groups_min + low, groups_max + high
        visits_unknown += low != high
        final_groups = []
        for members in _clusters(known):
            if len(members) >= 2:
                ids = [known[i][0] for i in members]
                final_groups.append({"group_id": f"{visit_id}:{'+'.join(ids)}", "visit_id": visit_id, "darts": ids,
                                     "ambiguities": 0, "further_dart": dict(empty_further)})
        groups.extend(final_groups)
        for item in here:
            if item["dense_group"] is True:
                owner = next(g for g in final_groups if set(item["dense_group_darts"]) <= set(g["darts"]))
                owner["ambiguities"] += 1
                owner["further_dart"][item["further_dart"]] += 1
                in_dense_min += 1
                in_dense_max += 1
            elif item["dense_group"] == UNKNOWN and high > 0:
                in_dense_max += 1  # kann in einer Gruppe dieses Durchgangs liegen
    unknown_visit = [a for a in ambiguities if a["visit_id"] is None]
    unbooked_max += sum(1 for a in unknown_visit if a["further_dart"] in possible)
    if groups_max > 0:
        in_dense_max += len(unknown_visit)
    actual = (total_darts + unbooked_min, total_darts + unbooked_max)
    cases = (len(ambiguities), len(ambiguities))
    per_100, per_100_range = _rate(cases, actual, 100.0)
    per_100_booked, _ = _rate(cases, (total_darts, total_darts), 100.0)
    dense_counts = {"ja": 0, "nein": 0, UNKNOWN: 0}
    for item in ambiguities:
        dense_counts["ja" if item["dense_group"] is True else "nein" if item["dense_group"] is False else UNKNOWN] += 1
    in_dense = (in_dense_min, in_dense_max)
    per_group, per_group_range = _rate(in_dense, (groups_min, groups_max), 1.0)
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
                   "darts_actual": {"value": actual[0] if actual[0] == actual[1] else UNKNOWN,
                                    "min": actual[0], "max": actual[1], "booked": total_darts,
                                    "unbooked_confirmed": unbooked_min,
                                    "unbooked_possible": unbooked_max - unbooked_min,
                                    "limit_conflicts": conflicts},
                   "ambiguities_per_100_darts": per_100,
                   "ambiguities_per_100_darts_range": per_100_range,
                   "ambiguities_per_100_booked_darts": per_100_booked,
                   "dense_group": dense_counts,
                   "dense_groups": {"value": groups_min if groups_min == groups_max else UNKNOWN,
                                    "min": groups_min, "max": groups_max, "visits_unknown": visits_unknown},
                   "ambiguities_in_dense_groups": {"min": in_dense[0], "max": in_dense[1]},
                   "ambiguities_per_dense_group": per_group,
                   "ambiguities_per_dense_group_range": per_group_range,
                   "per_dense_group": sorted(groups, key=lambda g: g["group_id"]),
                   "definitions": DEFINITIONS},
        "notes": ["richtig = ausdrücklich bestätigtes Feld; korrigiert = Nutzerkorrektur laut Spielverlauf; "
                  "unklar = ausdrücklich unklar; offen = keine Angabe (keine Wahrheit).",
                  "tip_position_mm ist eine Lagemessung des Nutzers und bestätigt kein Feld.",
                  "unklar bleibt nach einer späteren Korrektur bestehen; das korrigierte Feld steht in current_field.",
                  "Mehrdeutigkeiten des Workers tragen seit PK-19c (E-51) eine Aufnahme-Referenz; capture: null "
                  "nur mit capture_reason (Altdaten, Worker-Grenze, manuelle Meldung); siehe limitations.",
                  "darts_actual, dense_group und dense_groups: Zahl nur mit Beleg, sonst \"unbekannt\" mit Spanne bzw. "
                  "Grund; Definitionen in counts.definitions.",
                  "meta_source = rueckwirkend: Wurfart/Dartmodell wurden erst nach dem Dart angegeben und sind "
                  "unbelegt übernommen."],
        "limitations": LIMITATIONS,
    }


def _version(events, annotations) -> str:
    """Dokumentversion: ändert sich mit jedem Event und jeder Annotation des Spiels (Seq sind lückenlos)."""
    return f"{SCHEMA}:{events[-1].seq}.{len(annotations)}"


class Confirmations:
    """Schreibt Annotationen unter dem Store-Lock (gleiche Sperre wie Spielkommandos) und pflegt die Exportdatei."""

    def __init__(self, store: EventStore, clock: Callable[[], float], directory: Path) -> None:
        self.store = store
        self.clock = clock
        self.directory = Path(directory)
        self._mode: dict[str, bool] = {}
        self._mode_lock = threading.Lock()
        self._export_locks: dict[str, threading.Lock] = {}
        self._stale: set[str] = set()  # Exportdatei hinter der Datenbank (letzter Schreibversuch scheiterte)
        self._read_slots = threading.BoundedSemaphore(MAX_CONFIRMATION_READS)

    # --- Lesen ---------------------------------------------------------------------
    @contextmanager
    def read_slot(self):
        """I-B: gemeinsames, nicht wartendes Tor für beide HTTP-Leserouten, auch bei Browserabbruch.

        Vor dem Aufruf der Lesemethode betreten: Selbst eine dort hängende Funktion belegt höchstens zwei Threads.
        Interne Exporte und Schreibpfade erwerben keinen Leseplatz und warten damit nie auf dieses Tor.
        """
        if not self._read_slots.acquire(blocking=False):
            raise ConfirmationBusy()
        try:
            yield
        finally:
            self._read_slots.release()

    @contextmanager
    def _read_lock(self):
        """Lesen wartet höchstens eine Sekunde auf den Store-Lock; Schreibsperren bleiben unverändert."""
        if not self.store.lock.acquire(timeout=READ_LOCK_TIMEOUT_S):
            raise ConfirmationBusy()
        try:
            yield
        finally:
            self.store.lock.release()

    def document(self, match_id: str) -> dict:
        return self.versioned(match_id)[0]

    def versioned(self, match_id: str) -> tuple[dict, str]:
        """Dokument und seine Version (aus demselben, unter der Sperre gelesenen Stand)."""
        with self._read_lock():
            try:
                events = self.store.load_events(match_id)
            except StorageError as exc:
                if "Unbekanntes Match" in str(exc):
                    raise ConfirmationError("match_not_found", not_found=True) from exc
                raise
            annotations = self.store.load_annotations(match_id)
        return build_confirmation(events, annotations, generated_at=self.clock()), _version(events, annotations)

    def version(self, match_id: str) -> str:
        """Version des Dokuments ohne es zu erzeugen (Invariante I-A: Anzeige erkennt jede Änderung des Dokuments,
        auch ohne Revisionssprung des Spiels, z. B. eine weitere Sperrmeldung oder eine Angabe eines anderen Geräts)."""
        try:
            with self._read_lock():
                events, annotations = self.store.match_versions(match_id)
        except StorageError as exc:
            if "Unbekanntes Match" in str(exc):
                raise ConfirmationError("match_not_found", not_found=True) from exc
            raise
        return f"{SCHEMA}:{events}.{annotations}"

    def _remember_mode(self, match_id: str, annotations) -> bool:
        """Der Cache wird immer aus dem persistierten Zustand abgeleitet, nie aus einer Anfrage."""
        on = bool(current_meta(annotations)["confirmation_mode"])
        with self._mode_lock:
            self._mode[match_id] = on
        return on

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
    def apply(self, match_id: str, body) -> tuple[str, dict | None, bool, str | None]:
        """Prüft und speichert eine Angabe. Rückgabe: (ACCEPTED|DUPLICATE, Dokument, Exportdatei gespeichert, Version).
        Dokument und Version sind None, wenn die Angabe gespeichert wurde, die Ableitung danach aber scheiterte."""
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
            status = "DUPLICATE" if record is None else "ACCEPTED"
            try:  # Die Angabe ist gespeichert: ein Fehler der Ableitung danach darf sie nie als „nicht gespeichert“ melden
                annotations = self.store.load_annotations(match_id)
                self._remember_mode(match_id, annotations)  # auch bei DUPLICATE: persistierter Zustand gilt
                document = build_confirmation(events, annotations, generated_at=self.clock())
                version = _version(events, annotations)
            except Exception:  # noqa: BLE001
                _logger.exception("Bestätigung: Ableitung nach gespeicherter Angabe fehlgeschlagen (Spiel %s)", match_id)
                self._mark(match_id, True)
                with self._mode_lock:
                    self._mode.pop(match_id, None)  # Modus-Cache aus dem persistierten Zustand neu ableiten
                return status, None, False, None
        saved = self.export(match_id)  # schreibt den dann aktuellen Datenbankstand, serialisiert je Spiel
        return status, document, saved, version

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
                current_rev = max((e.seq for e in events if e.data.get("dart_id") == dart.dart_id
                                   and (e.type == EventType.DART_RECORDED or e.type in _EDITS)), default=0)
                if body.shown_field != dart.segment.code or body.dart_rev != current_rev:
                    raise ConfirmationError("anzeige_veraltet")  # der Nutzer sah einen anderen Stand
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
        if clean is not None:
            data = {"capture_ref": {k: v for k, v in clean.items() if k != "row_id"}}
        elif isinstance(ref, dict) and ref == {"capture_skipped": CAPTURE_SKIPPED_LIMIT}:
            data = {"capture_skipped": CAPTURE_SKIPPED_LIMIT}  # PK-19c: Grund statt Referenz
        else:
            return False
        if not isinstance(command_id, str) or not command_id:
            return False
        try:
            with self.store.lock:
                if not self._remember_mode(match_id, self.store.load_annotations(match_id)):
                    return False  # Entscheidung aus dem persistierten Zustand
                self.store.add_annotation(match_id, annotation_id=f"cap:{command_id}"[:200], kind="capture_link",
                                          key=command_id[:200], at=self.clock(), data=data)
        except Exception:  # noqa: BLE001 - die Bestätigung darf das Spiel nie stören
            return False
        self.export(match_id)  # die Exportdatei muss die Verknüpfung enthalten
        return True

    # --- Exportdatei -----------------------------------------------------------------
    def _save(self, document: dict) -> bool:
        try:
            save_report(self.directory, document)
            return True
        except (OSError, ValueError):
            return False

    def _export_lock(self, match_id: str) -> threading.Lock:
        with self._mode_lock:
            return self._export_locks.setdefault(match_id, threading.Lock())

    def stale(self, match_id: str) -> bool:
        """True, wenn die Exportdatei hinter der Datenbank liegt (Schreiben scheiterte; nächster Anlass versucht erneut)."""
        with self._mode_lock:
            return match_id in self._stale

    def _mark(self, match_id: str, stale: bool) -> None:
        with self._mode_lock:
            (self._stale.add if stale else self._stale.discard)(match_id)

    def export(self, match_id: str) -> bool:
        """Exportdatei schreiben. Je Spiel serialisiert; der Stand wird unter der Sperre frisch aus der Datenbank
        gelesen, so kann ein älterer Schreibvorgang nie einen neueren Stand überschreiben.

        Wirft nie (Runde 5, NIEDRIG 3): Die Bestätigung darf Spielkommandos und deren Veröffentlichung nicht stören.
        Jeder Fehler wird protokolliert und markiert den Export als veraltet (`stale`); der nächste Anlass versucht ihn
        erneut. Ausnahme: Spiel unbekannt (kein Export nötig)."""
        try:
            with self._export_lock(match_id):
                try:
                    document = self.document(match_id)
                except ConfirmationError:
                    return False
                ok = self._save(document)
        except Exception:  # noqa: BLE001 - jede Fehlerklasse bleibt ohne Wirkung auf das Spiel
            _logger.exception("Bestätigungsexport fehlgeschlagen (Spiel %s)", match_id)
            ok = False
        self._mark(match_id, not ok)
        if not ok:
            _logger.error("Bestätigungsexport veraltet, wird beim nächsten Anlass erneut versucht (Spiel %s)", match_id)
        return ok

    def save(self, match_id: str) -> bool:
        """Exportdatei neu schreiben (z. B. nach Korrekturen im Spiel). Nur wenn Angaben existieren. Wirft nie."""
        try:
            with self.store.lock:
                if not any(a.kind != "capture_link" for a in self.store.load_annotations(match_id)):
                    self._mark(match_id, False)
                    return False
        except Exception:  # noqa: BLE001
            _logger.exception("Bestätigungsexport: Angaben nicht lesbar (Spiel %s)", match_id)
            self._mark(match_id, True)
            return False
        return self.export(match_id)

    def rebuild_all(self) -> int:
        """Beim Start: Exportdateien aller Spiele mit Angaben aus der Datenbank neu schreiben (Absturzfolge)."""
        count = 0
        try:
            matches = self.store.annotated_matches()
        except Exception:  # noqa: BLE001 - der Start darf an der Bestätigung nie scheitern
            _logger.exception("Bestätigungsexport: Spiele mit Angaben nicht lesbar")
            return 0
        for match_id in matches:
            count += bool(self.save(match_id))
        return count
