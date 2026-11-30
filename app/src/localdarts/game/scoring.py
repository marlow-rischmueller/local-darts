"""Kompatibilität für Aufrufer des bisherigen Wertungsmoduls."""

from .modes.base import Rules, RulesView, SLOTS_PER_VISIT
from .modes.registry import rules_for
from .modes.x01 import X01Rules
from .modes.x01 import X01Visit as Visit

Scoreboard = X01Rules
