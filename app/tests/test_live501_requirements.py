"""Independent acceptance cases for the Live501 correction workflow.

The new commands deliberately import inside helpers: a missing implementation is
a test failure, never a skipped test or a collection failure. All durable data
belongs to pytest's tmp_path.
"""

from contextlib import closing

import pytest

from helpers import ACCEPTED, CONFLICT, DUPLICATE, REJECTED, assert_no_effect, driver, solo_at_rest
from localdarts.game import Match, MatchStatus, OperatingMode, VisitPhase, parse_segment
from localdarts.game.state import BoardState


def edit_command(game, name, dart_id, *, revision=None):
    from localdarts.game import commands

    cls = getattr(commands, name)
    return cls(
        command_id=game.new_id(name), at=game._tick(), dart_id=dart_id,
        base_revision=game.view.revision if revision is None else revision,
    )


def edit(game, name, dart_id, **kwargs):
    return game.send(edit_command(game, name, dart_id, **kwargs))


def current(game, *, active=False):
    darts = game.visit_darts()
    return [dart for dart in darts if not dart.removed] if active else darts


def by_id(game, dart_id):
    return next(dart for dart in game.view.darts if dart.dart_id == dart_id)


def assert_prefix(game, before):
    assert [event.to_dict() for event in game.match.events[:len(before)]] == before
    assert Match.replay(game.match.events).state() == game.view


def test_remove_middle_dart_frees_a_slot_without_reusing_identity():
    game = driver()
    darts = game.throws("S20", "T20", "S1")
    before = [event.to_dict() for event in game.match.events]
    assert edit(game, "RemoveDart", darts[1].dart_id).status == ACCEPTED
    assert game.view.scores == {"A": 480}
    assert game.view.phase is VisitPhase.OFFEN
    assert [dart.slot for dart in current(game, active=True)] == [1, 2]
    removed = by_id(game, darts[1].dart_id)
    assert removed.removed and removed.raw_segment == parse_segment("T20")
    replacement = game.play("S19")
    assert replacement.dart_id not in {dart.dart_id for dart in darts}
    assert replacement.slot == 3
    assert game.view.scores == {"A": 461}
    assert game.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert_prefix(game, before)


@pytest.mark.parametrize("segments, removed_index, score", [
    (("D20",), 0, 40),
    (("S20", "S20"), 1, 20),
    (("S10", "T20"), 1, 30),
])
def test_remove_recomputes_provisional_checkout_and_bust(segments, removed_index, score):
    game = solo_at_rest(40)
    darts = game.throws(*segments)
    assert game.view.provisional_checkout or game.view.provisional_bust
    assert edit(game, "RemoveDart", darts[removed_index].dart_id).status == ACCEPTED
    assert game.view.scores == {"A": score}
    assert not game.view.provisional_checkout and not game.view.provisional_bust
    assert game.view.phase is VisitPhase.OFFEN
    assert game.view.winner is None


def test_restore_reapplies_correction_and_checkout_without_changing_raw_data():
    game = solo_at_rest(40)
    dart = game.play("S20", position=(10.0, -20.0))
    game.correct(dart.dart_id, "D20", position=(1.0, 2.0))
    assert edit(game, "RemoveDart", dart.dart_id).status == ACCEPTED
    assert game.view.scores == {"A": 40}
    assert edit(game, "RestoreDart", dart.dart_id).status == ACCEPTED
    restored = by_id(game, dart.dart_id)
    assert not restored.removed and restored.corrected
    assert restored.raw_segment == parse_segment("S20")
    assert restored.segment == parse_segment("D20")
    assert restored.position == (10.0, -20.0)
    assert restored.corrected_position == (1.0, 2.0)
    assert game.view.provisional_checkout and game.view.winner is None


def test_restore_cannot_create_four_active_darts():
    game = driver()
    darts = game.throws("S20", "S19", "S18")
    assert edit(game, "RemoveDart", darts[1].dart_id).status == ACCEPTED
    game.play("S17")
    before = game.view
    assert_no_effect(before, game, edit(game, "RestoreDart", darts[1].dart_id), REJECTED)
    assert len(current(game, active=True)) == 3


def test_remove_early_checkout_reactivates_later_recorded_darts():
    game = solo_at_rest(40)
    darts = game.throws("S1", "S1", "S1")
    game.correct(darts[0].dart_id, "D20")
    assert game.view.provisional_checkout
    assert edit(game, "RemoveDart", darts[0].dart_id).status == ACCEPTED
    assert game.view.scores == {"A": 38}
    assert [dart.score_after for dart in current(game, active=True)] == [39, 38]
    assert all(not dart.voided for dart in current(game, active=True))


@pytest.mark.parametrize("name", ["RemoveDart", "RestoreDart", "ResetDartCorrection"])
def test_edit_unknown_dart_is_audited_without_effect(name):
    game = driver()
    before = game.view
    assert_no_effect(before, game, edit(game, name, "missing"), REJECTED)


@pytest.mark.parametrize("name", ["RemoveDart", "RestoreDart", "ResetDartCorrection"])
def test_edit_requires_current_revision_and_deduplicates(name):
    game = driver()
    dart = game.play("S20")
    if name == "RestoreDart":
        assert edit(game, "RemoveDart", dart.dart_id).status == ACCEPTED
    elif name == "ResetDartCorrection":
        game.correct(dart.dart_id, "T20")
    stale = game.view.revision
    game.play("S1")
    before = game.view
    assert_no_effect(before, game, edit(game, name, dart.dart_id, revision=stale), CONFLICT)
    command = edit_command(game, name, dart.dart_id)
    assert game.send(command).status == ACCEPTED
    after = game.view
    assert_no_effect(after, game, game.send(command), DUPLICATE)


@pytest.mark.parametrize("name", ["RemoveDart", "RestoreDart", "ResetDartCorrection"])
def test_new_edit_commands_cannot_rewrite_finalized_visits(name):
    game = driver()
    dart = game.play("S20")
    game.correct(dart.dart_id, "T20")
    if name == "RestoreDart":
        assert edit(game, "RemoveDart", dart.dart_id).status == ACCEPTED
    game.advance()
    before = game.view
    assert_no_effect(before, game, edit(game, name, dart.dart_id), REJECTED)


@pytest.mark.parametrize("name", ["RemoveDart", "RestoreDart", "ResetDartCorrection"])
def test_new_edit_commands_obey_pause(name):
    game = driver()
    dart = game.play("S20")
    game.correct(dart.dart_id, "T20")
    if name == "RestoreDart":
        assert edit(game, "RemoveDart", dart.dart_id).status == ACCEPTED
    game.set_mode(OperatingMode.PAUSE)
    before = game.view
    assert_no_effect(before, game, edit(game, name, dart.dart_id), REJECTED)


def test_reset_correction_restores_original_measurement_and_clears_valid_position():
    game = driver()
    game.arm()
    dart = game.play_auto("T20", position=(12.5, -3.25), uncertain=True)
    original = [event.to_dict() for event in game.match.events]
    game.correct(dart.dart_id, "S20", position=(1.0, 2.0))
    game.correct(dart.dart_id, "S5", position=(3.0, 4.0))
    assert edit(game, "ResetDartCorrection", dart.dart_id).status == ACCEPTED
    reset = by_id(game, dart.dart_id)
    assert reset.segment == reset.raw_segment == parse_segment("T20")
    assert reset.position == (12.5, -3.25)
    assert reset.corrected_position is None and not reset.corrected
    assert reset.uncertain and game.view.scores == {"A": 441}
    assert_prefix(game, original)


def test_reset_correction_can_reintroduce_bust():
    game = solo_at_rest(40)
    dart = game.play("T20")
    game.correct(dart.dart_id, "S20")
    assert game.view.scores == {"A": 20} and not game.view.provisional_bust
    assert edit(game, "ResetDartCorrection", dart.dart_id).status == ACCEPTED
    assert game.view.provisional_bust and game.view.scores == {"A": 40}


def test_all_false_detections_removed_do_not_make_an_empty_visit_takeout():
    game = driver(("A", "B"))
    game.arm()
    dart = game.play_auto("T20")
    visit = game.view.current_visit_id
    assert edit(game, "RemoveDart", dart.dart_id).status == ACCEPTED
    game.observe(BoardState.LEER_VERIFIZIERT)
    assert game.view.current_visit_id == visit and game.view.current_player == "A"
    assert game.view.scores == {"A": 501, "B": 501}
    assert not current(game, active=True)


def test_uncertain_checkout_stays_provisional_until_complete_takeout():
    game = solo_at_rest(40)
    game.arm()
    game.play_auto("D20", uncertain=True)
    visit = game.view.current_visit_id
    assert game.view.provisional_checkout and game.view.winner is None
    assert game.view.status is MatchStatus.LAEUFT and game.view.legs == {"A": 0}
    game.observe(BoardState.TEILENTNAHME)
    assert game.view.current_visit_id == visit and game.view.winner is None
    game.observe(BoardState.LEER_VERIFIZIERT)
    assert game.view.winner == "A" and game.view.status is MatchStatus.BEENDET
    assert sum(event.type == "VISIT_FINALIZED" for event in game.match.events) >= 1


def test_live_partial_complete_and_duplicate_takeout_after_false_detection(tmp_path):
    from test_live_bridge import Env

    env = Env(tmp_path)
    try:
        env.start()
        env.ready()
        env.board(1, "LEER")
        env.dart(2, "T20", quality="UNSICHER")
        env.dart(3, "S20")
        false_dart, real_dart = env.view().darts
        binding_before_remove = env.binding()
        from localdarts.game.commands import RemoveDart

        result = env.session.handle(RemoveDart("remove-live", env.clock(), false_dart.dart_id,
                                              env.view().revision))
        assert result.status == ACCEPTED
        env.bridge.notify_changed(env.mid)
        from test_live_bridge import wait_for

        wait_for(lambda: env.proc.binding() > binding_before_remove, what="binding after remove")
        visit = env.view().current_visit_id
        env.board(4, "TEILENTNAHME")
        assert env.view().current_visit_id == visit
        assert env.view().scores["Anna"] == 481
        env.board(5, "LEER")
        final = env.view()
        assert final.current_visit_id != visit and final.current_player == "Ben"
        env.board(6, "LEER")
        env.board(6, "LEER")
        assert env.view() == final
        assert next(d for d in final.darts if d.dart_id == real_dart.dart_id).segment == parse_segment("S20")
        assert sum(event.type == "VISIT_FINALIZED" for event in env.session.events) == 1
    finally:
        env.close()


def test_remove_restore_and_reset_are_durable_append_only_audit(tmp_path):
    from localdarts.storage import EventStore, GameSession
    from test_storage_support import start_session
    from helpers import config

    path = tmp_path / "live501.db"
    with closing(EventStore(path)) as store:
        session, game = start_session(store, config(("A",), match_id="audit501"))
        game.arm()
        dart = game.play_auto("T20", position=(12.5, -3.25), uncertain=True)
        originals = [event.to_dict() for event in session.events]
        game.correct(dart.dart_id, "S20", position=(1.0, 2.0))
        assert edit(game, "RemoveDart", dart.dart_id).status == ACCEPTED
        assert edit(game, "RestoreDart", dart.dart_id).status == ACCEPTED
        assert edit(game, "ResetDartCorrection", dart.dart_id).status == ACCEPTED
        live = session.state()
        events = [event.to_dict() for event in session.events]
        assert events[:len(originals)] == originals
        assert [event["type"] for event in events[-4:]] == [
            "DART_CORRECTED", "DART_REMOVED", "DART_RESTORED", "DART_CORRECTION_RESET",
        ]
        assert [event["seq"] for event in events] == list(range(1, len(events) + 1))
    with closing(EventStore(path)) as reopened:
        assert [event.to_dict() for event in reopened.load_events("audit501")] == events
        assert reopened.load_match("audit501").state() == live
        recovered = GameSession.resume(reopened, "audit501", 1000.0).state()
        assert recovered.scores == live.scores and recovered.darts == live.darts
        assert recovered.mode is OperatingMode.RECOVERY_PRUEFUNG


def test_http_new_edit_commands_require_revision_and_preserve_raw_data(tmp_path):
    from test_server_support import FakeClock, command, dart, get_state, make_app, make_client, new_match, ok

    with make_client(make_app(tmp_path, FakeClock())) as client:
        mid = new_match(client, players=["A"])["match_id"]
        state = ok(dart(client, mid, "T20", position=[12.5, -3.25]))
        dart_id = state["darts"][0]["dart_id"]
        state = ok(command(client, mid, "correct_dart", dart_id=dart_id, segment="S20",
                           position=[1.0, 2.0], base_revision=state["revision"]))
        for type_ in ("remove_dart", "restore_dart", "reset_dart_correction"):
            missing = command(client, mid, type_, dart_id=dart_id)
            assert missing.status_code == 422
            state = ok(command(client, mid, type_, dart_id=dart_id, base_revision=state["revision"]))
        shown = state["darts"][0]
        assert shown["raw_segment"] == shown["segment"] == "T20"
        assert shown["position"] == [12.5, -3.25]
        assert shown["corrected_position"] is None and not shown["corrected"] and not shown["removed"]
        assert get_state(client, mid)["scores"] == {"A": 441}


def test_new_501_match_preserves_old_match_and_starts_with_clear_state(tmp_path):
    from test_server_support import FakeClock, dart, get_state, make_app, make_client, new_match, ok

    with make_client(make_app(tmp_path, FakeClock())) as client:
        old = new_match(client, players=["A", "B"])["match_id"]
        old_state = ok(dart(client, old, "T20"))
        fresh = new_match(client, players=["A", "B"], start_score=501, replace_match_ids=[old])["match_id"]
        assert fresh != old
        state = get_state(client, fresh)
        assert state["scores"] == {"A": 501, "B": 501} and state["darts"] == []
        assert state["winner"] is None and not state["provisional_checkout"] and not state["provisional_bust"]
        stopped = get_state(client, old)
        assert stopped["status"] == "ABGEBROCHEN" and stopped["revision"] == old_state["revision"] + 1
        assert stopped["darts"] == old_state["darts"] and stopped["scores"] == old_state["scores"]
