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
        members = fields(value)
        wire_fields = getattr(value, "wire_fields", None)
        if wire_fields is not None:
            by_name = {field.name: field for field in members}
            members = (by_name[name] for name in wire_fields)
        result = {}
        for field in members:
            item = getattr(value, field.name)
            if item is not None or not field.metadata.get("omit_none"):
                result[field.name] = to_json(item)
        return result
    if isinstance(value, dict):
        return {key: to_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_json(item) for item in value]
    return value


def state_json(view: MatchView) -> dict:
    return to_json(view)
