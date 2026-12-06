"""Lokale Punkteansage mit Sprach-Attrappe in beiden Oberflächen."""

import pytest

from test_ui_flows import call, new_match, pytestmark, server  # noqa: F401


@pytest.mark.parametrize("neu", [True, False], ids=["neu", "bisherig"])
def test_local_caller_announces_once_and_cancels_on_correction(page, server, neu):
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source="""
        window.audioCalls = [];
        Object.defineProperty(window, 'speechSynthesis', { value: {
            getVoices: () => [
                { name: 'Katja (Natural)', voiceURI: 'natural', lang: 'de-DE', localService: true },
                { name: 'Hedda', voiceURI: 'hedda', lang: 'de-DE', localService: true },
                { name: 'Online', voiceURI: 'remote', lang: 'en-US', localService: false },
            ],
            speak: (u) => audioCalls.push([u.text, u.voice.voiceURI]),
            cancel: () => audioCalls.push('cancel'),
        } });
        window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
    """)
    settings_url = "/neu#/system/service" if neu else "/alt"
    page.goto(f"{server}{settings_url}")
    if not neu:
        page.click("#display-open")
    page.wait("!!document.querySelector('#caller-enabled')", "Punkteansage-Einstellungen")
    assert not page.js("document.querySelector('#caller-enabled').checked")
    assert page.js("Array.from(document.querySelector('#caller-voice').options, x => x.value)") == ["hedda"]
    page.js("""(() => {
        const lang = document.querySelector('#caller-lang');
        lang.value = 'en';
        lang.dispatchEvent(new Event('change', { bubbles: true }));
    })()""")
    assert "Windows-Sprachpaket für Englisch" in page.js("document.querySelector('#caller-notice').textContent")
    assert page.js("document.querySelector('#caller-voice').disabled")
    page.js("""(() => {
        const lang = document.querySelector('#caller-lang');
        lang.value = 'de';
        lang.dispatchEvent(new Event('change', { bubbles: true }));
    })()""")
    page.click("#caller-enabled")

    match = new_match(server)
    mid = match["match_id"]
    url = f"/api/matches/{mid}/commands"
    visit = match["current_visit_id"]
    page.goto(f"{server}/neu#/spiel/{mid}" if neu else f"{server}/alt?match={mid}")
    page.wait("!!document.querySelector('#g .player')" if neu else
              "document.querySelector('#conn').textContent === 'Verbunden'", "Spielstand empfangen")
    for i in range(3):
        state = call(server, "POST", url, {
            "type": "record_dart", "command_id": f"caller-dart-{i}", "visit_id": visit, "segment": "T20",
        })["state"]
    page.wait("audioCalls.length === 1", "180 angesagt")
    assert page.js("audioCalls") == [["Hundertachtzig!", "hedda"]]
    corrected = call(server, "POST", url, {
        "type": "correct_dart", "command_id": "caller-correction", "dart_id": state["darts"][0]["dart_id"],
        "base_revision": state["revision"], "segment": "S20",
    })["state"]
    page.wait("audioCalls.includes('cancel')", "Ansage abgebrochen")
    assert corrected["scores"]["Anna"] == 361
    state = call(server, "POST", url, {"type": "manual_next", "command_id": "caller-next", "visit_id": visit})["state"]
    page.wait("!!document.querySelector('#g [data-player=Ben][aria-current=true]')" if neu else
              "document.querySelector('.card.active .name')?.textContent.startsWith('Ben')", "Nächste Aufnahme")
    assert page.js("audioCalls") == [["Hundertachtzig!", "hedda"], "cancel"]
    page.js("speechSynthesis.speak = () => { throw new Error('Audio unavailable'); }")
    visit = state["current_visit_id"]
    call(server, "POST", url, {"type": "manual_next", "command_id": "silent-next", "visit_id": visit})
    page.wait("!!document.querySelector('#g [data-player=Anna][aria-current=true]')" if neu else
              "document.querySelector('.card.active .name')?.textContent.startsWith('Anna')", "Spiel läuft trotz Audiofehler")


def test_caller_probe_and_rate_in_neu_service(page, server):
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source="""
        window.audioCalls = [];
        Object.defineProperty(window, 'speechSynthesis', { value: {
            getVoices: () => ['Hedda', 'Katja', 'Stefan'].map(n => ({ name: n, voiceURI: n, lang: 'de-DE', localService: true })),
            speak: (u) => audioCalls.push([u.text, u.voice.voiceURI, u.rate]),
            cancel: () => {},
        } });
        window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
    """)
    page.goto(f"{server}/neu#/system/service")
    page.wait("!!document.querySelector('#caller-probe')", "Probe-Knopf")
    assert page.js("Array.from(document.querySelector('#caller-voice').options, x => x.value)") == ["Hedda", "Katja", "Stefan"]
    page.js("""(() => {
        const r = document.querySelector('#caller-rate');
        r.value = '1.2';
        r.dispatchEvent(new Event('change', { bubbles: true }));
        const v = document.querySelector('#caller-voice');
        v.value = 'Katja';
        v.dispatchEvent(new Event('change', { bubbles: true }));
    })()""")
    page.click("#caller-probe")
    page.wait("audioCalls.length === 1", "Probe gesprochen")
    assert page.js("audioCalls") == [["8, Sie benötigen 32", "Katja", 1.2]]
    assert page.js("JSON.parse(localStorage.getItem('localdarts.caller')).rate") == 1.2
