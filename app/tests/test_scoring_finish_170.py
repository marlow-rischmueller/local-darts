"""F3.10b2: Regelbeispiele für 170er-Finish und gemeinsame Checkout-Optionen."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus, VisitPhase
from test_server_support import SAME, client, clock  # noqa: F401


MODE = "finish-170-v1"
CHECKOUT_MODES = ("checkout-121-v1", "random-checkout-v1", MODE)


def game(players=("A",), attempts=2):
    return GameDriver(MatchConfig("finish-170", players, rules_version=MODE, attempts=attempts))


def test_non_checkout_resets_rest_then_bull_finish_counts():
    match = game()
    assert match.view.visit_start_score == 170
    assert match.view.presentation["goal"] == ["T20", "T20", "D25"]
    match.throws("T20", "T20", "S25")
    match.advance()
    assert match.view.status is MatchStatus.LAEUFT and match.view.visit_start_score == 170
    assert match.view.scores == {"A": 0}
    match.throws("T20", "T20")
    assert match.view.presentation["goal"] == ["D25"]
    final = match.play("D25")
    assert final.score_after == 0
    assert match.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
    assert match.view.presentation["goal"] is None
    match.advance()
    assert (match.view.status, match.view.winner, match.view.scores) == (
        MatchStatus.BEENDET, "A", {"A": 1},
    )
    assert match.correct(final.dart_id, "S25").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT
    match.advance()
    assert match.view.status is MatchStatus.BEENDET and match.view.scores == {"A": 0}
    assert Match.replay(match.match.events).state() == match.view


@pytest.mark.parametrize("segments,kind,rest", [
    (("T20", "T20", "T17"), "BUST", 170),
    (("T20", "D25", "T20"), "BUST", 170),  # Null ohne Double.
    (("T20", "T18", "T18"), "VERSUCH_GESCHEITERT", 2),
])
def test_one_visit_always_ends_attempt(segments, kind, rest):
    match = game()
    assert match.throws(*segments)[-1].score_after == rest
    assert match.view.presentation["provisional"]["kind"] == kind
    match.advance()
    assert match.view.status is MatchStatus.LAEUFT
    assert match.view.visit_start_score == 170 and match.view.scores == {"A": 0}


@pytest.mark.parametrize("mode", CHECKOUT_MODES)
def test_api_describes_preview_and_attempts(client, mode):
    spec = next(row for row in client.get("/api/modes").json()["modes"] if row["rules_version"] == mode)
    assert (spec["status"], spec["teams"], spec["bots"]) == ("freigegeben", False, False)
    assert len(spec["fields"]) == 1
    field = spec["fields"][0]
    assert (field["name"], field["default"], field["minimum"], field["maximum"]) == ("attempts", 10, 1, 50)


@pytest.mark.parametrize("mode", CHECKOUT_MODES)
@pytest.mark.parametrize("attempts", [0, 51, True, "1", None])
def test_invalid_attempts_rejected(client, mode, attempts):
    with pytest.raises(ValueError):
        MatchConfig("invalid", ("A",), rules_version=mode, attempts=attempts)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A"], "rules_version": mode, "attempts": attempts,
    }).status_code == 422


@pytest.mark.parametrize("mode", CHECKOUT_MODES)
@pytest.mark.parametrize("attempts", [1, 50])
def test_attempt_boundaries_are_accepted(client, mode, attempts):
    response = client.post("/api/matches", headers=SAME, json={
        "players": ["A"], "rules_version": mode, "attempts": attempts,
    })
    assert response.status_code == 201
    assert response.json()["presentation"]["progress"].startswith(f"Versuch 1 von {attempts}")
