"""SQLite-Profilverwaltung. Zuordnungen stammen aus den unveränderlichen Startereignissen."""

import json
from unicodedata import normalize
from uuid import uuid4

from localdarts.profile_fields import (
    DEFAULT_PROFILE_PREFS, PROFILE_FIELDS, InvalidProfile, profile_timestamp, validate_profile, validate_profile_id,
    validate_training_goals,
)

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS profiles (
        profile_id TEXT NOT NULL PRIMARY KEY,
        name TEXT NOT NULL,
        name_key TEXT NOT NULL UNIQUE,
        avatar TEXT NOT NULL,
        prefs TEXT NOT NULL CHECK(json_valid(prefs) AND json_type(prefs) = 'object'),
        created_at REAL NOT NULL,
        archived INTEGER NOT NULL CHECK(archived IN (0, 1)))""",
    """CREATE TABLE IF NOT EXISTS profile_log (
        log_id INTEGER PRIMARY KEY,
        profile_id TEXT NOT NULL,
        at REAL NOT NULL,
        kind TEXT NOT NULL CHECK(kind IN ('create', 'update', 'archive', 'unarchive', 'delete')),
        old_json TEXT NOT NULL CHECK(json_valid(old_json) AND json_type(old_json) IN ('object', 'null')),
        new_json TEXT NOT NULL CHECK(json_valid(new_json) AND json_type(new_json) IN ('object', 'null')))""",
    """CREATE TRIGGER IF NOT EXISTS profile_log_no_update BEFORE UPDATE ON profile_log
        BEGIN SELECT RAISE(ABORT, 'profile_log ist append-only'); END""",
    """CREATE TRIGGER IF NOT EXISTS profile_log_no_delete BEFORE DELETE ON profile_log
        BEGIN SELECT RAISE(ABORT, 'profile_log ist append-only'); END""",
    """CREATE TRIGGER IF NOT EXISTS profile_log_no_replace BEFORE INSERT ON profile_log
        WHEN EXISTS (SELECT 1 FROM profile_log WHERE log_id=NEW.log_id)
        BEGIN SELECT RAISE(ABORT, 'profile_log ist append-only'); END""",
)

_SELECT = f"SELECT {', '.join(PROFILE_FIELDS)} FROM profiles"
# Die feste Join-Reihenfolge liest auch bei LIMIT nur das Startereignis je Match.
MATCH_LINKS = (
    "SELECT m.match_id, p.key FROM matches AS m "
    "CROSS JOIN events AS e ON e.match_id=m.match_id AND e.seq=1 "
    "JOIN json_each(e.data_json, '$.profiles') AS p WHERE p.value=?"
)


class ProfileError(Exception):
    """Fachliche Ablehnung einer Profiloperation, ohne Schreibwirkung."""


class ProfileSlotError(ProfileError):
    def __init__(self, slot: int, reason: str) -> None:
        super().__init__("profile_name_changed" if reason == "name_changed" else "profile_unavailable")
        self.slot = slot
        self.reason = reason


class DuplicatePlayers(ValueError):
    """Zwei Plätze ergeben denselben Anzeigenamen."""


def _name_key(name: str) -> str:
    return normalize("NFC", name.casefold())


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True)


def _profile(row) -> dict:
    pid, name, avatar, prefs, created_at, archived = row
    return {"profile_id": pid, "name": name, "avatar": avatar, "prefs": json.loads(prefs),
            "created_at": created_at, "archived": bool(archived)}


def list_profiles(read, include_archived: bool) -> list[dict]:
    where = "" if include_archived else " WHERE archived=0"
    return [_profile(row) for row in read(_SELECT + where + " ORDER BY name_key", ())]


def _change_kind(old: dict, new: dict) -> str:
    if old["archived"] == new["archived"]:
        return "update"
    return "archive" if new["archived"] else "unarchive"


def _unique_object(pairs) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("doppelte JSON-Schlüssel")
    return result


def _validate_log_id(log_id: int) -> None:
    if type(log_id) is not int or log_id < 1:
        raise InvalidProfile("log_id muss eine positive Ganzzahl sein")


def _validate_log_entry(pid: str, at: float, kind: str, old: dict | None, new: dict | None,
                        *, log_id: int | None = None) -> tuple[float, dict | None, dict | None]:
    """Prüft die vollständige Logzeile außer der Verbindung zur bisherigen Historie."""
    if log_id is not None:
        _validate_log_id(log_id)
    validate_profile_id(pid)
    at = profile_timestamp("at", at)
    old = validate_profile(old) if old is not None else None
    new = validate_profile(new) if new is not None else None
    if any(row is not None and row["profile_id"] != pid for row in (old, new)):
        raise InvalidProfile("profile_id passt nicht zum Profilstand")

    if kind == "create":
        if old is not None or new is None or new["archived"] or new["created_at"] != at:
            raise InvalidProfile("Anlage braucht ein aktives Profil mit created_at gleich der Logzeit")
    elif kind == "delete":
        if old is None or new is not None:
            raise InvalidProfile("Löschung braucht einen alten und keinen neuen Profilstand")
    elif (old is None or new is None or new["created_at"] != old["created_at"]
          or kind != _change_kind(old, new)):
        raise InvalidProfile("Änderungsart widerspricht den Profilständen, created_at oder Archivstatus")
    return at, old, new


def check_profile_log(conn) -> list[str]:
    """Rekonstruiert alle Profilzeilen in der Reihenfolge der append-only Log-IDs."""
    states: dict[str, dict | None] = {}
    owners: dict[str, str] = {}
    for log_id, pid, at, kind, old_json, new_json in conn.execute(
        "SELECT log_id, profile_id, at, kind, old_json, new_json FROM profile_log ORDER BY log_id"
    ):
        try:
            previous = states.get(pid)
            if (pid in states) == (kind == "create"):
                raise ValueError("genau der erste Eintrag muss eine Anlage sein")
            if kind != "create" and previous is None:
                raise ValueError("weiterer Eintrag nach Löschung")
            _, old, new = _validate_log_entry(pid, at, kind, json.loads(old_json, object_pairs_hook=_unique_object),
                                              json.loads(new_json, object_pairs_hook=_unique_object), log_id=log_id)
            if _json(old) != _json(previous):
                raise ValueError("old_json stimmt nicht mit dem vorherigen Stand überein")
            if previous is not None:
                del owners[_name_key(previous["name"])]
            if new is not None:
                key = _name_key(new["name"])
                if key in owners:
                    raise ValueError("abgeleiteter name_key ist nicht eindeutig")
                owners[key] = pid
            states[pid] = new
        except (TypeError, ValueError, OverflowError) as exc:
            return [f"profile_log für {pid}, Eintrag {log_id}: {exc}"]

    problems = []
    columns = (*PROFILE_FIELDS, "name_key")
    for stored in conn.execute(f"SELECT {', '.join(columns)} FROM profiles"):
        actual = dict(zip(columns, stored, strict=True))
        pid = actual["profile_id"]
        try:
            if type(actual["archived"]) is not int or actual["archived"] not in (0, 1):
                raise InvalidProfile("archived muss als 0 oder 1 gespeichert sein")
            row = {field: actual[field] for field in PROFILE_FIELDS}
            row["archived"] = bool(row["archived"])
            row["prefs"] = json.loads(row["prefs"], object_pairs_hook=_unique_object)
            actual["prefs"] = _json(validate_profile(row)["prefs"])
        except (TypeError, ValueError, OverflowError) as exc:
            problems.append(f"profile_log für {pid}: ungültige Profilzeile: {exc}")
            continue
        expected = states.pop(pid, None)
        if expected is None:
            problems.append(f"profile_log für {pid}: Profil ohne gültigen Log-Endstand")
            continue
        projected = {**expected, "prefs": _json(expected["prefs"]), "archived": int(expected["archived"]),
                     "name_key": _name_key(expected["name"])}
        different = [column for column in columns if projected[column] != actual[column]]
        if different:
            problems.append(f"profile_log für {pid}: abweichende Spalten {', '.join(different)}")
    problems.extend(f"profile_log für {pid}: fehlendes Profil" for pid, row in states.items() if row is not None)
    return problems


def _require_profile(conn, pid: str) -> dict:
    row = conn.execute(_SELECT + " WHERE profile_id=?", (pid,)).fetchone()
    if row is None:
        raise ProfileError("profile_not_found")
    return _profile(row)


def _require_free_name(conn, key: str, pid: str) -> None:
    if conn.execute("SELECT 1 FROM profiles WHERE name_key=? AND profile_id<>?", (key, pid)).fetchone():
        raise ProfileError("profile_name_taken")


def _log(conn, pid: str, at: float, kind: str, old: dict | None, new: dict | None) -> None:
    at, old, new = _validate_log_entry(pid, at, kind, old, new)
    cursor = conn.execute("INSERT INTO profile_log (profile_id, at, kind, old_json, new_json) VALUES (?,?,?,?,?)",
                          (pid, at, kind, _json(old), _json(new)))
    _validate_log_id(cursor.lastrowid)


def create_profile(conn, fields: dict, at: float) -> dict:
    pid = str(uuid4())
    row = {**fields, "profile_id": pid, "created_at": at, "archived": False}
    row["prefs"] = DEFAULT_PROFILE_PREFS | row["prefs"]
    row = validate_profile(row, trim_name=True)
    key = _name_key(row["name"])
    _require_free_name(conn, key, pid)
    conn.execute("INSERT INTO profiles (profile_id, name, name_key, avatar, prefs, created_at, archived) "
                 "VALUES (?,?,?,?,?,?,0)", (pid, row["name"], key, row["avatar"], _json(row["prefs"]), row["created_at"]))
    _log(conn, pid, at, "create", None, row)
    return row


def update_profile(conn, pid: str, changes: dict, at: float) -> dict:
    old = _require_profile(conn, pid)
    prefs = old["prefs"] | changes.get("prefs", {})
    if "training_goals" in changes.get("prefs", {}):
        goal_changes = prefs.pop("training_goals")
        validate_training_goals(goal_changes, allow_delete=True)
        goals = old["prefs"].get("training_goals", {}) | goal_changes
        if kept_goals := {mode: goal for mode, goal in goals.items() if goal is not None}:
            prefs["training_goals"] = kept_goals
    new = {**old, **changes, "prefs": prefs}
    new = validate_profile(new, trim_name=True)
    if new == old:
        return old
    key = _name_key(new["name"])
    _require_free_name(conn, key, pid)
    conn.execute("UPDATE profiles SET name=?, name_key=?, avatar=?, prefs=?, archived=? WHERE profile_id=?",
                 (new["name"], key, new["avatar"], _json(new["prefs"]), new["archived"], pid))
    _log(conn, pid, at, _change_kind(old, new), old, new)
    return new


def delete_profile(conn, pid: str, at: float) -> None:
    old = _require_profile(conn, pid)
    if conn.execute(MATCH_LINKS + " LIMIT 1", (pid,)).fetchone() is not None:
        raise ProfileError("profile_has_matches")
    if conn.execute(
        "SELECT 1 FROM tournaments, json_each(setup_json, '$.participants') AS participant "
        "WHERE json_extract(participant.value, '$.profile_id')=? LIMIT 1", (pid,),
    ).fetchone() is not None:
        raise ProfileError("profile_has_tournaments")
    conn.execute("DELETE FROM profiles WHERE profile_id=?", (pid,))
    _log(conn, pid, at, "delete", old, None)


def _active_profile(conn, pid: str, slot: int) -> tuple[str, str]:
    row = conn.execute("SELECT name, archived, prefs FROM profiles WHERE profile_id=?", (pid,)).fetchone()
    if row is None:
        raise ProfileSlotError(slot, "missing")
    name, archived, prefs = row
    if archived:
        raise ProfileSlotError(slot, "archived")
    return name, prefs


def validate_assignments(conn, players, assignments) -> None:
    for slot, player in enumerate(players, start=1):
        pid = assignments[player]
        if pid is not None and _active_profile(conn, pid, slot)[0] != player:
            raise ProfileSlotError(slot, "name_changed")


def resolve_lineup(conn, slots) -> tuple[dict[str, str | None], dict | None]:
    """Die Anfrage enthält Plätze. Anzeigenamen und Präferenzen stammen aus dem Store."""
    assignments = {}
    preferred = None
    for slot, guest_name, pid in sorted(slots, key=lambda place: place[0]):
        if pid is None:
            name = guest_name
        else:
            name, prefs = _active_profile(conn, pid, slot)
            if preferred is None:
                preferred = json.loads(prefs)
        if name in assignments:
            raise DuplicatePlayers("Spielernamen müssen eindeutig sein")
        assignments[name] = pid
    return assignments, preferred
