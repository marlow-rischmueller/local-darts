"""Übersetzt Sichten des Spielkerns in reines JSON."""

from dataclasses import fields, is_dataclass
from enum import Enum

from localdarts.game import MatchView, Segment


def to_json(value):
    if isinstance(value, Enum):
        return value.name
    if isinstance(value, Segment):
        return value.code
    if is_dataclass(value):
        return {field.name: to_json(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, dict):
        return {key: to_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_json(item) for item in value]
    return value


def state_json(view: MatchView) -> dict:
    state = to_json(view)
    if view.profiles is None:
        state.pop("profiles")
    if view.bot_levels is None:
        state.pop("bot_levels")
    if view.teams is None:
        state.pop("teams")
    if view.rounds is None:
        state.pop("rounds")
        state.pop("round_number")
        for dart in state["darts"]:
            dart.pop("effect")
    return state
