"""Gemeinsame Fachregeln für Profiländerungen und Sicherungsprüfung."""

from math import isfinite

from localdarts.game import MatchConfig
from localdarts.game.config import DEFAULT_COUNT_UP_ROUNDS, X01_VERSION, is_profile_id

AVATARS = (
    ("target", "Zielscheibe", "🎯"),
    ("star", "Stern", "⭐"),
    ("bolt", "Blitz", "⚡"),
    ("fire", "Flamme", "🔥"),
    ("moon", "Mond", "🌙"),
    ("sun", "Sonne", "☀️"),
    ("leaf", "Blatt", "🍃"),
    ("diamond", "Diamant", "💎"),
    ("crown", "Krone", "👑"),
    ("rocket", "Rakete", "🚀"),
    ("anchor", "Anker", "⚓"),
    ("clover", "Kleeblatt", "🍀"),
)
DEFAULT_AVATAR = AVATARS[0][0]
AVATAR_KEYS = frozenset(key for key, _, _ in AVATARS)

_RULE_FIELDS = ("start_score", "in_rule", "out_rule", "legs_to_win_set", "sets_to_win_match")
_DEFAULT_CONFIG = MatchConfig("profile", ("Profil",)).to_data()
DEFAULT_PROFILE_PREFS = {field: _DEFAULT_CONFIG[field] for field in _RULE_FIELDS}
MODE_PROFILE_PREFS = {"rules_version": X01_VERSION, "rounds": DEFAULT_COUNT_UP_ROUNDS}
_TARGET_FIELDS = ("legs_to_win_set", "sets_to_win_match")
PROFILE_FIELDS = ("profile_id", "name", "avatar", "prefs", "created_at", "archived")


class InvalidProfile(ValueError):
    """Ungültige Profilangabe."""


def validate_profile_id(value: str) -> str:
    if not is_profile_id(value):
        raise InvalidProfile("profile_id muss eine kanonische UUID sein")
    return value


def profile_timestamp(field: str, value: int | float) -> float:
    if type(value) in (int, float):
        try:
            if isfinite(value):
                return float(value)
        except OverflowError:
            pass
    raise InvalidProfile(f"{field} muss eine endliche numerische Zeitangabe sein")


def validate_profile(row: dict, *, trim_name: bool = False) -> dict:
    """Prüft den vollständigen Profilstand vor dem Schreiben und beim Wiederherstellen."""
    if not isinstance(row, dict) or row.keys() != set(PROFILE_FIELDS):
        raise InvalidProfile("Unvollständiger oder ungültiger Profilstand")
    validate_profile_id(row["profile_id"])
    created_at = profile_timestamp("created_at", row["created_at"])
    if type(row["archived"]) is not bool:
        raise InvalidProfile("archived muss ein Wahrheitswert sein")

    name, avatar, prefs = row["name"], row["avatar"], row["prefs"]
    if not isinstance(name, str):
        raise InvalidProfile("Name muss Text sein")
    name = name.strip()
    if not trim_name and name != row["name"]:
        raise InvalidProfile("Name muss getrimmt gespeichert sein")
    if not 1 <= len(name) <= 24:
        raise InvalidProfile("Name muss 1 bis 24 Zeichen lang sein")
    try:
        name.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise InvalidProfile("Name enthält ungültige Unicode-Zeichen") from exc
    if not isinstance(avatar, str) or avatar not in AVATAR_KEYS:
        raise InvalidProfile("Unbekannter Avatar")
    if (not isinstance(prefs, dict) or not DEFAULT_PROFILE_PREFS.keys() <= prefs.keys()
            or not prefs.keys() <= (DEFAULT_PROFILE_PREFS.keys() | MODE_PROFILE_PREFS.keys())):
        raise InvalidProfile("prefs müssen genau die vorgesehenen Spielregeln enthalten")
    for field in ("start_score", *_TARGET_FIELDS):
        if type(prefs[field]) is not int:
            raise InvalidProfile(f"prefs.{field} muss eine Ganzzahl sein")
    for field in _TARGET_FIELDS:
        if prefs[field] > 20:
            raise InvalidProfile(f"prefs.{field} darf höchstens 20 sein")
    try:
        MatchConfig.from_data({"match_id": "profile", "players": [name], **prefs})
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidProfile(f"prefs enthalten ungültige Spielregeln: {exc}") from exc
    return {**row, "name": name, "created_at": created_at}
