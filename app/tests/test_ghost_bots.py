"""BOT-002: Auswahl, eingefrorene Quelle und Buchung im X01-Spiel."""

import hashlib
import json
from contextlib import closing
from itertools import count
from uuid import UUID

import pytest

from localdarts.game import Match, MatchConfig, MatchStatus
from localdarts.game.commands import AbortMatch
from localdarts.server.serialize import state_json
from localdarts.storage import EventStore
from test_profile_statistics import accept, booked_visit, pid  # noqa: F401
from test_server_support import SAME, client, clock, command, get_state, make_app, make_client, ok  # noqa: F401

FAST = [("T20", "T20", "T20"), ("T20", "T11", "D14")]
SHORT = [("T20", "T20"), ("T20", "T20", "T20"), ("S1",)]  # Straight Out
GHOST = "Ghost von Anna"


def source(store, mid, profile, legs, *, at=100, abort=False, edit=None, **rules):
    config = MatchConfig(mid, ("Anna",), profiles={"Anna": profile}, start_score=301, **rules)
    match = Match.start(config, at)
    for visits in legs:
        for segments in visits:
            at += 10
            booked_visit(match, at, segments, correction=edit if segments[0:1] == ("S19",) else None)
    if abort:
        accept(match, AbortMatch("abort", at + 1))
    store.create_match(config, match.events)
    return match


def post_ghost(client, profile, *, slot=None, **rules):
    places = [slot if slot is not None else {"slot": 1, "ghost_profile_id": profile}]
    return client.post("/api/matches", headers=SAME, json={
        "match_id": "ghost-match", "start_score": 301, "lineup": places, **rules,
    })


def config_for(client, mid="ghost-match"):
    response = client.get(f"/api/matches/{mid}/config")
    assert response.status_code == 200, response.text
    return response.json()


def test_selects_five_won_legs_by_corrected_darts_then_leg_time(client, pid):
    store = client.app.state.matches.store
    corrected = [FAST[0], ("S19", "T11", "D14")]
    source(store, "recent", pid, [corrected], at=390, edit="T20")
    source(store, "old", pid, [FAST], at=200)
    # Leg 1 of this match is newer than "old", but leg 2 is newer than "recent".
    source(store, "aborted", pid, [FAST, [()] * 16 + FAST], at=240, abort=True, legs_to_win_set=3)
    for idx, at in enumerate((800, 900, 1000)):
        source(store, f"slow-{idx}", pid, [[("MISS",)] + FAST], at=at)
    source(store, "double-in", pid, [[("D20", "T20", "T20"), ("T20", "T15", "D18")]], in_rule="DOUBLE")
    source(store, "straight-out", pid, [SHORT], out_rule="STRAIGHT")
    config = MatchConfig("501", ("Anna",), profiles={"Anna": pid})
    game = Match.start(config, 4000)
    for idx, visit in enumerate([FAST[0], FAST[0], ("T20", "T20"), ("S1", "D10")]):
        booked_visit(game, 4010 + 10 * idx, visit)
    assert game.status() is MatchStatus.BEENDET
    store.create_match(config, game.events)
    source(store, "provisional", pid, [[]], at=5000)
    source(store, "guest", None, [FAST], at=6000)

    response = post_ghost(client, pid, replace_match_ids=["provisional"])
    assert response.status_code == 201, response.text
    bot = config_for(client)["bots"][GHOST]
    assert bot["profile_id"] == pid
    assert bot["limit"] == 5
    assert [(leg["match_id"], leg["leg"]) for leg in bot["legs"]] == [
        ("aborted", 2), ("recent", 1), ("aborted", 1), ("old", 1), ("slow-2", 1),
    ]
    assert bot["legs"][1]["visits"] == [list(visit) for visit in FAST]
    assert client.app.state.matches.store.load_events("ghost-match")[0].to_dict()["data"] == config_for(client)


def test_tracks_won_legs_even_if_profile_loses_match(client, pid):
    store = client.app.state.matches.store
    config = MatchConfig("lost", ("Anna", "Ben"), profiles={"Anna": pid, "Ben": None},
                         start_score=301, sets_to_win_match=2)
    match = Match.start(config, 100)
    for i, segments in enumerate([FAST[0], (), FAST[1], FAST[0], (), FAST[1], (), FAST[0], (), FAST[1]]):
        booked_visit(match, 110 + 10 * i, segments)
    assert match.state().winner == "Ben"
    store.create_match(config, match.events)
    response = post_ghost(client, pid)
    assert response.status_code == 201, response.text
    assert [leg["leg"] for leg in config_for(client)["bots"][GHOST]["legs"]] == [1]


def test_single_player_teams_are_excluded_as_ghost_sources(client, pid):
    store = client.app.state.matches.store
    config = MatchConfig(
        "teams", ("Anna", "Ben"), profiles={"Anna": pid, "Ben": None}, start_score=301,
        teams=[{"name": "A", "players": ["Anna"]}, {"name": "B", "players": ["Ben"]}],
    )
    match = Match.start(config, 100)
    for i, segments in enumerate((FAST[0], (), FAST[1])):
        booked_visit(match, 110 + 10 * i, segments)
    assert match.state().winner == "A"
    store.create_match(config, match.events)
    response = post_ghost(client, pid)
    assert response.status_code == 422, response.text
    assert response.json()["detail"] == "ghost_no_matching_leg"


def test_search_loads_only_latest_200_terminal_profile_matches(client, pid, monkeypatch):
    from localdarts.storage.store import _MatchReader

    store = client.app.state.matches.store
    source(store, "too-old", pid, [FAST])
    for i in range(200):
        source(store, f"recent-{i}", pid, [[("MISS",)] + FAST], at=200 + 100 * i)
    source(store, "still-open", pid, [FAST], at=30000, legs_to_win_set=2)
    loaded = []
    load_events = _MatchReader.load_events

    def track(reader, match_id):
        loaded.append(match_id)
        return load_events(reader, match_id)

    monkeypatch.setattr(_MatchReader, "load_events", track)
    response = post_ghost(client, pid, replace_match_ids=["still-open"])
    assert response.status_code == 201, response.text
    assert [mid for mid in loaded if mid.startswith("recent-")] == [f"recent-{i}" for i in reversed(range(200))]
    assert "too-old" not in loaded
    assert [leg["match_id"] for leg in config_for(client)["bots"][GHOST]["legs"]] == [
        f"recent-{i}" for i in reversed(range(195, 200))
    ]


def test_selection_skips_sources_exceeding_dart_or_visit_cap(client, pid):
    store = client.app.state.matches.store
    sixty_darts = [("MISS", "MISS", "MISS")] * 18 + FAST
    source(store, "60-darts", pid, [sixty_darts])
    source(store, "61-darts", pid, [[("MISS",)] + sixty_darts])
    source(store, "61-visits", pid, [[()] * 59 + FAST])
    response = post_ghost(client, pid)
    assert response.status_code == 201, response.text
    assert [leg["match_id"] for leg in config_for(client)["bots"][GHOST]["legs"]] == ["60-darts"]


@pytest.mark.parametrize("limit, count, visits", [
    (6, 1, FAST),
    (6, 6, FAST),
    (5, 1, [("MISS", "MISS", "MISS")] * 18 + [("MISS",)] + FAST),
    (5, 1, [()] * 59 + FAST),
])
def test_persisted_ghost_config_rejects_oversized_sources(limit, count, visits):
    legs = [{"match_id": "source", "leg": index + 1, "visits": visits} for index in range(count)]
    with pytest.raises(ValueError):
        MatchConfig("ghost-match", (GHOST,), start_score=301, bots={
            GHOST: {"profile_id": str(UUID(int=1)), "limit": limit, "legs": legs},
        })


def finish_ghost(client, mid="ghost-match"):
    matches = client.app.state.matches
    for _ in range(120):
        state = get_state(client, mid)
        if state["status"] == "BEENDET":
            assert matches.play_bot() is None
            return state
        assert matches.play_bot() == mid
    pytest.fail("Ghost beendet das Spiel nicht")


def test_frozen_sources_repeat_across_sets_and_restore_without_profile_or_source(tmp_path, clock):
    saved = tmp_path / "saved"
    with make_client(make_app(saved, clock, bot_interval=60)) as client:
        profile = client.post("/api/profiles", headers=SAME, json={"name": "Anna"}).json()["profile_id"]
        matches = client.app.state.matches
        a = source(matches.store, "best", profile, [SHORT], out_rule="STRAIGHT")
        # Versuch mit Bust, kurzen und leeren Aufnahmen. 300 Punkte, dann der fehlende Punkt.
        b_visits = [*SHORT[:2], ("T1",), (), SHORT[-1]]
        b = source(matches.store, "second", profile, [b_visits], out_rule="STRAIGHT")
        assert a.status() is b.status() is MatchStatus.BEENDET
        response = post_ghost(client, profile, sets_to_win_match=3, out_rule="STRAIGHT",
                              slot={"slot": 1, "ghost_profile_id": profile, "ghost_legs": 2})
        assert response.status_code == 201, response.text
        assert response.json()["ghost_sources"] == {GHOST: {"match_id": "best", "leg": 1}}
        frozen = config_for(client)
        assert frozen["bots"][GHOST]["limit"] == 2
        assert matches.play_bot() == matches.play_bot() == "ghost-match"
        prefix = matches.store.load_events("ghost-match")
        assert state_json(Match.replay(prefix).state()) == get_state(client, "ghost-match")

        assert client.patch(f"/api/profiles/{profile}", headers=SAME, json={"name": "Umbenannt"}).status_code == 200
        assert config_for(client) == frozen
        original = finish_ghost(client)
        assert [d["segment"] for d in original["darts"]] == [
            code for leg in (SHORT, b_visits, SHORT) for visit in leg for code in visit
        ]
        assert all(d["source"] == "BOT" and d["position"] is None for d in original["darts"])
        assert all([d["slot"] for d in original["darts"] if d["visit_id"] == vid] == list(range(1, n + 1))
                   for vid, n in zip(original["visit_phases"], [2, 3, 1, 2, 3, 1, 0, 1, 2, 3, 1], strict=True))
        assert original["winner"] == GHOST and original["sets"] == {GHOST: 3}
        assert original["darts"][11]["bust"]

    restored = tmp_path / "restored"
    with closing(EventStore(restored / "localdarts.db")) as store:
        store.create_match(MatchConfig.from_data(prefix[0].data), prefix)
    with make_client(make_app(restored, clock, bot_interval=60)) as client:
        assert client.get("/api/profiles").json()["profiles"] == []
        assert client.get("/api/matches/best").status_code == 404
        assert config_for(client) == frozen
        ok(client.post("/api/matches/ghost-match/resume", headers=SAME, json={}))
        resumed = finish_ghost(client)
        assert resumed["darts"] == original["darts"]
        assert resumed["scores"] == original["scores"]


def test_earlier_bust_ends_visit_and_exhaustion_uses_misses(tmp_path, clock):
    with make_client(make_app(tmp_path, clock, bot_interval=60)) as client:
        matches = client.app.state.matches
        profile = client.post("/api/profiles", headers=SAME, json={"name": "Anna"}).json()["profile_id"]
        visits = [("T20", "T20", "S20"), ("T20", "T20", "S1"), ("D20",)]
        source(matches.store, "source", profile, [visits])
        response = post_ghost(client, profile)
        assert response.status_code == 201, response.text
        mid = "ghost-match"
        for _ in range(4):
            assert matches.play_bot() == mid
        state = get_state(client, mid)
        ok(command(client, mid, "correct_dart", dart_id=state["darts"][2]["dart_id"],
                   base_revision=state["revision"], segment="T20"))
        for _ in range(2):
            assert matches.play_bot() == mid
        state = get_state(client, mid)
        assert state["darts"][-1]["bust"] and state["scores"][GHOST] == 121
        for _ in range(4):
            assert matches.play_bot() == mid
        state = get_state(client, mid)
        assert [dart["segment"] for dart in state["darts"]] == ["T20"] * 5 + ["D20", "MISS"]
        assert state["darts"][-1]["source"] == "BOT"
        assert state["scores"][GHOST] == 81


def test_no_matching_leg_rejects_replacement_without_side_effects(client, pid):
    running = client.post("/api/matches", headers=SAME, json={"match_id": "running", "players": ["Gast"]}).json()
    response = post_ghost(client, pid, replace_match_ids=["running"])
    assert response.status_code == 422
    assert response.json()["detail"] == "ghost_no_matching_leg"
    assert "Leg" in response.json()["message"] and "Anna" in response.json()["message"]
    assert get_state(client, "running") == running
    assert client.get("/api/matches/ghost-match").status_code == 404


@pytest.mark.parametrize("fields", [
    {"ghost_profile_id": None},
    {"ghost_profile_id": "unknown"},
    {"bot_level": 40},
    {"guest_name": "Gast"},
    {"ghost_legs": 0},
    {"ghost_legs": 6},
    {"ghost_legs": True},
    {"ghost_legs": "2"},
    {"ghost_legs": None},
    {"visits": [["D20"]]},
])
def test_api_rejects_invalid_or_client_supplied_sources(client, pid, fields):
    response = post_ghost(client, pid, slot={"slot": 1, "ghost_profile_id": pid, **fields})
    assert response.status_code == 422
    assert response.json()["detail"] == "invalid_request"


def test_ghost_api_rejects_non_x01_or_unavailable_profiles(client, pid):
    for rules in ({"rules_version": "count-up-v1"}, {"bots": {GHOST: {"level": 40, "seed": 1}}}):
        assert post_ghost(client, pid, **rules).json()["detail"] == "invalid_request"
    unknown = post_ghost(client, str(UUID(int=1)))
    assert unknown.status_code == 409 and unknown.json()["reason"] == "missing"
    assert client.patch(f"/api/profiles/{pid}", headers=SAME, json={"archived": True}).status_code == 200
    archived = post_ghost(client, pid)
    assert archived.status_code == 409 and archived.json()["reason"] == "archived"


def test_ghost_uses_effective_profile_rules_and_does_not_claim_human_profile(client, pid):
    profile = client.patch(f"/api/profiles/{pid}", headers=SAME, json={
        "prefs": {"start_score": 301, "out_rule": "STRAIGHT"},
    })
    assert profile.status_code == 200, profile.text
    store = client.app.state.matches.store
    source(store, "straight", pid, [SHORT], out_rule="STRAIGHT")
    response = post_ghost(client, pid, start_score=701, use_profile_prefs=True, lineup=[
        {"slot": 1, "profile_id": pid}, {"slot": 2, "ghost_profile_id": pid},
    ])
    assert response.status_code == 201, response.text
    config = config_for(client)
    assert config["profiles"] == {"Anna": pid, GHOST: None}
    assert config["start_score"] == 301 and config["out_rule"] == "STRAIGHT"
    assert config["bots"][GHOST]["legs"][0]["match_id"] == "straight"


def test_seeded_bot_keeps_existing_event_bytes(tmp_path, clock, monkeypatch):
    monkeypatch.setattr("localdarts.server.app.secrets.randbits", lambda bits: 12345)
    ids = count(1)
    monkeypatch.setattr("localdarts.server.app.uuid4", lambda: UUID(int=next(ids)))
    with make_client(make_app(tmp_path, clock, bot_interval=60)) as client:
        response = client.post("/api/matches", headers=SAME, json={
            "match_id": "seeded-reference", "start_score": 301, "lineup": [{"slot": 1, "bot_level": 80}],
        })
        assert response.status_code == 201, response.text
        state = finish_ghost(client, "seeded-reference")
        assert state["winner"] == "Bot 80" and "ghost_sources" not in state
        events = client.app.state.matches.store.load_events("seeded-reference")
        data = json.dumps([event.to_dict() for event in events], sort_keys=True, separators=(",", ":")).encode()
        # Auf Basis bc7bd69 mit denselben Eingaben und derselben Uhr ermittelt.
        assert hashlib.sha256(data).hexdigest() == "cbaab5b0c762c28daa832606362bd01143dec87e6d99742a0d01bc8985bced74"
