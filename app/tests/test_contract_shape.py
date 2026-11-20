"""Form der Schnittstelle: Enums, Felder, Unveränderlichkeit, Startzustand (SHAPE-*, GAME-BASE-001)."""

import dataclasses

import pytest

from helpers import driver
from localdarts.game.commands import ManualNext, RecordDart, Source
from localdarts.game.config import InRule, OutRule
from localdarts.game.dart import parse_segment
from localdarts.game.state import BoardState, MatchStatus, OperatingMode, VisitPhase

VIEW_FIELDS = {
    "match_id", "status", "revision", "rules_version", "mode", "board", "armed",
    "current_player", "current_visit_id", "phase", "visit_start_score", "in_open", "darts",
    "scores", "legs", "sets", "leg_number", "set_number", "winner",
    "provisional_checkout", "provisional_bust", "warnings", "out_rule", "checkout_hint",
}
DART_FIELDS = {
    "dart_id", "slot", "visit_id", "player", "raw_segment", "segment", "source", "position",
    "uncertain", "corrected", "score_after", "bust", "checkout",
}


@pytest.mark.parametrize(
    ("enum", "names"),
    [
        (InRule, {"STRAIGHT", "DOUBLE", "MASTER"}),
        (OutRule, {"STRAIGHT", "DOUBLE", "MASTER"}),
        (VisitPhase, {"OFFEN", "VORLAEUFIG_GESPERRT", "FINAL", "HISTORISCH_KONFLIKT"}),
        (
            OperatingMode,
            {"AUTOMATIK_FREI", "AUTOMATIK_GESPERRT", "MANUELL", "PAUSE", "RECOVERY_PRUEFUNG"},
        ),
        (BoardState, {"LEER_VERIFIZIERT", "BELEGT_VERIFIZIERT", "TEILENTNAHME", "UNBEKANNT"}),
        (MatchStatus, {"LAEUFT", "BEENDET", "ABGEBROCHEN", "HISTORISCH_KONFLIKT"}),
        (Source, {"AUTOMATISCH", "MANUELL", "BOT"}),
    ],
    ids=["in", "out", "phase", "modus", "board", "status", "herkunft"],
)
def test_shape_01_enum_names_follow_contract(enum, names):
    """SHAPE-01: Enums tragen die deutschen Vertragsnamen."""
    assert set(enum.__members__) == names


def test_shape_02_match_view_fields():
    """SHAPE-02: MatchView enthält alle Felder der Schnittstelle."""
    view = driver().view
    assert VIEW_FIELDS <= {field.name for field in dataclasses.fields(view)}


def test_shape_03_dart_view_fields():
    """SHAPE-03: DartView enthält alle Felder der Schnittstelle."""
    dart = driver().play("S20")
    assert DART_FIELDS <= {field.name for field in dataclasses.fields(dart)}


def test_shape_04_event_fields():
    """SHAPE-04: Event ist ein Datensatz mit seq, type, at, command_id, data."""
    event = driver().match.events[0]
    assert {"seq", "type", "at", "command_id", "data"} <= {
        field.name for field in dataclasses.fields(event)
    }


def test_shape_05_start_state():
    """SHAPE-05 / §2 Neues Leg: Startwert, OFFEN, Platz 1, keine Darts, keine Sieger."""
    view = driver(("A", "B")).view
    assert view.status is MatchStatus.LAEUFT
    assert view.phase is VisitPhase.OFFEN
    assert view.current_player == "A"
    assert view.current_visit_id
    assert view.visit_start_score == 501
    assert list(view.darts) == []
    assert view.scores == {"A": 501, "B": 501}
    assert view.legs == {"A": 0, "B": 0}
    assert view.sets == {"A": 0, "B": 0}
    assert (view.leg_number, view.set_number) == (1, 1)
    assert view.winner is None
    assert view.provisional_checkout is False
    assert view.provisional_bust is False


def test_shape_06_first_dart_uses_slot_one():
    """SHAPE-06 / §2: 'Dartplatz 1' ist der erste Platz."""
    assert driver().play("S20").slot == 1


def test_shape_07_views_are_immutable():
    """SHAPE-07: MatchView und DartView sind frozen dataclasses."""
    game = driver()
    dart = game.play("S20")
    view = game.view
    with pytest.raises(dataclasses.FrozenInstanceError):
        view.revision = 99
    with pytest.raises(dataclasses.FrozenInstanceError):
        dart.score_after = 1


def test_shape_08_events_and_log_are_immutable():
    """SHAPE-08: Events sind unveränderlich, das Log ist ein Tupel."""
    match = driver().match
    assert isinstance(match.events, tuple)
    with pytest.raises(dataclasses.FrozenInstanceError):
        match.events[0].seq = 99


def test_shape_09_commands_and_outcomes_are_immutable():
    """SHAPE-09: Kommandos und Outcome sind unveränderlich."""
    game = driver()
    record = game.record_command("S20")
    outcome = game.send(record)
    next_command = ManualNext(command_id="c", at=1.0, visit_id="v")
    with pytest.raises(dataclasses.FrozenInstanceError):
        record.at = 9.0
    with pytest.raises(dataclasses.FrozenInstanceError):
        next_command.at = 9.0
    with pytest.raises(dataclasses.FrozenInstanceError):
        outcome.status = "REJECTED"


def test_shape_10_record_dart_defaults():
    """SHAPE-10: RecordDart hat die Standardwerte der Schnittstelle."""
    command = RecordDart(
        command_id="c",
        at=1.0,
        visit_id="v",
        segment=parse_segment("S20"),
        source=Source.MANUELL,
    )
    assert command.base_revision is None
    assert command.position is None
    assert command.uncertain is False
    assert command.detector is None


@pytest.mark.parametrize("attribute", ["scores", "legs", "sets"])
def test_shape_11_view_mapping_does_not_alias_internal_state(attribute):
    """SHAPE-11: Änderungen an einer gelieferten Sicht erreichen den Spielzustand nicht."""
    game = driver()
    try:
        getattr(game.view, attribute)["A"] = 12345
    except TypeError:
        pass
    assert getattr(game.view, attribute)["A"] != 12345


def test_shape_12_view_darts_do_not_alias_internal_state():
    """SHAPE-12: Die Dartliste einer Sicht ist vom Spielzustand entkoppelt."""
    game = driver()
    game.play("S20")
    try:
        game.view.darts.clear()
    except AttributeError:
        pass
    assert len(game.view.darts) == 1


def test_shape_08b_event_data_is_immutable_recursively():
    """SHAPE-08 (verschärft, Version 3): auch `data` und Verschachteltes sind schreibgeschützt."""
    game = driver()
    game.play("S20", position=(1.0, 2.0))
    event = game.match.events[-1]
    with pytest.raises(TypeError):
        event.data["segment"] = "T20"
    with pytest.raises(TypeError):
        event.data["position"][0] = 9.0
