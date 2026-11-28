"""SQLite-Profilverwaltung. Zuordnungen stammen aus den unveränderlichen Startereignissen."""

import json
from unicodedata import normalize
from uuid import uuid4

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

_SELECT = "SELECT profile_id, name, avatar, prefs, created_at, archived FROM profiles"
# Die feste Join-Reihenfolge liest auch bei LIMIT nur das Startereignis je Match.
MATCH_LINKS = (
    "SELECT m.match_id, p.key FROM matches AS m "
    "CROSS JOIN events AS e ON e.match_id=m.match_id AND e.seq=1 "
    "JOIN json_each(e.data_json, '$.profiles') AS p WHERE p.value=?"
)


class ProfileError(Exception):
    """Fachliche Ablehnung einer Profiloperation, ohne Schreibwirkung."""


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


def check_profile_log(conn) -> list[str]:
    """Vergleicht den aktuellen Bestand mit dem letzten protokollierten Zustand je UUID."""
    current = {row[0]: _profile(row) for row in conn.execute(_SELECT)}
    problems = []
    fields = ("name", "archived", "avatar", "prefs")
    latest = conn.execute(
        "SELECT profile_id, kind, new_json FROM profile_log "
        "WHERE log_id IN (SELECT MAX(log_id) FROM profile_log GROUP BY profile_id)"
    )
    for pid, kind, snapshot in latest:
        row = current.pop(pid, None)
        expected = json.loads(snapshot)
        if kind == "delete":
            if row is not None or expected is not None:
                problems.append(f"profile_log für {pid}: widersprüchlicher Löschstand")
        elif row is None:
            problems.append(f"profile_log für {pid}: fehlendes Profil")
        elif not isinstance(expected, dict):
            problems.append(f"profile_log für {pid}: letzter Profilstand fehlt")
        else:
            different = [field for field in fields if field not in expected or _json(expected[field]) != _json(row[field])]
            if different:
                problems.append(f"profile_log für {pid}: abweichende Felder {', '.join(different)}")
    problems.extend(f"profile_log für {pid}: Eintrag fehlt" for pid in current)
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
    conn.execute("INSERT INTO profile_log (profile_id, at, kind, old_json, new_json) VALUES (?,?,?,?,?)",
                 (pid, at, kind, _json(old), _json(new)))


def create_profile(conn, fields: dict, at: float) -> dict:
    pid = str(uuid4())
    row = {**fields, "profile_id": pid, "created_at": at, "archived": False}
    key = _name_key(row["name"])
    _require_free_name(conn, key, pid)
    conn.execute("INSERT INTO profiles (profile_id, name, name_key, avatar, prefs, created_at, archived) "
                 "VALUES (?,?,?,?,?,?,0)", (pid, row["name"], key, row["avatar"], _json(row["prefs"]), at))
    _log(conn, pid, at, "create", None, row)
    return row


def update_profile(conn, pid: str, changes: dict, at: float) -> dict:
    old = _require_profile(conn, pid)
    new = {**old, **changes, "prefs": {**old["prefs"], **changes.get("prefs", {})}}
    if new == old:
        return old
    key = _name_key(new["name"])
    _require_free_name(conn, key, pid)
    conn.execute("UPDATE profiles SET name=?, name_key=?, avatar=?, prefs=?, archived=? WHERE profile_id=?",
                 (new["name"], key, new["avatar"], _json(new["prefs"]), new["archived"], pid))
    kind = "update"
    if new["archived"] != old["archived"]:
        kind = "archive" if new["archived"] else "unarchive"
    _log(conn, pid, at, kind, old, new)
    return new


def delete_profile(conn, pid: str, at: float) -> None:
    old = _require_profile(conn, pid)
    if conn.execute(MATCH_LINKS + " LIMIT 1", (pid,)).fetchone() is not None:
        raise ProfileError("profile_has_matches")
    conn.execute("DELETE FROM profiles WHERE profile_id=?", (pid,))
    _log(conn, pid, at, "delete", old, None)


def validate_assignments(conn, assignments) -> None:
    for player, pid in assignments.items():
        if pid is None:
            continue
        row = conn.execute("SELECT name, archived FROM profiles WHERE profile_id=?", (pid,)).fetchone()
        if row is None or row[1]:
            raise ProfileError("profile_unavailable")
        if row[0] != player:
            raise ProfileError("profile_name_changed")
