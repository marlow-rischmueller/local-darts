"""Kommando-Protokoll: Idempotenz, Revision, Audit, veraltete Visits (EVT-03, EVT-04, GAME-BASE-002)."""

import json

import pytest

from helpers import (
    ACCEPTED,
    CONFLICT,
    DUPLICATE,
    REJECTED,
    assert_audit_only,
    assert_no_effect,
    driver,
    event_type,
    GameDriver,
    rich_config,
    rich_scenario,
)
from localdarts.game.commands import ObserveBoard, Source
from localdarts.game.dart import parse_segment
from localdarts.game.match import Match
from localdarts.game.state import BoardState, OperatingMode, VisitPhase

LEER = BoardState.LEER_VERIFIZIERT
BELEGT = BoardState.BELEGT_VERIFIZIERT
LOCKED = VisitPhase.VORLAEUFIG_GESPERRT


# Revision


def test_rev_01_each_effective_command_raises_revision_by_one():
    """REV-01: Dart, Korrektur, Next, Modus und finalisierende Entnahme: je genau +1."""
    game = driver(("A", "B"))
    revision = game.view.revision

    def expect_step(outcome):
        nonlocal revision
        assert outcome.status == ACCEPTED
        revision += 1
        assert game.view.revision == revision

    expect_step(game.record("S20"))
    expect_step(game.correct(game.view.darts[-1].dart_id, "S19"))
    expect_step(game.next_player())
    expect_step(game.set_mode(OperatingMode.PAUSE))
    expect_step(game.set_mode(OperatingMode.AUTOMATIK_FREI))
    game.observe(LEER)
    revision = game.view.revision
    expect_step(game.auto("S20"))
    expect_step(game.observe(LEER))


def test_rev_02_leg_finishing_next_is_one_revision():
    """REV-02: Auch mehrere Folgewirkungen (Leg, Match) sind nur eine Revision."""
    game = driver(("A",))
    game.reach_rest(40)
    game.play("D20")
    revision = game.view.revision
    outcome = game.next_player()
    assert game.view.revision == revision + 1
    assert outcome.status == ACCEPTED


def test_rev_03_revision_never_jumps_and_rejections_keep_it():
    """REV-03: Über ein ganzes Szenario höchstens +1 je Kommando; Abweisungen lassen sie stehen.

    Angenommene Beobachtungen erhöhen sie genau dann um 1, wenn Board oder `armed` wechseln
    (Version 3, Befund 3); wirkungslose lassen sie stehen.
    """
    game = GameDriver(rich_config())
    seen = [game.view.revision]
    shown = [(game.view.board, game.view.armed)]

    def track(command, outcome):
        revision = game.view.revision
        state = (game.view.board, game.view.armed)
        if outcome.status != ACCEPTED:
            expected = 0
        elif isinstance(command, ObserveBoard):
            expected = 1 if state != shown[-1] else 0
        else:
            expected = 1
        assert revision - seen[-1] == expected
        seen.append(revision)
        shown.append(state)

    game.after_send = track
    rich_scenario(game)
    assert len(seen) > 20


# Doppelzustellung


def duplicate_commands():
    """Baut je ein Paar (Vorbereitung, Kommando), damit alle Kommandotypen geprüft werden."""

    def record(game):
        return game.record_command("S20")

    def correct(game):
        game.play("S20")
        return game.correct_command(game.view.darts[-1].dart_id, "S19")

    def next_player(game):
        return game.next_command()

    def observe(game):
        game.play("S20")
        game.observe(BELEGT)
        return game.observe_command(LEER)

    def mode(game):
        return game.set_mode_command(OperatingMode.PAUSE)

    return [record, correct, next_player, observe, mode]


@pytest.mark.parametrize(
    "prepare", duplicate_commands(), ids=["record", "correct", "next", "observe", "mode"]
)
def test_dup_01_double_delivery_has_no_effect(prepare):
    """DUP-01 (Gegenfall Doppelzustellung): Gleiche command_id erneut: DUPLICATE, keine Wirkung."""
    game = driver(("A", "B"))
    command = prepare(game)
    assert game.send(command).status == ACCEPTED
    before = game.view
    assert_no_effect(before, game, game.send(command), DUPLICATE)


def test_dup_02_duplicate_after_turn_change_books_nothing():
    """DUP-02 / GAME-013: Dieselbe Dart-ID bleibt nach Visitwechsel DUPLICATE, kein Dart für B."""
    game = driver(("A", "B"))
    command = game.record_command("S20")
    game.send(command)
    game.advance()
    before = game.view
    assert_no_effect(before, game, game.send(command), DUPLICATE)
    assert game.view.scores["B"] == 501


def test_dup_03_same_id_with_other_payload_is_duplicate():
    """DUP-03: Die Identität hängt an der command_id, nicht am Inhalt."""
    game = driver()
    game.record("S20", command_id="fixed")
    before = game.view
    assert_no_effect(before, game, game.record("T20", command_id="fixed"), DUPLICATE)


def test_dup_04_duplicate_of_rejected_command_has_no_effect():
    """DUP-04: Auch eine Wiederholung eines abgewiesenen Kommandos ist DUPLICATE."""
    game = driver()
    command = game.record_command("S20", visit_id="unbekannt")
    assert game.send(command).status == REJECTED
    before = game.view
    assert_no_effect(before, game, game.send(command), DUPLICATE)


def test_dup_05_duplicate_recognised_after_replay():
    """DUP-05 / SYS-01-Vorbedingung: Nach Replay wird dieselbe command_id weiter erkannt."""
    game = driver()
    command = game.record_command("S20")
    game.send(command)
    restored = Match.replay(game.match.events)
    before = restored.state()
    outcome = restored.handle(command)
    assert outcome.status == DUPLICATE
    assert restored.state().revision == before.revision
    assert restored.state().scores == before.scores


def test_dup_06_duplicate_wins_over_stale_revision():
    """DUP-06: Wiederholung einer angenommenen Korrektur ist DUPLICATE, nicht CONFLICT."""
    game = driver()
    dart = game.play("S20")
    command = game.correct_command(dart.dart_id, "S19")
    game.send(command)
    before = game.view
    assert_no_effect(before, game, game.send(command), DUPLICATE)


# EVT-03: veralteter Visit


@pytest.mark.parametrize(
    "source", [Source.AUTOMATISCH, Source.MANUELL], ids=["automatisch", "manuell"]
)
def test_evt_03_late_dart_is_rejected_and_not_given_to_next_player(source):
    """EVT-03 / GAME-BASE-002: Verzögerter Dart für v1 bei UI auf v2: abgewiesen, v2 unverändert."""
    game = driver(("A", "B"))
    game.arm()
    game.play_auto("S20")
    v1 = game.view.current_visit_id
    game.observe(LEER)
    game.rearm()
    assert game.view.current_player == "B"

    before = game.view
    outcome = game.record("T20", source=source, visit_id=v1)
    assert_no_effect(before, game, outcome, REJECTED)
    assert game.visit_darts() == []
    assert game.view.scores["B"] == 501


def test_evt_03_rejection_stays_traceable():
    """EVT-03: 'Nachvollziehbar abweisen': Grund im Outcome, Audit-Event trägt die command_id."""
    game = driver(("A", "B"))
    game.play("S20")
    v1 = game.view.current_visit_id
    game.advance()
    command = game.record_command("T20", visit_id=v1)
    outcome = game.send(command)
    assert outcome.reason
    for event in outcome.events:
        assert event.command_id == command.command_id


def test_rej_01_unknown_visit_is_rejected():
    """REJ-01 (Gegenfall): Nie vergebene visit_id wird abgewiesen."""
    game = driver()
    before = game.view
    assert_no_effect(before, game, game.record("S20", visit_id="gibt-es-nicht"), REJECTED)


@pytest.mark.parametrize("command", ["next", "observe"])
def test_rej_02_stale_visit_on_close_commands(command):
    """REJ-02 (Gegenfall): Veraltete Next-/Entnahmebefehle ändern den Folgevisit nie."""
    game = driver(("A", "B", "C"))
    game.play("S20")
    v1 = game.view.current_visit_id
    game.advance()
    v2 = game.view.current_visit_id
    if command == "next":
        game.next_player(visit_id=v1)
    else:
        game.observe(LEER, visit_id=v1)
    assert game.view.current_visit_id == v2
    assert game.view.current_player == "B"


# Vierter Dart, Dart nach Bust/Checkout


def test_rej_03_fourth_dart_is_rejected():
    """REJ-03 (Gegenfall vierter Dart): Bleibt beim Visit, geht an niemand anderen."""
    game = driver(("A", "B"))
    game.throws("S20", "S20", "S20")
    before = game.view
    assert_no_effect(before, game, game.record("S20"), REJECTED)
    assert len(game.visit_darts()) == 3


def test_rej_04_fourth_automatic_dart_is_rejected():
    """REJ-04 (Gegenfall vierter Dart, automatisch): §2 'Spätere echte Würfe nicht zurechnen'."""
    game = driver(("A", "B"))
    game.arm()
    for segment in ("S20", "S20", "S20"):
        game.play_auto(segment)
    before = game.view
    assert_no_effect(before, game, game.auto("S20"), REJECTED)


@pytest.mark.parametrize(
    "source", [Source.AUTOMATISCH, Source.MANUELL], ids=["automatisch", "manuell"]
)
def test_rej_05_dart_after_bust_is_rejected(source):
    """REJ-05 (Gegenfall Dart nach Bust): Dritter Platz bleibt gesperrt."""
    game = driver(("A",))
    game.reach_rest(40)
    game.arm()
    game.play_auto("S20")
    game.play_auto("S20")
    assert game.view.phase is LOCKED
    before = game.view
    assert_no_effect(before, game, game.record("D10", source=source), REJECTED)


def test_rej_06_rejected_audit_contains_command_rejected_only():
    """REJ-06: Abgewiesenes Kommando ergänzt höchstens COMMAND_REJECTED, nichts Fachliches."""
    game = driver()
    outcome = game.record("S20", visit_id="gibt-es-nicht")
    assert_audit_only(outcome)
    if outcome.events:
        assert event_type(game.match.events[-1]) == "COMMAND_REJECTED"


# EVT-04: Revisionskonflikt


def test_evt_04_second_correction_on_old_revision_conflicts():
    """EVT-04 / GAME-BASE-002: K1 auf r2 übernommen; K2 auf r2: CONFLICT, K1 bleibt erhalten."""
    game = driver()
    first, second = game.throws("S20", "S19")
    r2 = game.view.revision

    k1 = game.correct(first.dart_id, "S10", base_revision=r2)
    assert k1.status == ACCEPTED
    r3 = game.view.revision
    assert r3 == r2 + 1

    before = game.view
    outcome = game.correct(second.dart_id, "S5", base_revision=r2)
    assert_no_effect(before, game, outcome, CONFLICT)
    darts = game.visit_darts()
    assert darts[0].segment == parse_segment("S10")
    assert darts[1].corrected is False


def test_evt_04_rebased_correction_is_accepted():
    """EVT-04: Neu bewertete K2 auf aktueller Revision wird übernommen, K1 bleibt drin."""
    game = driver()
    first, second = game.throws("S20", "S19")
    r2 = game.view.revision
    game.correct(first.dart_id, "S10", base_revision=r2)
    game.correct(second.dart_id, "S5", base_revision=r2)

    assert game.correct(second.dart_id, "S5", base_revision=game.view.revision).status == ACCEPTED
    assert [dart.score_after for dart in game.visit_darts()] == [491, 486]


def test_evt_04_record_with_stale_base_revision_conflicts():
    """EVT-04 / Schnittstelle: RecordDart mit veralteter base_revision ergibt CONFLICT."""
    game = driver()
    revision = game.view.revision
    game.play("S20")
    before = game.view
    assert_no_effect(before, game, game.record("S20", base_revision=revision), CONFLICT)


def test_evt_04_record_with_current_base_revision_is_accepted():
    """EVT-04: Aktuelle base_revision ist kein Konflikt."""
    game = driver()
    assert game.record("S20", base_revision=game.view.revision).status == ACCEPTED


def test_evt_04_record_without_base_revision_never_conflicts():
    """EVT-04: base_revision=None prüft nicht."""
    game = driver()
    game.play("S20")
    assert game.record("S20").status == ACCEPTED


# Outcome und Eventlog


def test_log_01_outcome_events_are_the_appended_tail():
    """LOG-01: Outcome.events sind genau die neu angehängten Events, in dieser Reihenfolge."""
    game = GameDriver(rich_config())
    known = [game.match.events]

    def check(_command, outcome):
        events = game.match.events
        assert events[: len(known[-1])] == known[-1], "Log ist append-only"
        assert events[len(known[-1]) :] == tuple(outcome.events)
        known.append(events)

    game.after_send = check
    rich_scenario(game)


def test_log_02_seq_is_gapless_and_rising():
    """LOG-02: seq steigt lückenlos um 1, auch über Audit-Events."""
    game = GameDriver(rich_config())
    rich_scenario(game)
    numbers = [event.seq for event in game.match.events]
    assert numbers == list(range(numbers[0], numbers[0] + len(numbers)))


def test_log_03_event_data_is_json_ready():
    """LOG-03: `data` jedes Events ist JSON-fähig."""
    game = GameDriver(rich_config())
    rich_scenario(game)
    for event in game.match.events:
        json.dumps(event.to_dict()["data"], allow_nan=False)


def test_log_04_event_carries_command_id_and_time():
    """LOG-04: Fachliches Event trägt command_id und die vom Aufrufer gelieferte Zeit."""
    game = driver()
    command = game.record_command("S20")
    outcome = game.send(command)
    assert outcome.events
    assert all(event.command_id == command.command_id for event in outcome.events)
    assert all(event.at == command.at for event in outcome.events)


def test_log_05_start_writes_event_so_replay_has_config():
    """LOG-05: Match.start hinterlässt ein Event; sonst wäre Replay ohne Konfiguration unmöglich."""
    assert len(driver().match.events) >= 1


def test_log_06_accepted_command_writes_at_least_one_event():
    """LOG-06 / GAME-004: Jede angenommene Wirkung erscheint im Log."""
    game = driver()
    assert game.record("S20").events
