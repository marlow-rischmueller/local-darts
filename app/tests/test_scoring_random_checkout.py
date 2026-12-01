"""F3.10b2: Regelbeispiele und gespeicherter Zufallsverlauf für Random Checkout."""

from contextlib import closing

from helpers import GameDriver
from localdarts.game import Match, MatchConfig, MatchStatus, OperatingMode
from localdarts.server.serialize import state_json
from localdarts.storage import EventStore, GameSession


MODE = "random-checkout-v1"


def test_seeded_targets_are_equal_per_attempt_and_independent_of_previous_success():
    cfg = MatchConfig("random-example", ("A", "B"), rules_version=MODE, attempts=3)
    match = GameDriver(cfg)
    for target, route in ((120, ("T20", "S20", "D20")), (60, ("S20", "D20")), (144, ())):
        assert match.view.visit_start_score == target
        match.throws(*route)
        if route:
            assert match.record("D20").reason == "visit_locked"
        match.advance()
        assert match.view.visit_start_score == target
        match.advance()
    assert (match.view.status, match.view.winner, match.view.scores) == (
        MatchStatus.BEENDET, "A", {"A": 2, "B": 0},
    )
    assert match.view.presentation["cards"]["A"]["detail"] == "2 von 3 Versuchen · 66,7 %"


def test_random_targets_are_solvable_with_three_darts_and_vary_with_seed():
    bogey = {159, 162, 163, 165, 166, 168, 169}
    streams = []
    for seed, first in (("another-seed", 113), ("random-example", 120)):
        match = GameDriver(MatchConfig(seed, ("A",), rules_version=MODE, attempts=50))
        targets = []
        for _ in range(50):
            targets.append(match.view.visit_start_score)
            assert match.view.presentation["goal"]  # Eine Route für drei Darts.
            match.advance()
        assert targets[0] == first
        assert all(2 <= target <= 170 and target not in bogey for target in targets)
        assert match.view.status is MatchStatus.BEENDET and match.view.winner == "A"
        assert match.view.scores == {"A": 0}
        streams.append(targets)
    assert streams[0] != streams[1]


def test_equal_success_rates_draw_even_after_a_checkout():
    match = GameDriver(MatchConfig("random-example", ("A", "B"), rules_version=MODE, attempts=1))
    for _ in range(2):
        match.throws("T20", "S20", "D20")
        match.advance()
    assert match.view.status is MatchStatus.BEENDET and match.view.winner is None
    assert match.view.scores == {"A": 1, "B": 1}


def test_partial_attempt_restores_same_target_then_continues_same_sequence(tmp_path):
    cfg = MatchConfig("random-example", ("A",), rules_version=MODE, attempts=3)
    match = GameDriver(cfg)
    path = tmp_path / "random-checkout.db"
    with closing(EventStore(path)) as store:
        session = GameSession.start(store, cfg, 1)

        def persist(command, outcome):
            assert session.handle(command) == outcome

        match.after_send = persist
        match.throws("T20", "S20", "D20")
        match.advance()
        match.play("S20")
        snapshot = state_json(match.view)
        assert snapshot["presentation"]["goal"] == ["D20"]

    with closing(EventStore(path)) as store:
        session = GameSession.resume(store, cfg.match_id, 7)
        assert session.state().mode is OperatingMode.RECOVERY_PRUEFUNG
        assert state_json(session.state())["presentation"] == snapshot["presentation"]
        assert session.state().visit_start_score == 60
        match.match = Match.replay(session.events)
        match.play("D20")
        match.advance()
        assert session.state().visit_start_score == match.view.visit_start_score == 144
        assert session.events == match.match.events
        assert Match.replay(store.load_events(cfg.match_id)).state() == match.view
