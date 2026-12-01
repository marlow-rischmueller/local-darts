"""F3.10c2: Aufdecken und erneutes Verdecken aus den gültigen Treffern."""

from localdarts.game import Match
from test_scoring_cricket_random import EXAMPLE_ID, cricket, details
from test_server_support import client, clock, command, dart, get_state, new_match, ok  # noqa: F401


MODE = "cricket-hidden-v1"


def test_hidden_target_is_revealed_by_correction_and_hidden_by_reset(client):
    mid = EXAMPLE_ID
    hidden = "? · ? · ?"
    state = new_match(client, match_id=mid, players=["A", "B"], rules_version=MODE,
                      target_count=3, include_bull=0)

    def card_details(cards):
        return [card["detail"] for card in cards.values()]

    assert card_details(state["presentation"]["cards"]) == [hidden, hidden]
    state = ok(dart(client, mid, "T20"))
    assert card_details(state["presentation"]["cards"]) == [hidden, hidden]
    assert state["darts"][0]["effect"] == "0 Marks · 0 Punkte"
    dart_id = state["darts"][0]["dart_id"]
    state = ok(command(client, mid, "correct_dart", segment="D3", dart_id=dart_id,
                       base_revision=state["revision"]))
    assert card_details(state["presentation"]["cards"]) == ["3: 2 · ? · ?", "3: 0 · ? · ?"]
    state = ok(command(client, mid, "remove_dart", dart_id=dart_id, base_revision=state["revision"]))
    assert card_details(state["presentation"]["cards"]) == [hidden, hidden]
    state = ok(command(client, mid, "restore_dart", dart_id=dart_id, base_revision=state["revision"]))
    assert card_details(state["presentation"]["cards"]) == ["3: 2 · ? · ?", "3: 0 · ? · ?"]
    state = ok(command(client, mid, "reset_dart_correction", dart_id=dart_id, base_revision=state["revision"]))
    assert card_details(state["presentation"]["cards"]) == [hidden, hidden]
    assert get_state(client, mid) == state


def test_historical_correction_keeps_other_players_reveals_and_recomputes_points():
    game = cricket(MODE, target_count=3)
    hidden = " · ? · ?"
    first = game.play("T19")
    overflow = game.play("D19")
    assert overflow.effect == "0 Marks · 38 Punkte"
    game.advance()
    second = game.play("S19")
    game.play("D25")
    assert details(game.view) == ["19: 3 · Bull: 0" + hidden, "19: 1 · Bull: 2" + hidden]
    game.advance()
    before = [(dart.dart_id, dart.visit_id, dart.player) for dart in game.view.darts]
    assert game.correct(first.dart_id, "T20").status == "ACCEPTED"
    assert game.view.scores == {"A": 0, "B": 0}
    assert details(game.view) == ["19: 2 · Bull: 0" + hidden, "19: 1 · Bull: 2" + hidden]
    assert game.correct(overflow.dart_id, "MISS").status == "ACCEPTED"
    assert details(game.view) == ["19: 0 · Bull: 0" + hidden, "19: 1 · Bull: 2" + hidden]
    assert game.correct(second.dart_id, "T9").status == "ACCEPTED"
    assert details(game.view) == ["9: 0 · Bull: 0" + hidden, "9: 3 · Bull: 2" + hidden]
    assert [(dart.dart_id, dart.visit_id, dart.player) for dart in game.view.darts] == before
    assert Match.replay(game.match.events).state() == game.view
