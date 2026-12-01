"""F3.10h1: Profilstatistik direkt aus gespeicherten Spielereignissen."""

from time import perf_counter

import pytest

from localdarts.game import Match, MatchConfig, MatchStatus, OperatingMode
from localdarts.game.commands import AbortMatch, CorrectDart, ManualNext, RecordDart, SetMode, Source
from localdarts.game.dart import parse_segment
from test_server_support import SAME, client, clock  # noqa: F401


@pytest.fixture
def pid(client):
    response = client.post("/api/profiles", headers=SAME, json={"name": "Anna"})
    assert response.status_code == 201
    return response.json()["profile_id"]


def accept(match, command):
    result = match.handle(command)
    assert result.status == "ACCEPTED", result.reason


def booked_visit(match, end, segments, *, correction=None):
    visit = match.state().current_visit_id
    for index, code in enumerate(segments):
        accept(match, RecordDart(f"{visit}-{index}", end - 5 + index, visit, parse_segment(code), Source.MANUELL))
    if correction:
        state = match.state()
        dart = next(dart for dart in state.darts if dart.visit_id == visit)
        accept(match, CorrectDart(f"{visit}-edit", end - 1, dart.dart_id, parse_segment(correction), state.revision))
    accept(match, ManualNext(f"{visit}-next", end, visit))


def x01_match(match_id, pid, *, at=100, two_legs=False):
    config = MatchConfig(match_id, ("Anna",), profiles={"Anna": pid} if pid else None, start_score=301,
                         legs_to_win_set=2 if two_legs else 1)
    match = Match.start(config, at)
    if two_legs:
        booked_visit(match, at + 15, ("T20", "T20", "T20"))
        accept(match, SetMode("pause", at + 16, OperatingMode.PAUSE))
        accept(match, SetMode("resume", at + 20, OperatingMode.MANUELL))
        booked_visit(match, at + 25, ("T20", "T20"))
        booked_visit(match, at + 35, ("T20", "T11", "D14"))
        booked_visit(match, at + 45, ("T20", "T20", "S20"))
        booked_visit(match, at + 55, ("MISS", "T20", "T20"))
        booked_visit(match, at + 65, ("S1", "MISS", "D20"))
    else:
        booked_visit(match, at + 15, ("T20", "T20", "S1"))
        booked_visit(match, at + 25, ("S10", "MISS", "MISS"), correction="S11")
        booked_visit(match, at + 35, ("S20", "S20", "S8"))
        booked_visit(match, at + 45, ("T20", "T9", "D17"))
    assert match.status() is MatchStatus.BEENDET
    return config, match.events


def save(client, config, events):
    client.app.state.matches.store.create_match(config, events)


def stats(client, pid, **filters):
    response = client.get(f"/api/profiles/{pid}/stats", params=filters)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def history(client, pid):
    # Gegen die Einfügereihenfolge prüfen. Das Gastspiel hat denselben Anzeigenamen.
    save(client, *x01_match("second", pid, at=200))
    save(client, *x01_match("first", pid, two_legs=True))
    save(client, *x01_match("guest", None))
    for name in ("open", "aborted"):
        config = MatchConfig(name, ("Anna",), profiles={"Anna": pid})
        match = Match.start(config, 400)
        if name == "aborted":
            accept(match, AbortMatch("abort", 410))
        save(client, config, match.events)
    return pid


def test_x01_formulas_from_corrected_visits(client, history):
    result = stats(client, history, mode="x01-v1")
    assert result["totals"] == {
        "matches": 2, "wins": 2, "legs": 3, "darts": 29,
        "match_seconds": {"sum": 106, "average": 53},
        "leg_seconds": {"sum": 106, "average": 35.33},
    }
    x01 = result["modes"]["x01-v1"]["metrics"]
    assert x01["points"] == 903
    assert x01["average"] == 93.41
    assert x01["first9_average"] == 90.23
    assert x01["single_dart_averages"] == {"1": 33.2, "2": 32, "3": 27.89}
    assert x01["average_to_170"] == 135.6  # 3 × (180 + 140 + 132) / (3 + 3 + 4)
    assert (x01["darts_per_leg"], x01["best_leg_darts"], x01["worst_leg_darts"]) == (9.67, 8, 12)
    assert (x01["legs_won"], x01["checkout_chances"], x01["checkout_rate"]) == (3, 5, 0.6)
    assert x01["highest_finish"] == 121
    assert x01["top_checkout_doubles"] == [{"field": field, "count": 1} for field in ("D14", "D17", "D20")]
    assert (x01["count_100"], x01["count_140"], x01["count_180"]) == (6, 2, 1)
    assert (x01["busts"], x01["bust_rate"]) == (1, 0.1)
    assert x01["double_estimate"] == {"attempts": 4, "hits": 3, "rate": 0.75}
    assert x01["top_fields"][0] == {"field": "T20", "count": 13}
    assert {"field": "S11", "count": 1} in x01["top_fields"]
    assert len(x01["top_fields"]) == 10
    assert all(row["field"] not in {"MISS", "S10"} for row in x01["top_fields"])
    assert result["modes"]["x01-v1"]["trend"] == {
        "metric": "average", "points": [
            {"date": "1970-01-01T00:02:45Z", "value": 106.24},
            {"date": "1970-01-01T00:04:05Z", "value": 75.25},
        ],
    }


def test_mode_filter_and_generic_aggregates_do_not_mix_units(client, history):
    for index, segments in enumerate((("T20", "S20", "MISS"), ("S20",))):
        config = MatchConfig(f"count-{index}", ("Anna", "Gast"), rules_version="count-up-v1", rounds=1,
                             profiles={"Anna": history, "Gast": None})
        at = 300 + 100 * index
        match = Match.start(config, at)
        booked_visit(match, at + 10, segments)
        booked_visit(match, at + 15, ("T20", "T20", "T20"))
        save(client, config, match.events)

    all_modes = stats(client, history, mode="all")
    assert set(all_modes["modes"]) == {"x01-v1", "count-up-v1"}
    assert all_modes["totals"] == {
        "matches": 4, "wins": 2, "legs": 3, "darts": 33,
        "match_seconds": {"sum": 136, "average": 34},
        "leg_seconds": {"sum": 106, "average": 35.33},
    }
    count_up = stats(client, history, mode="count-up-v1")
    assert set(count_up["modes"]) == {"count-up-v1"}
    mode = count_up["modes"]["count-up-v1"]
    assert count_up["totals"] == mode["totals"]
    assert (mode["totals"]["matches"], mode["totals"]["wins"], mode["totals"]["darts"]) == (2, 0, 4)
    assert mode["totals"]["leg_seconds"] == {"sum": 0, "average": None}
    assert mode["metrics"] == {"average": {"sum": 100, "average": 50, "best": 80}}
    assert mode["trend"] == {
        "metric": "average", "points": [
            {"date": "1970-01-01T00:05:15Z", "value": 80},
            {"date": "1970-01-01T00:06:55Z", "value": 20},
        ],
    }


def test_time_filter_uses_finish_in_utc_and_supports_whole_days(client, history):
    result = stats(client, history, **{"from": "1970-01-01T01:03:00+01:00", "to": "1970-01-01"})
    assert result["totals"]["matches"] == 1
    assert result["modes"]["x01-v1"]["trend"]["points"] == [
        {"date": "1970-01-01T00:04:05Z", "value": 75.25},
    ]
    assert stats(client, history, to="1970-01-01T00:04:05Z")["totals"]["matches"] == 1
    assert stats(client, history, **{"from": "1970-01-01T00:04:05Z"})["totals"]["matches"] == 1
    assert stats(client, history, **{"to": "", "from": ""})["totals"]["matches"] == 2
    empty = stats(client, history, **{"from": "1970-01-02"})
    assert empty["totals"]["matches"] == 0 and empty["modes"] == {}
    assert stats(client, history, mode="cricket-standard-v1")["totals"]["matches"] == 0


@pytest.mark.parametrize("query", [
    {"mode": "bad-mode"}, {"from": "morgen"}, {"from": "1970-01-01T00:00:00"},
    {"from": "1970-01-02", "to": "1970-01-01"},
])
def test_invalid_filters_are_rejected(client, pid, query):
    assert client.get(f"/api/profiles/{pid}/stats", params=query).status_code == 422


def test_statistics_reads_200_completed_matches_in_under_one_second(client, pid):
    for index in range(200):
        save(client, *x01_match(f"performance-{index}", pid, two_legs=True))
    started = perf_counter()
    result = stats(client, pid)
    elapsed = perf_counter() - started
    assert result["totals"]["matches"] == 200
    assert result["totals"]["darts"] == 3400
    assert elapsed < 1, f"200 Partien: {elapsed:.3f} s"
