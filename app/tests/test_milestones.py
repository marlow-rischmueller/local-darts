"""Meilensteine aus aktuellen Ereignissen, einschließlich Live-Vergleich."""

from time import perf_counter

import pytest

from localdarts.game import Match, MatchConfig
from localdarts.game.commands import AbortMatch, CorrectDart, RecordDart, Source
from localdarts.game.dart import parse_segment
from localdarts.server.milestones import MilestoneHistory, match_milestones
from test_elo import duel, fixture_profiles
from test_profile_statistics import accept, booked_visit, save
from test_server_support import SAME, client, clock  # noqa: F401


def achieved(history, pid):
    return {row['key']: row for row in history.profiles([pid])[pid]['achieved']}


def nine(names, mid='nine', at=100):
    config = MatchConfig(mid, tuple(names), profiles=names)
    match = Match.start(config, at)
    for i, segments in enumerate((('T20',) * 3, ('MISS',) * 3, ('T20',) * 3,
                                  ('MISS',) * 3, ('T20', 'T19', 'D12'))):
        booked_visit(match, at + 10 * (i + 1), segments)
    return match


def test_nine_darter_examples_dates_values_and_next(client):
    names = fixture_profiles(client, ('Anna', 'Ben'))
    match = nine(names)
    save(client, MatchConfig.from_data(match.events[0].data), match.events)
    history = MilestoneHistory(client.app.state.matches.store)
    rows = achieved(history, names['Anna'])
    assert set(rows) == {'first_100', 'first_140', 'first_180', 'first_finish_100',
                         'highest_finish', 'best_leg', 'nine_darter', 'best_average', 'first_win'}
    assert rows['first_100']['value'] == rows['first_180']['value'] == 180
    assert rows['first_100']['date'] == '1970-01-01T00:01:47Z'
    assert rows['highest_finish']['value'] == 141
    assert rows['best_leg']['value'] == 9 and rows['best_leg']['start_score'] == 501
    assert rows['best_average']['value'] == 167
    assert all(row['match_id'] == 'nine' for row in rows.values())
    result = history.profiles(names.values())
    assert result[names['Anna']]['matches'] == 1
    assert {'matches_10', 'first_tournament'} <= {r['key'] for r in result[names['Anna']]['next']}
    assert achieved(history, names['Ben'])['best_average']['value'] == 0
    assert match_milestones(match.events).completed


def test_correction_recomputes_and_reopening_removes_completed_result(client):
    names = fixture_profiles(client, ('Anna', 'Ben'))
    match = nine(names)
    store = client.app.state.matches.store
    save(client, MatchConfig.from_data(match.events[0].data), match.events)
    history = MilestoneHistory(store)
    assert achieved(history, names['Anna'])['nine_darter']['value'] == 9
    state = match.state()
    outcome = match.handle(CorrectDart('edit', 500, state.darts[-1].dart_id,
                                       parse_segment('MISS'), state.revision))
    assert outcome.status == 'ACCEPTED'
    store.append('nine', outcome.events, match_status=match.status())
    assert achieved(history, names['Anna']) == {}
    assert {r['key'] for r in history.live('nine')['items']} >= {'first_180'}


def test_exclusions_test_aborted_guest_bot_and_non_x01(client):
    names = fixture_profiles(client, ('Anna', 'Ben'))
    for mid, overrides in [('guest', {'Ben': None}), ('rated', {})]:
        duel(client, {**names, **overrides}, mid)
    store = client.app.state.matches.store
    history = MilestoneHistory(store)
    assert history.profiles(names.values())[names['Anna']]['matches'] == 1
    for enabled in (True, False):
        store.add_annotation('rated', annotation_id=str(enabled), kind='session_meta', key='', at=500,
                             data={'confirmation_mode': enabled})
    assert achieved(history, names['Anna']) == {}
    for mid, options in [('aborted', {}), ('bot', {'bots': {'Ben': {'level': 20, 'seed': 1}}}),
                         ('count', {'rules_version': 'count-up-v1', 'rounds': 1})]:
        config = MatchConfig(mid, tuple(names), profiles={**names, 'Ben': None} if options.get('bots') else names, **options)
        match = Match.start(config, 600)
        accept(match, AbortMatch('abort', 610))
        save(client, config, match.events)
        assert history.live(mid)['items'] == []


def test_team_win_is_shared_scoring_records_are_personal(client):
    names = fixture_profiles(client, ('Anna', 'Ben', 'Clara', 'David'))
    config = MatchConfig('teams', tuple(names), profiles=names, start_score=140, teams=[
        {'name': 'Rot', 'players': ['Anna', 'Clara']}, {'name': 'Blau', 'players': ['Ben', 'David']}])
    match = Match.start(config, 100)
    booked_visit(match, 110, ('T20', 'T20', 'D10'))
    save(client, config, match.events)
    history = MilestoneHistory(client.app.state.matches.store)
    anna, clara = (achieved(history, names[n]) for n in ('Anna', 'Clara'))
    assert anna['first_finish_100']['value'] == 140
    assert 'first_win' in clara and 'first_100' not in clara
    assert 'best_leg' not in anna and 'nine_darter' not in anna


def test_best_leg_requires_501_and_thresholds_use_completion_order(client):
    names = fixture_profiles(client, ('Anna', 'Ben'))
    for i in reversed(range(10)):
        duel(client, names, f'm{i}', at=100 + i * 100)
    history = MilestoneHistory(client.app.state.matches.store)
    rows = achieved(history, names['Ben'])
    assert rows['matches_10']['value'] == 10 and rows['matches_10']['match_id'] == 'm9'
    assert rows['first_win']['match_id'] == 'm0'
    assert 'best_leg' not in rows
    assert rows['best_average']['value'] == 120


def test_live_compares_against_saved_history_and_uses_current_revision(client):
    names = fixture_profiles(client, ('Anna', 'Ben'))
    match = Match.start(MatchConfig('live', tuple(names), profiles=names), 100)
    visit = match.state().current_visit_id
    for i in range(3):
        accept(match, RecordDart(str(i), 110 + i, visit, parse_segment('T20'), Source.MANUELL))
    save(client, MatchConfig.from_data(match.events[0].data), match.events)
    history = MilestoneHistory(client.app.state.matches.store)
    live = history.live('live')
    assert live['revision'] == match.state().revision
    assert {r['key'] for r in live['items']} == {'first_100', 'first_140', 'first_180'}
    assert history.profiles(names.values())[names['Anna']]['achieved'] == []
    assert client.get('/api/matches/live/milestones').json() == live
    assert client.get(f"/api/profiles/{names['Anna']}/milestones").json()['matches'] == 0
    assert client.get('/api/matches/missing/milestones').status_code == 404
    assert client.get('/api/profiles/missing/milestones').status_code == 404
    previous = nine(names, 'saved', at=1)
    save(client, MatchConfig.from_data(previous.events[0].data), previous.events)
    assert history.live('live')['items'] == []


def test_partial_visits_busts_and_provisional_finish(client):
    names = fixture_profiles(client, ('Anna', 'Ben'))
    for mid, start, segments, expected in [
        ('partial', 501, ('T20', 'T20'), set()),
        ('bust', 140, ('T20', 'T20', 'T20'), set()),
        ('finish', 140, ('T20', 'T20', 'D10'),
         {'first_100', 'first_140', 'first_finish_100', 'highest_finish'}),
    ]:
        config = MatchConfig(mid, tuple(names), profiles=names, start_score=start)
        match = Match.start(config, 100)
        visit = match.state().current_visit_id
        for i, segment in enumerate(segments):
            accept(match, RecordDart(str(i), 110 + i, visit, parse_segment(segment), Source.MANUELL))
        result = match_milestones(match.events)
        assert not result.completed
        assert {row['key'] for row in result.items} == expected


def test_corrected_scoring_recomputes_records_in_completed_match(client):
    names = fixture_profiles(client, ('Anna', 'Ben'))
    for mid, at in [('older', 100), ('newer', 200)]:
        match = nine(names, mid, at)
        save(client, MatchConfig.from_data(match.events[0].data), match.events)
    store = client.app.state.matches.store
    history = MilestoneHistory(store)
    assert achieved(history, names['Anna'])['first_180']['match_id'] == 'older'
    old = store.load_match('older')
    view = old.state()
    outcome = old.handle(CorrectDart('remove-finish', 500, view.darts[-1].dart_id,
                                     parse_segment('MISS'), view.revision))
    assert outcome.status == 'ACCEPTED'
    store.append('older', outcome.events, match_status=old.status())
    assert achieved(history, names['Anna'])['first_180']['match_id'] == 'newer'
    assert achieved(history, names['Anna'])['nine_darter']['match_id'] == 'newer'


def test_16_profiles_1000_saved_matches_under_one_second(client):
    names = fixture_profiles(client, [f'Spieler {i}' for i in range(16)])
    for i in range(1000):
        config = MatchConfig(f'm{i:04}', tuple(names), profiles=names, start_score=40)
        match = Match.start(config, i * 100)
        booked_visit(match, i * 100 + 10, ('D20',))
        save(client, config, match.events)
    history = MilestoneHistory(client.app.state.matches.store)
    started = perf_counter()
    results = history.profiles(names.values())
    elapsed = perf_counter() - started
    assert len(results) == 16 and {r['matches'] for r in results.values()} == {1000}
    assert {r['key'] for r in results[names['Spieler 0']]['achieved']} >= {
        'matches_10', 'matches_50', 'matches_100', 'matches_500'}
    print(f'16 Profile × 1000 gespeicherte Partien, kalt: {elapsed:.3f} s')
    assert elapsed < 1


@pytest.mark.parametrize('phases', [None, [{'kind': 'knockout'}],
    [{'kind': 'groups', 'group_count': 2, 'advance': 1}, {'kind': 'knockout'}],
    [{'kind': 'swiss', 'win_target': 1, 'loss_limit': 1}, {'kind': 'knockout'}],
    [{'kind': 'double_elimination'}]])
def test_tournament_win_uses_current_results_and_excludes_test_games(client, phases):
    from test_tournament_builder import win_leg
    from test_tournaments import detail, start

    names = fixture_profiles(client, ('Anna', 'Ben', 'Clara', 'David'))
    body = {'participants': [{'profile_id': pid} for pid in names.values()]}
    if phases is None:
        body['rules'] = {'rules_version': 'x01-v1', 'start_score': 2}
    else:
        body['phases'] = [{**phase, 'rules': {'start_score': 2}} for phase in phases]
    response = client.post('/api/tournaments', headers=SAME, json=body)
    assert response.status_code == 201, response.text
    tournament = response.json()
    for _ in range(20):
        tournament = detail(client, tournament)
        if tournament['status'] == 'finished':
            break
        mid = start(client, tournament)
        state = win_leg(client, mid)
    assert tournament['status'] == 'finished'
    history = MilestoneHistory(client.app.state.matches.store)
    pid = tournament['participants'][tournament['winner'] - 1]['profile_id']
    row = achieved(history, pid)['first_tournament']
    assert row['tournament_id'] == tournament['tournament_id'] and row['match_id'] == mid
    assert any(r['key'] == 'first_tournament' for r in history.live(mid)['items'])
    store = client.app.state.matches.store
    # Die aktuelle Finalkorrektur öffnet das Turnier wieder und entfernt den Sieg.
    view = client.get(f'/api/matches/{mid}').json()
    response = client.post(f'/api/matches/{mid}/commands', headers=SAME, json={
        'type': 'correct_dart', 'command_id': 'undo-final', 'dart_id': view['darts'][-1]['dart_id'],
        'base_revision': view['revision'], 'segment': 'MISS',
    })
    assert response.status_code == 200, response.text
    assert 'first_tournament' not in achieved(history, pid)
    corrected = response.json()['state']
    response = client.post(f'/api/matches/{mid}/commands', headers=SAME, json={
        'type': 'correct_dart', 'command_id': 'restore-final', 'dart_id': view['darts'][-1]['dart_id'],
        'base_revision': corrected['revision'], 'segment': 'D1',
    })
    assert response.status_code == 200, response.text
    restored = response.json()['state']
    response = client.post(f'/api/matches/{mid}/commands', headers=SAME, json={
        'type': 'manual_next', 'command_id': 'confirm-restored-final',
        'visit_id': restored['current_visit_id'],
    })
    assert response.status_code == 200, response.text
    assert response.json()['state']['status'] == 'BEENDET'
    assert 'first_tournament' in achieved(history, pid)
    store.add_annotation(mid, annotation_id='test', kind='session_meta', key='', at=500,
                         data={'confirmation_mode': True})
    assert 'first_tournament' not in achieved(history, pid)
    # Die Testmarkierung bleibt wirksam, auch wenn sie später ausgeschaltet wird.
    store.add_annotation(mid, annotation_id='off', kind='session_meta', key='', at=501,
                         data={'confirmation_mode': False})
    assert 'first_tournament' not in achieved(history, pid)


def test_group_tiebreak_does_not_disqualify_a_rated_tournament(client):
    from test_server_support import dart, next_visit, ok
    from test_tournament_builder import win_leg
    from test_tournaments import detail, start

    names = fixture_profiles(client, ('Anna', 'Ben', 'Clara'))
    response = client.post('/api/tournaments', headers=SAME, json={
        'participants': [{'profile_id': pid} for pid in names.values()],
        'phases': [{'kind': 'groups', 'advance': 2, 'rules': {'start_score': 2}},
                   {'kind': 'knockout', 'rules': {'start_score': 2}}],
    })
    assert response.status_code == 201, response.text
    tournament = response.json()
    for name in ('Anna', 'Clara', 'Ben'):
        assert win_leg(client, start(client, tournament), name)['winner'] == name
    tied = detail(client, tournament)
    response = client.post(f"/api/tournaments/{tournament['tournament_id']}/bull-off", headers=SAME,
                           json={'pair_id': tied['next_tiebreak_id']})
    assert response.status_code == 201, response.text
    bull = response.json()['match_id']
    for segment, radius in (('S25', 10), ('D25', 0), ('S1', 50)):
        ok(dart(client, bull, segment, position=[radius, 0]))
        ok(next_visit(client, bull))
    final = start(client, tournament)
    win_leg(client, final)
    completed = detail(client, tournament)
    history = MilestoneHistory(client.app.state.matches.store)
    pid = completed['participants'][completed['winner'] - 1]['profile_id']
    assert achieved(history, pid)['first_tournament']['match_id'] == final
    assert sum(row['matches'] for row in history.profiles(names.values()).values()) == 8
