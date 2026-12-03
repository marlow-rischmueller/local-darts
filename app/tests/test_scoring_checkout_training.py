"""F3.10d: Wählbarer fester Rest auf Basis des 170er-Finish."""

import pytest

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus, VisitPhase
from localdarts.server.report import statistics_from_events
from test_server_support import SAME, client, clock  # noqa: F401


MODE = "checkout-training-v1"


def test_fixed_start_repeats_until_limit_and_success_rate_is_recomputed():
    match = GameDriver(MatchConfig("checkout-training", ("A", "B"), rules_version=MODE,
                                  checkout_start=40, attempts=2))
    assert match.view.presentation["goal"] == ["D20"]
    for segments in (("T20",), ("D20",), ("D20",)):
        assert match.view.visit_start_score == 40
        match.throws(*segments)
        assert match.view.phase is VisitPhase.VORLAEUFIG_GESPERRT
        match.advance()
    assert match.view.visit_start_score == 40
    final = match.play("D20")
    assert match.view.status is MatchStatus.LAEUFT
    match.advance()
    assert (match.view.status, match.view.scores, match.view.winner) == (
        MatchStatus.BEENDET, {"A": 1, "B": 2}, "B",
    )
    assert statistics_from_events(match.match.events)["match"]["B"]["success_rate"] == 100.0
    assert match.correct(final.dart_id, "S20").status == "ACCEPTED"
    assert match.view.status is MatchStatus.LAEUFT and match.view.winner is None
    match.advance()
    assert match.view.status is MatchStatus.BEENDET and match.view.winner is None
    assert statistics_from_events(match.match.events)["match"]["B"]["success_rate"] == 50.0
    assert Match.replay(match.match.events).state() == match.view


@pytest.mark.parametrize(("start", "attempts", "hint"), [(2, 1, ["D1"]), (170, 50, ["T20", "T20", "D25"])])
def test_options_accept_minimum_and_maximum(client, start, attempts, hint):
    response = client.post("/api/matches", headers=SAME, json={
        "players": ["A"], "rules_version": MODE, "checkout_start": start, "attempts": attempts,
    })
    assert response.status_code == 201
    assert response.json()["presentation"]["goal"] == hint
    assert response.json()["presentation"]["progress"] == f"Versuch 1 von {attempts}"


@pytest.mark.parametrize("options", [
    *({"checkout_start": value} for value in (1, 171, 159, 162, 163, 165, 166, 168, 169, True, "40")),
    {"attempts": 0}, {"attempts": 51}, {"attempts": 1.5},
])
def test_invalid_or_unsolvable_options(client, options):
    with pytest.raises(ValueError):
        MatchConfig("invalid", ("A",), rules_version=MODE, **options)
    assert client.post("/api/matches", headers=SAME, json={
        "players": ["A"], "rules_version": MODE, **options,
    }).status_code == 422


def test_preview_describes_start_and_attempts(client):
    spec = next(row for row in client.get("/api/modes").json()["modes"] if row["rules_version"] == MODE)
    assert (spec["status"], spec["teams"], spec["bots"]) == ("freigegeben", False, False)
    fields = {field["name"]: field for field in spec["fields"]}
    assert (fields["checkout_start"]["default"], fields["checkout_start"]["minimum"],
            fields["checkout_start"]["maximum"]) == (170, 2, 170)
    assert (fields["attempts"]["default"], fields["attempts"]["minimum"], fields["attempts"]["maximum"]) == (10, 1, 50)
