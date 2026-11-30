"""Statische Registry, einschließlich der Standardversion für Altpartien."""

from .base import ModeSpec, Rules
from . import count_up, x01

DEFAULT_MODE = x01.SPEC.rules_version
_MODES = {
    spec.rules_version: spec
    for spec in (
        x01.SPEC,
        count_up.SPEC,
    )
}


def all_modes() -> tuple[ModeSpec, ...]:
    return tuple(_MODES.values())


def mode_for(version: str) -> ModeSpec:
    if not isinstance(version, str) or version not in _MODES:
        raise ValueError(f"Unbekannte Spielregeln: {version!r}")
    return _MODES[version]


def rules_for(config) -> Rules:
    return mode_for(config.rules_version).rules(config)
