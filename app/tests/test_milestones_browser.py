"""Profil und nicht blockierende Meilensteine in /neu, Edge ohne Hardware."""

from uuid import uuid4

from test_neu_browser import no_errors, open_neu, profiles
from test_ui_flows import call, edge, page, pytestmark, server, state  # noqa: F401


def throw(server, mid, segment):
    return call(server, 'POST', f'/api/matches/{mid}/commands', {
        'type': 'record_dart', 'command_id': uuid4().hex, 'segment': segment,
        'visit_id': state(server, mid)['current_visit_id'],
    })['state']


def test_live_milestones_correction_reload_and_profile(page, server):
    page.cdp('Page.addScriptToEvaluateOnNewDocument', source="""
        window.audioCalls = [];
        localStorage.setItem('localdarts.caller', JSON.stringify({ enabled: true, lang: 'de', voice: 'hedda' }));
        Object.defineProperty(window, 'speechSynthesis', { value: {
            getVoices: () => [{ name: 'Hedda', voiceURI: 'hedda', lang: 'de-DE', localService: true }],
            speak: (u) => audioCalls.push(u.text), cancel: () => audioCalls.push('cancel'),
        } });
        window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
    """)
    ids = profiles(server, 'Anna', 'Ben')
    match = call(server, 'POST', '/api/matches', {
        'lineup': [{'slot': i, 'profile_id': pid} for i, pid in enumerate(ids.values(), 1)],
        'start_score': 501,
    })
    mid = match['match_id']
    open_neu(page, server, f'#/spiel/{mid}')
    page.wait("!!document.querySelector('#g .player')", 'Spiel bereit')
    for _ in range(3):
        current = throw(server, mid, 'T20')
    page.wait("document.querySelector('#milestone-notice').textContent.includes('Erste 180')", '180 eingeblendet')
    assert page.js("getComputedStyle(document.querySelector('#milestone-notice')).pointerEvents") == 'none'
    assert not page.js("document.querySelector('#dlg').open")
    page.wait("audioCalls.includes('Hundertachtzig!')", 'Punkteansage zusätzlich zur Einblendung')
    assert page.js('audioCalls') == ['Hundertachtzig!']
    call(server, 'POST', f'/api/matches/{mid}/commands', {
        'type': 'correct_dart', 'command_id': uuid4().hex, 'dart_id': current['darts'][0]['dart_id'],
        'base_revision': current['revision'], 'segment': 'S20',
    })
    page.wait("!document.querySelector('#milestone-notice').textContent.includes('Erste 180')", '180 nach Korrektur entfernt')
    page.wait("audioCalls.includes('cancel')", 'Punkteansage bei Korrektur abgebrochen')
    page.js('location.reload()')
    page.wait("!!document.querySelector('#g .player')", 'Spiel nach Neuladen')
    # Warten, bis auch die Ableitung nach dem Neuladen beantwortet wurde.
    page.js("window.__milestonesChecked = false; fetch('/api/matches/' + location.hash.split('/')[2] + '/milestones').then(() => { window.__milestonesChecked = true; })")
    page.wait('window.__milestonesChecked', 'Ableitung erreichbar')
    assert page.js("document.querySelector('#milestone-notice').textContent") == ''
    page.js(f"location.hash = '#/profile/{ids['Anna']}'")
    page.wait("!!document.querySelector('#profile-milestones')", 'Meilensteine im Profil')
    assert 'Noch keine Meilensteine' in page.js("document.querySelector('#profile-milestones').textContent")
    assert 'Nächste Meilensteine' in page.js("document.querySelector('#profile-milestones').textContent")
    no_errors(page)


def test_result_notice_disappears_when_remote_correction_reopens_match(page, server):
    ids = profiles(server, 'Anna', 'Ben')
    match = call(server, 'POST', '/api/matches', {
        'lineup': [{'slot': i, 'profile_id': pid} for i, pid in enumerate(ids.values(), 1)], 'start_score': 40,
    })
    mid = match['match_id']
    open_neu(page, server, f'#/spiel/{mid}')
    page.wait("!!document.querySelector('#g .player')", 'Spiel bereit')
    throw(server, mid, 'D20')
    current = call(server, 'POST', f'/api/matches/{mid}/commands', {
        'type': 'manual_next', 'command_id': uuid4().hex, 'visit_id': match['current_visit_id'],
    })['state']
    page.wait("location.hash.startsWith('#/sieg/') && document.querySelector('#milestone-notice').textContent.includes('Erste gewonnene Partie')", 'Sieg eingeblendet')
    call(server, 'POST', f'/api/matches/{mid}/commands', {
        'type': 'correct_dart', 'command_id': uuid4().hex, 'dart_id': current['darts'][0]['dart_id'],
        'base_revision': current['revision'], 'segment': 'MISS',
    })
    page.wait("document.querySelector('#milestone-notice').textContent === ''", 'Korrektur auf Ergebnisseite berücksichtigt', timeout=1.5)
    no_errors(page)


def test_delayed_profile_response_cannot_replace_another_profiles_milestones(page, server):
    ids = profiles(server, 'Anna', 'Ben')
    match = call(server, 'POST', '/api/matches', {
        'lineup': [{'slot': i, 'profile_id': pid} for i, pid in enumerate(ids.values(), 1)], 'start_score': 40,
    })
    mid = match['match_id']
    throw(server, mid, 'D20')
    call(server, 'POST', f'/api/matches/{mid}/commands', {
        'type': 'manual_next', 'command_id': uuid4().hex, 'visit_id': match['current_visit_id'],
    })
    page.cdp('Page.addScriptToEvaluateOnNewDocument', source=f"""
        const nativeFetch = window.fetch.bind(window);
        window.fetch = async (...args) => {{
            const response = await nativeFetch(...args);
            if (args[0] === '/api/profiles/{ids['Anna']}/milestones') {{
                await new Promise((resolve) => {{ window.releaseMilestones = resolve; }});
            }}
            return response;
        }};
    """)
    open_neu(page, server, f"#/profile/{ids['Anna']}")
    page.wait("typeof window.releaseMilestones === 'function'", 'Anna-Abfrage verzögert')
    page.js(f"location.hash = '#/profile/{ids['Ben']}'")
    page.wait("!!document.querySelector('#profile-milestones')", 'Ben geladen')
    page.js("releaseMilestones(); setTimeout(() => { window.oldProfileReleased = true; }, 0)")
    page.wait('window.oldProfileReleased', 'Alte Antwort freigegeben')
    assert not page.js("Boolean(document.querySelector('[data-milestone=first_win]'))")
    assert page.js("document.querySelector('#pn').textContent") == 'Ben'
    no_errors(page)


def test_completed_milestones_expire_and_profile_links_open_match(page, server):
    ids = profiles(server, 'Anna', 'Ben')
    match = call(server, 'POST', '/api/matches', {
        'lineup': [{'slot': i, 'profile_id': pid} for i, pid in enumerate(ids.values(), 1)],
        'start_score': 40,
    })
    mid = match['match_id']
    open_neu(page, server, f'#/spiel/{mid}', size=(390, 844))
    page.wait("!!document.querySelector('#g .player')", 'Spiel bereit')
    throw(server, mid, 'D20')
    call(server, 'POST', f'/api/matches/{mid}/commands', {
        'type': 'manual_next', 'command_id': uuid4().hex, 'visit_id': match['current_visit_id'],
    })
    page.wait("location.hash.startsWith('#/sieg/')", 'Ergebnisseite')
    page.wait("document.querySelector('#milestone-notice').textContent.includes('Erste gewonnene Partie')", 'Sieg eingeblendet')
    page.wait("document.querySelector('#milestone-notice').textContent === ''", 'Einblendung verschwunden', timeout=4)
    page.js(f"location.hash = '#/profile/{ids['Anna']}'")
    page.wait("!!document.querySelector('[data-milestone=first_win] a')", 'Partielink im Profil')
    assert page.js("document.querySelector('[data-milestone=best_average]').textContent.includes('120')")
    assert page.js("document.querySelector('#view').scrollWidth <= innerWidth")
    page.click('[data-milestone=first_win] a')
    page.wait("!!document.querySelector('#wn')", 'Ergebnis aus Profil geöffnet')
    assert page.js('location.hash') == f'#/sieg/{mid}'
    assert page.js("document.querySelector('#milestone-notice').textContent") == ''
    no_errors(page)
