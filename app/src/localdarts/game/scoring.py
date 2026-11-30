"""Kompatibilität für Aufrufer des bisherigen Wertungsmoduls."""

from .modes.base import Rules, RulesView, SLOTS_PER_VISIT, Visit
from .modes.registry import rules_for
from .modes.x01 import X01Rules

Scoreboard = X01Rules
