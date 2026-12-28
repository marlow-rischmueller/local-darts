"""Statische Registry, einschließlich der Standardversion für Altpartien."""

from .base import ModeSpec, Rules
from . import (
    around_the_clock, battleship, bingo, bobs_27, bull_off, catch_40, checkout_training, count_up, cricket, fixed_checkout,
    fruit_samurai, golf, gotcha, halve_it, highscore, killer, monster_hunt, round_the_world, segment_training, shanghai,
    space_defense, streuung, target_training, treasure_hunt, x01,
)

DEFAULT_MODE = x01.SPEC.rules_version
_MODES = {
    spec.rules_version: spec
    for spec in (
        x01.SPEC,
        count_up.SPEC,
        around_the_clock.SPEC,
        bobs_27.SPEC,
        segment_training.SPEC,
        round_the_world.SPEC,
        checkout_training.CHECKOUT_121,
        checkout_training.RANDOM_CHECKOUT,
        checkout_training.FINISH_170,
        highscore.SPEC,
        cricket.STANDARD,
        cricket.CUT_THROAT,
        cricket.NO_SCORE,
        cricket.TACTICS,
        cricket.RANDOM,
        cricket.HIDDEN,
        catch_40.SPEC,
        target_training.SPEC,
        streuung.SPEC,
        fixed_checkout.SPEC,
        shanghai.SPEC,
        halve_it.HALVE_IT,
        halve_it.BERMUDA,
        killer.SPEC,
        gotcha.GOTCHA,
        gotcha.ELIMINATION,
        monster_hunt.SPEC,
        fruit_samurai.SPEC,
        bingo.LEGACY_SPEC,
        bingo.SPEC,
        golf.SPEC,
        treasure_hunt.SPEC,
        space_defense.SPEC,
        battleship.SPEC,
        bull_off.SPEC,
    )
}


def all_modes() -> tuple[ModeSpec, ...]:
    """Regulär wählbare Modi. Interne Partien bleiben über mode_for auflösbar."""
    return tuple(spec for spec in _MODES.values() if spec.selectable)


def mode_for(version: str) -> ModeSpec:
    if not isinstance(version, str) or version not in _MODES:
        raise ValueError(f"Unbekannte Spielregeln: {version!r}")
    return _MODES[version]


def rules_for(config) -> Rules:
    return mode_for(config.rules_version).rules(config)
