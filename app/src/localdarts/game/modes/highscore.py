"""Highscore-Preset mit der unveränderten Count-Up-Wertung."""

from dataclasses import replace

from .base import ConfigField, FinishExample
from .count_up import SPEC as COUNT_UP


SPEC = replace(
    COUNT_UP,
    rules_version="highscore-v1", name="Highscore", form_id="highscore",
    fields=(ConfigField("rounds", "Aufnahmen je Spieler", 10, minimum=1, maximum=30),),
    teams=False, accept_legacy_default_fields=False,
    help_sections=(
        COUNT_UP.help_sections[0],
        ("Ablauf", "Jeder Spieler hat {rounds} Aufnahmen mit bis zu drei Darts. "
                   "Alle regulären Feldpunkte werden addiert."),
        COUNT_UP.help_sections[2],
    ),
    finish_example=FinishExample((("T20",),) + ((),) * 18 + (("MISS",),), correction="S20"),
)
