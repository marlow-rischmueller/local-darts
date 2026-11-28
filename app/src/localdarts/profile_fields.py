"""Gemeinsame Fachregeln für Profiländerungen und Sicherungsprüfung."""

from localdarts.game import MatchConfig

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
_TARGET_FIELDS = ("legs_to_win_set", "sets_to_win_match")


class InvalidProfile(ValueError):
    """Ungültige Profilangabe."""


def validate_profile_fields(name: str, avatar: str, prefs: dict) -> str:
    """Prüft die vollständigen fachlichen Profilfelder und liefert den kanonischen Namen."""
    if not isinstance(name, str):
        raise InvalidProfile("Name muss Text sein")
    name = name.strip()
    if not 1 <= len(name) <= 24:
        raise InvalidProfile("Name muss 1 bis 24 Zeichen lang sein")
    try:
        name.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise InvalidProfile("Name enthält ungültige Unicode-Zeichen") from exc
    if not isinstance(avatar, str) or avatar not in AVATAR_KEYS:
        raise InvalidProfile("Unbekannter Avatar")
    if not isinstance(prefs, dict) or prefs.keys() != DEFAULT_PROFILE_PREFS.keys():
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
    return name
