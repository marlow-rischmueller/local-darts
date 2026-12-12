"""Gemeinsame Fachregeln für Profiländerungen und Sicherungsprüfung."""

from math import isfinite

from localdarts.game.config import is_profile_id
from localdarts.game.modes.bingo import LEGACY_VERSION as BINGO_V1
from localdarts.game.modes.registry import DEFAULT_MODE, all_modes, mode_for
from localdarts.training_goals import TRAINING_METRICS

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

DEFAULT_PROFILE_PREFS = mode_for(DEFAULT_MODE).defaults()
_PROFILE_OPTIONS = {field.name: field for spec in all_modes() for field in spec.fields}
_ALL_PROFILE_FIELDS: dict[str, tuple] = {}
for _spec in all_modes():
    for _field in _spec.fields:
        _ALL_PROFILE_FIELDS[_field.name] = _ALL_PROFILE_FIELDS.get(_field.name, ()) + (_field,)


def _validate_foreign_pref(key: str, value) -> None:
    """Gespeicherte Werte anderer Modi sind gültig, wenn irgendein Modus sie mit diesem Feldnamen zulässt."""
    errors = []
    for field in _ALL_PROFILE_FIELDS[key]:
        try:
            field.value(value, for_profile=True)
            return
        except (TypeError, ValueError) as exc:
            errors.append(exc)
    raise errors[-1]
PROFILE_FIELDS = ("profile_id", "name", "avatar", "prefs", "created_at", "archived")


class InvalidProfile(ValueError):
    """Ungültige Profilangabe."""


def validate_training_goals(goals, *, allow_delete: bool = False) -> None:
    if not isinstance(goals, dict):
        raise InvalidProfile("Trainingsziele müssen nach Modus geordnet sein")
    for mode, goal in goals.items():
        if mode not in TRAINING_METRICS:
            raise InvalidProfile("Unbekannter Trainingsmodus")
        if goal is None and allow_delete:
            continue
        if not isinstance(goal, dict) or goal.keys() != {"metric", "target", "direction"}:
            raise InvalidProfile("Trainingsziel benötigt Kennzahl, Zielwert und Richtung")
        metric, target, direction = goal["metric"], goal["target"], goal["direction"]
        metrics = TRAINING_METRICS[mode]
        if not isinstance(metric, str) or metric not in metrics:
            raise InvalidProfile("Unbekannte Kennzahl für diesen Trainingsmodus")
        minimum, maximum, step = metrics[metric]
        if (type(target) not in (int, float) or not minimum <= target <= maximum
                or target != round(target, 0 if step == 1 else 2)):
            raise InvalidProfile("Ungültiger Zielwert für diese Kennzahl")
        if direction not in ("gte", "lte"):
            raise InvalidProfile("Ungültige Zielrichtung")


def profile_rule_data(prefs: dict) -> dict:
    spec = mode_for(prefs.get("rules_version", DEFAULT_MODE))
    return {"rules_version": spec.rules_version,
            **{field.name: prefs[field.name] for field in spec.fields if field.name in prefs}}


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
            or not prefs.keys() <= (_PROFILE_OPTIONS.keys() | {"rules_version", "training_goals"})):
        raise InvalidProfile("prefs enthalten unbekannte oder unvollständige Einstellungen")
    if "training_goals" in prefs:
        validate_training_goals(prefs["training_goals"])
    try:
        spec = mode_for(prefs.get("rules_version", DEFAULT_MODE))
        if not spec.selectable and spec.rules_version != BINGO_V1:
            raise ValueError(f"{spec.name} ist keine Spielvorgabe")
        own = {field.name: field for field in spec.fields}
        for key in prefs.keys() - {"rules_version", "training_goals"}:
            if key in own:
                own[key].value(prefs[key], for_profile=True)
            else:
                _validate_foreign_pref(key, prefs[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidProfile(f"prefs enthalten ungültige Spielregeln: {exc}") from exc
    return {**row, "name": name, "created_at": created_at}
